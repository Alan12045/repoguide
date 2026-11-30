"""Commit story: how the project evolved, told from its own git history.

Clones arrive shallow (depth 1), so the first story request deepens the history
(configurable: full by default). Commits are split into chapters at long silences
and release-looking commits, and one LLM pass names and narrates each chapter,
grounded in sampled commit subjects. Cached per repo and style."""
import json
import re
from collections import Counter
from datetime import datetime, timezone

from app.core.config import Settings
from app.schemas.answers import StoryChapter, StoryResponse
from app.services import prompts
from app.services.llm_service import LLMService
from app.services.repo_service import RepoService


class StoryError(Exception):
    status_code = 409


class StoryService:
    def __init__(self, settings: Settings, repos: RepoService, llm: LLMService) -> None:
        self._s = settings
        self._repos = repos
        self._llm = llm
        from pathlib import Path

        self._cache_path = Path(settings.chroma_dir) / "stories.json"

    async def build(self, full_name: str, style: str = "normal", *, token: str | None = None) -> StoryResponse:
        if style not in ("normal", "beginner"):
            style = "normal"
        await self._repos.ensure_history(full_name, self._s.story_fetch_depth, token=token)
        commits = await self._repos.commit_log(full_name)
        if not commits:
            raise StoryError(f"'{full_name}' has no commit history to read")

        truncated = False
        if len(commits) > self._s.story_max_commits:
            # Keep the origin and the present; the middle is what gets sampled away.
            keep = self._s.story_max_commits // 2
            commits = commits[:keep] + commits[-keep:]
            truncated = True

        chapters = self._chapters(commits)
        narrated = await self._narrate(full_name, chapters, style)

        record = {
            "full_name": full_name,
            "total_commits": len(commits),
            "contributors": len({c["author"] for c in commits}),
            "first_commit": commits[0]["date"],
            "last_commit": commits[-1]["date"],
            "truncated": truncated,
            "chapters": [c.model_dump() for c in narrated],
            "style": style,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "provider": self._llm.provider,
            "model": self._llm.model,
        }
        cache = self._read_all()
        cache[f"{full_name}::{style}"] = record
        self._write_all(cache)
        return StoryResponse(**record, cached=False)

    def get_cached(self, full_name: str, style: str = "normal") -> StoryResponse | None:
        record = self._read_all().get(f"{full_name}::{style}")
        if not record:
            return None
        return StoryResponse(**record, cached=True)

    # ---- chapters ---------------------------------------------------------

    def _chapters(self, commits: list[dict]) -> list[list[dict]]:
        """Split at long silences or release-looking commits (start of a new era)."""
        release = re.compile(self._s.story_release_pattern)
        chapters: list[list[dict]] = [[commits[0]]]
        for prev, current in zip(commits, commits[1:]):
            gap = (self._day(current["date"]) - self._day(prev["date"])).days
            if gap > self._s.story_chapter_gap_days or release.search(current["subject"]):
                chapters.append([])
            chapters[-1].append(current)
        # Too many chapters reads like a changelog, not a story: merge the smallest
        # into a neighbour until the count is readable.
        while len(chapters) > self._s.story_max_chapters:
            smallest = min(range(len(chapters)), key=lambda i: len(chapters[i]))
            if smallest == 0:
                chapters[1] = chapters[0] + chapters[1]
            else:
                chapters[smallest - 1] = chapters[smallest - 1] + chapters[smallest]
            del chapters[smallest]
        return chapters

    @staticmethod
    def _day(iso: str) -> datetime:
        return datetime.fromisoformat(iso)

    # ---- narration --------------------------------------------------------

    async def _narrate(self, full_name: str, chapters: list[list[dict]], style: str) -> list[StoryChapter]:
        blocks = []
        for i, chapter in enumerate(chapters, 1):
            authors = [a for a, _ in Counter(c["author"] for c in chapter).most_common(3)]
            subjects = self._sample([c["subject"] for c in chapter], self._s.story_chapter_sample)
            blocks.append(
                f"Chapter {i}: {chapter[0]['date'][:10]} to {chapter[-1]['date'][:10]}, "
                f"{len(chapter)} commits, top authors: {', '.join(authors)}\n"
                + "\n".join(f"  - {s}" for s in subjects)
            )
        prompt = prompts.STORY_TEMPLATE.format(
            repo=full_name,
            chapters="\n\n".join(blocks),
            style_note=prompts.BEGINNER_NOTE if style == "beginner" else "",
        )
        reply = await self._llm.generate(prompt, max_tokens=self._s.llm_max_answer_tokens)
        parsed = self._parse(reply, len(chapters))

        result = []
        for i, chapter in enumerate(chapters, 1):
            title, summary = parsed.get(i, ("", ""))
            authors = [a for a, _ in Counter(c["author"] for c in chapter).most_common(3)]
            result.append(
                StoryChapter(
                    title=title or f"{chapter[0]['date'][:10]} era",
                    start=chapter[0]["date"][:10],
                    end=chapter[-1]["date"][:10],
                    commits=len(chapter),
                    authors=authors,
                    summary=summary or "No narration available for this chapter.",
                )
            )
        return result

    @staticmethod
    def _sample(subjects: list[str], n: int) -> list[str]:
        """First few, last few and an even spread between: the era's shape, not its noise."""
        if len(subjects) <= n:
            return subjects
        head = subjects[:3]
        tail = subjects[-3:]
        middle_count = n - len(head) - len(tail)
        middle = subjects[3:-3]
        step = max(1, len(middle) // middle_count)
        return head + middle[::step][:middle_count] + tail

    @staticmethod
    def _parse(text: str, count: int) -> dict[int, tuple[str, str]]:
        """JSON array first (what the prompt asks for); a malformed reply simply leaves
        chapters with their date-based fallback titles instead of failing the story."""
        cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
        try:
            data = json.loads(cleaned)
            if isinstance(data, list):
                out = {}
                for item in data:
                    if isinstance(item, dict) and isinstance(item.get("chapter"), int):
                        if 1 <= item["chapter"] <= count and item.get("summary"):
                            out[item["chapter"]] = (str(item.get("title", "")).strip(), str(item["summary"]).strip())
                return out
        except (json.JSONDecodeError, TypeError):
            pass
        return {}

    def _read_all(self) -> dict:
        if not self._cache_path.exists():
            return {}
        return json.loads(self._cache_path.read_text())

    def _write_all(self, records: dict) -> None:
        self._cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(records, indent=2))
        tmp.replace(self._cache_path)
