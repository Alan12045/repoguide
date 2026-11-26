"""The purpose map: one grounded line per top-level folder, from one LLM call."""
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import Settings
from app.schemas.answers import MapFolder, MapResponse
from app.services import prompts
from app.services.index_service import IndexService
from app.services.llm_service import LLMService


class MapService:
    def __init__(self, settings: Settings, index: IndexService, llm: LLMService) -> None:
        self._s = settings
        self._index = index
        self._llm = llm
        self._path = Path(settings.chroma_dir) / "maps.json"

    async def build(self, full_name: str, style: str = "normal") -> MapResponse:
        s = self._s
        hits = self._index.chunks_for_path(full_name, "", prefix=True)
        by_folder: dict[str, list] = {}
        file_counts: Counter = Counter()
        for hit in hits:
            if "/" not in hit.path:
                continue  # top-level files are not folders
            folder = hit.path.split("/", 1)[0]
            by_folder.setdefault(folder, []).append(hit)
        for path in {h.path for h in hits if "/" in h.path}:
            file_counts[path.split("/", 1)[0]] += 1
        # Biggest folders first, capped; the map stays readable on huge repos.
        folders = sorted(by_folder, key=lambda f: (-file_counts[f], f))[: s.map_max_folders]

        blocks = []
        for folder in folders:
            sample = sorted(by_folder[folder], key=lambda h: (0 if h.symbol else 1, h.path, h.start_line))
            per_file: Counter = Counter()
            picked = []
            for hit in sample:
                if per_file[hit.path] >= 1:
                    continue
                per_file[hit.path] += 1
                picked.append(hit)
                if len(picked) >= s.map_sample_per_folder:
                    break
            names = sorted({h.path for h in by_folder[folder]})[: s.map_folder_list_files]
            file_list = ", ".join(names)
            if len({h.path for h in by_folder[folder]}) > len(names):
                file_list += ", …"
            chunks = "\n".join(f"--- {h.path} ({h.kind}{' ' + h.symbol if h.symbol else ''})\n{h.text[:600]}" for h in picked)
            blocks.append(f"Folder: {folder}/ ({file_counts[folder]} files)\nFiles: {file_list}\n{chunks}")

        prompt = prompts.MAP_TEMPLATE.format(
            repo=full_name,
            style_note=prompts.BEGINNER_NOTE if style == "beginner" else "",
            folders="\n\n".join(blocks),
        )
        text = await self._llm.generate(prompt, max_tokens=s.llm_max_summary_tokens)
        purposes = self._parse(text, folders)
        record = {
            "full_name": full_name,
            "folders": [
                {"path": f, "purpose": purposes.get(f, ""), "file_count": file_counts[f]} for f in folders
            ],
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "provider": self._llm.provider,
            "model": self._llm.model,
        }
        maps = self._read_all()
        maps[full_name] = record
        self._write_all(maps)
        return MapResponse(
            full_name=full_name,
            folders=[MapFolder(**f) for f in record["folders"]],
            generated_at=record["generated_at"],
            provider=record["provider"],
            model=record["model"],
            cached=False,
        )

    def get_cached(self, full_name: str) -> MapResponse | None:
        record = self._read_all().get(full_name)
        if not record:
            return None
        return MapResponse(
            full_name=record["full_name"],
            folders=[MapFolder(**f) for f in record["folders"]],
            generated_at=record["generated_at"],
            provider=record["provider"],
            model=record["model"],
            cached=True,
        )

    @staticmethod
    def _parse(text: str, folders: list[str]) -> dict[str, str]:
        """JSON first (what the prompt asks for), then a tolerant line fallback. Unknown
        folder names are dropped; missing folders keep an empty purpose."""
        cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
        try:
            data = json.loads(cleaned)
            if isinstance(data, list):
                return {
                    str(item["path"]).rstrip("/"): str(item["purpose"]).strip()
                    for item in data
                    if isinstance(item, dict) and str(item.get("path", "")).rstrip("/") in folders and item.get("purpose")
                }
        except (json.JSONDecodeError, TypeError):
            pass
        purposes: dict[str, str] = {}
        for line in text.splitlines():
            match = re.match(r"^[\s\-*]*(?P<path>[\w./-]+?)/?\s*[:：-]\s*(?P<purpose>.+)$", line.strip())
            if match and match.group("path").rstrip("/") in folders:
                purposes[match.group("path").rstrip("/")] = match.group("purpose").strip()
        return purposes

    def _read_all(self) -> dict:
        if not self._path.exists():
            return {}
        return json.loads(self._path.read_text())

    def _write_all(self, maps: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(maps, indent=2))
        tmp.replace(self._path)
