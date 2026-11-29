"""Impact view: if this file changes, what feels it?

Builds the repo's import graph from the indexed chunks (Python imports resolved to
module paths, relative JS/TS imports resolved to files, basename hints as a generic
fallback), then answers for one file: what it uses, what uses it, and its blast radius
(indirect dependents, breadth-first). One LLM call writes the human summary. The graph
is cached per repo and rebuilt only when the index changes."""
import re
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import Settings
from app.schemas.answers import ImpactResponse
from app.services import prompts
from app.services.index_service import IndexService
from app.services.llm_service import LLMService
from app.services.repo_service import RepoService

_PY_IMPORT = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w., ]+))", re.M)
_JS_IMPORT = re.compile(r"""(?:import\s+.*?\s+from\s+|require\()\s*['"]([^'"]+)['"]""")

# Lines that count as a reference for the generic (unresolvable) fallback.
_IMPORT_HINTS = ("import", "from", "require", "include", "use ", "using ", "package ")

# Languages without a precise resolver above still get a directional graph from
# import-line hints. Docs and prose are excluded: mentioning a module in a README
# is not a dependency.
_FALLBACK_EXTS = (".go", ".rs", ".c", ".h", ".cpp", ".hpp", ".java", ".kt", ".rb", ".php", ".cs", ".swift", ".scala", ".sh", ".sql")


