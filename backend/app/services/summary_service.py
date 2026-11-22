"""LLM-written repository summaries, grounded in the clone on disk and the indexed symbols."""
import json
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import Settings
from app.schemas.answers import SummaryResponse
from app.services import prompts
from app.services.index_service import IndexService
from app.services.llm_service import LLMService
from app.services.repo_service import RepoService


class SummaryService:
    def __init__(self, settings: Settings, repos: RepoService, index: IndexService, llm: LLMService) -> None:
        self._s = settings
        self._repos = repos
        self._index = index
        self._llm = llm
        self._path = Path(settings.chroma_dir) / "summaries.json"

    async def summarize(self, full_name: str) -> SummaryResponse:
        s = self._s
        root = self._repos.clone_root(full_name)
        prompt = prompts.SUMMARY_TEMPLATE.format(
            repo=full_name,
            readme=self._read_first(root, s.summary_readme_files, s.summary_readme_chars),
            manifest=self._read_first(root, s.summary_manifest_files, s.summary_manifest_chars),
            layout=self._layout(root),
            symbols="\n".join(self._index.sample_symbols(full_name, s.summary_symbol_limit))
            if self._index.get_status(full_name)
            else "(repo not indexed yet)",
        )
        text = await self._llm.generate(prompt, max_tokens=s.llm_max_summary_tokens)
        record = {
            "full_name": full_name,
            "summary": text,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "provider": self._llm.provider,
            "model": self._llm.model,
        }
        summaries = self._read_all()
        summaries[full_name] = record
        self._write_all(summaries)
        return SummaryResponse(**record, cached=False)

    def get_cached(self, full_name: str) -> SummaryResponse | None:
        record = self._read_all().get(full_name)
        return SummaryResponse(**record, cached=True) if record else None

    @staticmethod
    def _read_first(root: Path, names: list[str], max_chars: int) -> str:
        for name in names:
            path = root / name
            if path.is_file():
                return path.read_bytes()[: max_chars * 4].decode("utf-8", errors="replace")[:max_chars]
        return "(none found)"

    @staticmethod
    def _layout(root: Path) -> str:
        entries = sorted(root.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        lines = []
        for entry in entries:
            if entry.name == ".git":
                continue
            lines.append(f"{entry.name}/" if entry.is_dir() else entry.name)
        return "\n".join(lines)

    def _read_all(self) -> dict:
        if not self._path.exists():
            return {}
        return json.loads(self._path.read_text())

    def _write_all(self, summaries: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(summaries, indent=2))
        tmp.replace(self._path)
