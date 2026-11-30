"""Clones GitHub repositories into a local store and keeps a small JSON registry of them."""
import asyncio
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable

from app.core.config import Settings
from app.schemas.repos import FULL_NAME_PATTERN, RepoInfo, RepoList

FULL_NAME_RE = re.compile(FULL_NAME_PATTERN)

# A git runner takes argv (after "git") plus a timeout and returns stdout.
GitRunner = Callable[[list[str], float], Awaitable[str]]


class CloneError(Exception):
    """A clone failed. status_code maps the failure onto the HTTP surface."""

    status_code = 502


class RepoNotFoundError(CloneError):
    status_code = 404


class CloneTimeoutError(CloneError):
    status_code = 504


class InvalidRepoNameError(CloneError):
    status_code = 422


class RepoService:
    """Clones repos shallowly and records them in a registry. Concurrency-safe via one lock:
    cloning the same repo twice at once must not interleave."""

    def __init__(self, settings: Settings, runner: GitRunner | None = None) -> None:
        self._settings = settings
        self._store = Path(settings.repo_store_dir)
        self._registry_path = self._store / "registry.json"
        self._lock = asyncio.Lock()
        self._run_git = runner or self._run_git_subprocess

    async def clone(self, full_name: str, *, token: str | None = None) -> RepoInfo:
        """Clone owner/name into the store. Idempotent: an existing clone is returned as-is.
        A per-call token (from the extension) overrides the server-level setting."""
        if not FULL_NAME_RE.match(full_name):
            raise InvalidRepoNameError(f"'{full_name}' is not a valid owner/name")
        effective_token = token or self._settings.github_token
        async with self._lock:
            registry = self._read_registry()
            existing = registry.get(full_name)
            if existing:
                return RepoInfo(**existing, already_cloned=True)

            owner, name = full_name.split("/")
            target = self._store / owner / name
            target.parent.mkdir(parents=True, exist_ok=True)
            url = self._settings.clone_url_template.replace("{repo}", full_name)
            await self._git(
                ["clone", "--depth", str(self._settings.clone_depth), url, str(target)],
                self._settings.clone_timeout_s,
                effective_token,
            )
            sha = (await self._git(["-C", str(target), "rev-parse", "HEAD"], 30, effective_token)).strip()
            branch = (await self._git(["-C", str(target), "rev-parse", "--abbrev-ref", "HEAD"], 30, effective_token)).strip()
            info = RepoInfo(
                full_name=full_name,
                commit_sha=sha,
                default_branch=branch,
                cloned_at=datetime.now(timezone.utc),
                size_bytes=sum(f.stat().st_size for f in target.rglob("*") if f.is_file()),
            )
            registry[full_name] = info.model_dump(mode="json", exclude={"already_cloned"})
            self._write_registry(registry)
            return info

    def list_repos(self) -> RepoList:
        repos = [RepoInfo(**entry) for entry in self._read_registry().values()]
        return RepoList(repos=repos, count=len(repos))

    def get(self, owner: str, name: str) -> RepoInfo | None:
        return (entry := self._read_registry().get(f"{owner}/{name}")) and RepoInfo(**entry)

    def clone_root(self, full_name: str) -> Path:
        """Where a cloned repo lives on disk (whether or not it has been cloned)."""
        return self._store / full_name

    async def ensure_history(self, full_name: str, depth: int, *, token: str | None = None) -> bool:
        """Deepen a shallow clone so history features have commits to read.
        depth <= 0 means full history. No-op (False) when the clone already has it."""
        root = self.clone_root(full_name)
        if not (root / ".git" / "shallow").exists():
            return False
        effective_token = token or self._settings.github_token
        await self._git(
            ["-C", str(root), "fetch", "--unshallow" if depth <= 0 else f"--deepen={depth}"],
            self._settings.clone_timeout_s,
            effective_token,
        )
        return True

    async def commit_log(self, full_name: str) -> list[dict]:
        """Every commit, oldest first: sha, author, ISO date, subject."""
        root = self.clone_root(full_name)
        out = await self._git(
            ["-C", str(root), "log", "--reverse", "--format=%H%x00%an%x00%aI%x00%s"],
            self._settings.clone_timeout_s,
        )
        commits = []
        for line in out.splitlines():
            parts = line.split("\x00")
            if len(parts) == 4:
                commits.append({"sha": parts[0], "author": parts[1], "date": parts[2], "subject": parts[3]})
        return commits

    async def _git(self, args: list[str], timeout_s: float, token: str | None = None) -> str:
        # An optional token travels as a git extraheader, never inside the URL or a log line,
        # and is scrubbed from any error text before it leaves this method.
        if token:
            import base64

            header = base64.b64encode(f"x-access-token:{token}".encode()).decode()
            args = ["-c", f"http.https://github.com/.extraheader=Authorization: Basic {header}", *args]
        try:
            return await self._run_git(args, timeout_s)
        except CloneError as err:
            if token:
                err.args = tuple(str(a).replace(token, "***") for a in err.args)
            raise

    # Without credentials, git cannot tell "private" from "does not exist"; both end in an
    # auth prompt, which we disable. Any of these therefore mean "not reachable as a public repo".
    # Token scrubbing happens in _git so it covers both the server-level and per-request tokens.
    NOT_FOUND_PHRASES = (
        "not found",
        "does not exist",
        "does not appear to be a git repository",
        "could not read username",
    )

    async def _run_git_subprocess(self, args: list[str], timeout_s: float) -> str:
        proc = await asyncio.create_subprocess_exec(
            "git",
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=os.environ | {"GIT_TERMINAL_PROMPT": "0"},  # fail instead of prompting for credentials
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise CloneTimeoutError(f"git timed out after {timeout_s}s")
        if proc.returncode != 0:
            detail = stderr.decode(errors="replace").strip()
            if any(phrase in detail.lower() for phrase in self.NOT_FOUND_PHRASES):
                raise RepoNotFoundError(
                    "remote repository not found or not public (check the name, or provide a GitHub token for private repos)"
                )
            raise CloneError(detail or f"git exited {proc.returncode}")
        return stdout.decode(errors="replace")

    def _read_registry(self) -> dict:
        if not self._registry_path.exists():
            return {}
        return json.loads(self._registry_path.read_text())

    def _write_registry(self, registry: dict) -> None:
        self._store.mkdir(parents=True, exist_ok=True)
        tmp = self._registry_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(registry, indent=2))
        tmp.replace(self._registry_path)