class ImpactService:
    def __init__(self, settings: Settings, index: IndexService, llm: LLMService, repos: RepoService) -> None:
        self._s = settings
        self._index = index
        self._llm = llm
        self._repos = repos
        self._cache_path = Path(settings.chroma_dir) / "impacts.json"
        self._graphs: dict[str, tuple[int, dict[str, set[str]]]] = {}  # full_name -> (chunk_count, edges)

    async def build(self, full_name: str, path: str, style: str = "normal") -> ImpactResponse:
        graph = self._graph(full_name)
        path = path.strip("/")
        all_files = set(graph)
        if path not in all_files:
            return ImpactResponse(
                full_name=full_name,
                path=path,
                uses=[],
                used_by=[],
                blast_radius=0,
                blast_sample=[],
                summary=prompts.EXPLAIN_NOT_INDEXED,
                style=style,
                generated_at=datetime.now(timezone.utc),
                provider=self._llm.provider,
                model=self._llm.model,
                cached=False,
            )
        uses = sorted(graph.get(path, set()))
        used_by = sorted(f for f, deps in graph.items() if path in deps)
        blast = self._blast_radius(graph, path)
        blast_sample = sorted(blast)[: self._s.impact_blast_sample]
        summary = await self._summarize(full_name, path, uses, used_by, len(blast), style)
        if style not in ("normal", "beginner"):
            style = "normal"

        record = {
            "full_name": full_name,
            "path": path,
            "uses": uses,
            "used_by": used_by,
            "blast_radius": len(blast),
            "blast_sample": blast_sample,
            "summary": summary,
            "style": style,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "provider": self._llm.provider,
            "model": self._llm.model,
        }
        cache = self._read_all()
        cache[f"{full_name}::{path}::{style}"] = record
        self._write_all(cache)
        return ImpactResponse(**record, cached=False)

    def get_cached(self, full_name: str, path: str, style: str = "normal") -> ImpactResponse | None:
        record = self._read_all().get(f"{full_name}::{path.strip('/')}::{style}")
        if not record:
            return None
        return ImpactResponse(
            full_name=record["full_name"],
            path=record["path"],
            uses=record["uses"],
            used_by=record["used_by"],
            blast_radius=record["blast_radius"],
            blast_sample=record["blast_sample"],
            summary=record["summary"],
            style=record.get("style", "normal"),
            generated_at=record["generated_at"],
            provider=record["provider"],
            model=record["model"],
            cached=True,
        )

    # ---- dependency graph -------------------------------------------------

    def _graph(self, full_name: str) -> dict[str, set[str]]:
        """file -> set of repo files it imports. Cached; rebuilt when the index changes."""
        collection = self._index._client.get_collection(
            self._index._collection_name(full_name), embedding_function=self._index._ef
        )
        count = collection.count()
        cached = self._graphs.get(full_name)
        if cached and cached[0] == count:
            return cached[1]

        # The indexed file set decides what counts (skip rules, binary exclusions);
        # the text comes from the clone because tree-sitter chunks hold symbol
        # bodies only and drop module-level import lines.
        root = self._repos.clone_root(full_name)
        by_file: dict[str, str] = {}
        for hit in self._index.chunks_for_path(full_name, "", prefix=True):
            if hit.path in by_file:
                continue
            try:
                by_file[hit.path] = (root / hit.path).read_text(errors="replace")
            except OSError:
                by_file[hit.path] = hit.text
        files = set(by_file)
        graph: dict[str, set[str]] = {}
        for path, text in by_file.items():
            deps = set()
            if path.endswith(".py"):
                deps |= self._resolve_python(path, text, files)
            elif path.endswith((".js", ".jsx", ".ts", ".tsx", ".mjs")):
                deps |= self._resolve_js(path, text, files)
            elif path.endswith(_FALLBACK_EXTS):
                deps |= self._fallback_hints(path, text, files)
            deps.discard(path)
            graph[path] = deps
        self._graphs[full_name] = (count, graph)
        return graph

    @staticmethod
    def _module_paths(path: str) -> set[str]:
        """Dotted module aliases a Python file can be imported as: flask.sessions,
        src.flask.sessions, sessions (stem, for from-imports)."""
        no_ext = path[: -len(".py")] if path.endswith(".py") else path
        parts = no_ext.split("/")
        dotted = ".".join(parts)
        aliases = {dotted}
        if parts and parts[0] in ("src", "lib"):
            aliases.add(".".join(parts[1:]))
        if parts[-1] == "__init__" and len(parts) > 1:
            aliases.add(".".join(parts[:-1]))
            if parts[0] in ("src", "lib"):
                aliases.add(".".join(parts[1:-1]))
        return aliases

    def _resolve_python(self, path: str, text: str, files: set[str]) -> set[str]:
        by_module: dict[str, str] = {}
        for f in files:
            if f.endswith(".py"):
                for alias in self._module_paths(f):
                    by_module[alias] = f
        package = path.rsplit("/", 1)[0].replace("/", ".")
        deps = set()
        for match in _PY_IMPORT.finditer(text):
            target = match.group(1) or match.group(2) or ""
            for mod in re.split(r"[,\s]+", target):
                if not mod:
                    continue
                resolved = mod
                if mod.startswith("."):
                    resolved = package + mod  # from .sessions import ... / from . import x
                if resolved in by_module:
                    deps.add(by_module[resolved])
                else:
                    # longest-prefix match: import flask.sessions.helpers -> flask/sessions/helpers.py
                    parts = resolved.split(".")
                    for n in range(len(parts), 0, -1):
                        prefix = ".".join(parts[:n])
                        if prefix in by_module:
                            deps.add(by_module[prefix])
                            break
        return deps

    @staticmethod
    def _resolve_js(path: str, text: str, files: set[str]) -> set[str]:
        deps = set()
        folder = path.rsplit("/", 1)[0] if "/" in path else ""
        for match in _JS_IMPORT.finditer(text):
            spec = match.group(1)
            if not spec.startswith("."):
                continue
            base = (folder + "/" + spec).split("/")
            normalized: list[str] = []
            for part in base:
                if part == "..":
                    normalized = normalized[:-1]
                elif part not in (".", ""):
                    normalized.append(part)
            rel = "/".join(normalized)
            for cand in (rel, *(rel + ext for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs")), rel + "/index.ts", rel + "/index.js"):
                if cand in files:
                    deps.add(cand)
                    break
        return deps

    @staticmethod
    def _fallback_hints(path: str, text: str, files: set[str]) -> set[str]:
        """Generic: import-ish lines naming another file's stem. Catches Go/Rust/etc.
        well enough for a directional signal; Python/JS get precise resolution above."""
        deps = set()
        stems: dict[str, str] = {}
        for f in files:
            stem = f.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            if len(stem) >= 4:  # short stems ("app", "run") match too much prose
                stems.setdefault(stem, f)
        for line in text.splitlines():
            stripped = line.strip().lower()
            if not any(hint in stripped for hint in _IMPORT_HINTS):
                continue
            for stem, f in stems.items():
                if f != path and re.search(r"(?<![\w])" + re.escape(stem) + r"(?![\w])", stripped):
                    deps.add(f)
        return deps

    def _blast_radius(self, graph: dict[str, set[str]], path: str) -> set[str]:
        """Everything that transitively depends on the file, BFS over the reverse graph."""
        reverse: dict[str, set[str]] = {}
        for f, deps in graph.items():
            for dep in deps:
                reverse.setdefault(dep, set()).add(f)
        seen: set[str] = set()
        queue = deque(reverse.get(path, set()))
        while queue and len(seen) < self._s.impact_blast_max:
            current = queue.popleft()
            if current in seen or current == path:
                continue
            seen.add(current)
            queue.extend(reverse.get(current, set()))
        return seen

    async def _summarize(self, full_name: str, path: str, uses: list[str], used_by: list[str], blast: int, style: str) -> str:
        role_hits = self._index.chunks_for_path(full_name, path)
        role = "\n".join(h.text[:400] for h in role_hits[: self._s.impact_role_chunks])
        prompt = prompts.IMPACT_TEMPLATE.format(
            repo=full_name,
            path=path,
            role=role or "(file has no indexed code chunks)",
            uses="\n".join(f"- {u}" for u in uses) or "- (nothing inside this repo)",
            used_by="\n".join(f"- {u}" for u in used_by) or "- (nothing inside this repo)",
            blast=blast,
            style_note=prompts.BEGINNER_NOTE if style == "beginner" else "",
        )
        return (await self._llm.generate(prompt, max_tokens=self._s.llm_max_answer_tokens)).strip()

    def _read_all(self) -> dict:
        import json

        if not self._cache_path.exists():
            return {}
        return json.loads(self._cache_path.read_text())

    def _write_all(self, records: dict) -> None:
        import json

        self._cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(records, indent=2))
        tmp.replace(self._cache_path)
