"""Records thumbs-up/down ratings on answers as JSON lines, for later quality review."""
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import Settings


class FeedbackService:
    """Appends one JSON object per rating to a JSONL file under a lock, so concurrent
    requests never interleave a line. Long inputs are truncated by config."""

    def __init__(self, settings: Settings) -> None:
        self._s = settings
        self._path = Path(settings.feedback_path)
        self._lock = threading.Lock()

    def record(self, full_name: str, question: str, answer: str, rating: str, style: str) -> dict:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "repo": full_name,
            "rating": rating,
            "style": style,
            "question": question[: self._s.feedback_max_question_chars],
            "answer_excerpt": answer[: self._s.feedback_max_answer_chars],
        }
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def count(self) -> int:
        if not self._path.exists():
            return 0
        with self._path.open(encoding="utf-8") as fh:
            return sum(1 for line in fh if line.strip())
