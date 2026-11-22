"""Splits cloned repos into searchable chunks: symbols (functions/classes) via tree-sitter,
line windows for docs and config files. All rules come from Settings - no hardcoded lists."""
from dataclasses import dataclass
from pathlib import Path

from tree_sitter_languages import get_parser

from app.core.config import Settings


@dataclass
class Chunk:
    path: str  # repo-relative
    start_line: int  # 1-based
    end_line: int  # inclusive
    kind: str  # function | class | method | type | file | text
    symbol: str | None
    language: str
    text: str


class ParserService:
    def __init__(self, settings: Settings) -> None:
        self._s = settings

    def parse_repo(self, root: Path) -> list[Chunk]:
        chunks: list[Chunk] = []
        for path in self._iter_files(root):
            chunks.extend(self.parse_file(root, path))
        return chunks

    def _iter_files(self, root: Path) -> list[Path]:
        skip = set(self._s.index_skip_dirs)
        wanted = set(self._s.index_extensions) | set(self._s.index_text_extensions)
        found: list[Path] = []
        for path in sorted(root.rglob("*")):
            if len(found) >= self._s.max_repo_files:
                break
            if not path.is_file() or path.suffix.lower() not in wanted:
                continue
            if any(part in skip for part in path.relative_to(root).parts):
                continue
            try:
                if path.stat().st_size > self._s.index_max_file_bytes:
                    continue
            except OSError:
                continue
            found.append(path)
        return found

    def parse_file(self, root: Path, path: Path) -> list[Chunk]:
        rel = path.relative_to(root).as_posix()
        text = path.read_bytes().decode("utf-8", errors="replace")
        language = self._s.index_extensions.get(path.suffix.lower())
        if language is None:
            return self._window_chunks(rel, text, "text", 1)
        try:
            chunks = self._symbol_chunks(rel, text, language)
        except Exception:
            chunks = []  # grammar hiccups degrade to whole-file chunks, never crash indexing
        if not chunks:
            return self._window_chunks(rel, text, language, 1, kind="file")
        return chunks

    def _symbol_chunks(self, rel: str, text: str, language: str) -> list[Chunk]:
        tree = get_parser(language).parse(text.encode())
        wanted = set(self._s.symbol_node_types.get(language, []))
        lines = text.splitlines()
        chunks: list[Chunk] = []

        def visit(node) -> None:
            if node.type in wanted:
                start, end = node.start_point[0], node.end_point[0]  # 0-based rows
                name_node = node.child_by_field_name("name")
                chunks.append(
                    Chunk(
                        path=rel,
                        start_line=start + 1,
                        end_line=end + 1,
                        kind=self._kind(node.type),
                        symbol=name_node.text.decode() if name_node else None,
                        language=language,
                        text="\n".join(lines[start : end + 1]),
                    )
                )
                return  # do not descend: a class chunk already contains its methods
            for child in node.children:
                visit(child)

        visit(tree.root_node)
        return self._split_oversized(chunks)

    def _window_chunks(self, rel: str, text: str, language: str, start_line: int, kind: str = "text") -> list[Chunk]:
        lines = text.splitlines()
        size = self._s.chunk_fallback_lines
        chunks: list[Chunk] = []
        for i in range(0, len(lines), size):
            window = lines[i : i + size]
            if not any(w.strip() for w in window):
                continue
            chunks.append(
                Chunk(path=rel, start_line=start_line + i, end_line=start_line + i + len(window) - 1,
                      kind=kind, symbol=None, language=language, text="\n".join(window))
            )
        return chunks

    def _split_oversized(self, chunks: list[Chunk]) -> list[Chunk]:
        """Chunks over max_chunk_chars are split into consecutive windows, keeping symbol and kind."""
        out: list[Chunk] = []
        for chunk in chunks:
            if len(chunk.text) <= self._s.max_chunk_chars:
                out.append(chunk)
                continue
            lines = chunk.text.splitlines()
            buf: list[str] = []
            buf_len = 0
            buf_start = chunk.start_line
            for offset, line in enumerate(lines):
                if buf and buf_len + len(line) > self._s.max_chunk_chars:
                    out.append(Chunk(chunk.path, buf_start, chunk.start_line + offset - 1,
                                     chunk.kind, chunk.symbol, chunk.language, "\n".join(buf)))
                    buf, buf_len, buf_start = [], 0, chunk.start_line + offset
                buf.append(line)
                buf_len += len(line) + 1
            if buf:
                out.append(Chunk(chunk.path, buf_start, chunk.end_line,
                                 chunk.kind, chunk.symbol, chunk.language, "\n".join(buf)))
        return out

    @staticmethod
    def _kind(node_type: str) -> str:
        if "class" in node_type or "interface" in node_type:
            return "class"
        if "method" in node_type or "constructor" in node_type:
            return "method"
        if "type" in node_type or "struct" in node_type or "impl" in node_type:
            return "type"
        return "function"
