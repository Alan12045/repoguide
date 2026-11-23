"""Repo clone/list tests. Cloning is exercised end to end against a local git repo via file://,
so the tests never touch the network. Failures are checked with an injected git runner."""
import asyncio
import subprocess

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.repo_service import CloneTimeoutError, RepoService


def make_remote(path, files: dict[str, str]) -> str:
    """Create a real git repo at path with one commit; return its HEAD sha."""
    path.mkdir(parents=True)
    for rel, content in files.items():
        f = path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content)
    git = lambda *a: subprocess.run(
        ["git", "-C", str(path), "-c", "user.email=t@t", "-c", "user.name=t", *a],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    git("init", "-q", "-b", "main")
    git("add", ".")
    git("commit", "-q", "-m", "init")
    return git("rev-parse", "HEAD")


@pytest.fixture
def remotes(tmp_path):
    root = tmp_path / "remotes"
    sha = make_remote(root / "pallets" / "flask", {"README.md": "# Flask\n", "app.py": "print('hi')\n"})
    return {"root": root, "sha": sha}


@pytest.fixture
def repo_settings(tmp_path, remotes):
    return Settings(
        repo_store_dir=str(tmp_path / "store"),
        clone_url_template="file://" + str(remotes["root"]) + "/{repo}",
        clone_timeout_s=30,
    )


@pytest.fixture
def repo_client(repo_settings):
    return TestClient(create_app(repo_settings))


def test_clone_created(repo_client, remotes, repo_settings):
    res = repo_client.post("/repos", json={"repo": "pallets/flask"})
    assert res.status_code == 201
    body = res.json()
    assert body["full_name"] == "pallets/flask"
    assert body["commit_sha"] == remotes["sha"]
    assert body["default_branch"] == "main"
    assert body["already_cloned"] is False
    assert body["size_bytes"] > 0
    clone = repo_settings.repo_store_dir + "/pallets/flask"
    assert (repo_client.app.state.settings and True)  # settings wired
    with open(f"{clone}/app.py") as f:
        assert f.read() == "print('hi')\n"


def test_clone_is_idempotent(repo_client):
    assert repo_client.post("/repos", json={"repo": "pallets/flask"}).status_code == 201
    res = repo_client.post("/repos", json={"repo": "pallets/flask"})
    assert res.status_code == 200
    assert res.json()["already_cloned"] is True


def test_list_and_get(repo_client):
    repo_client.post("/repos", json={"repo": "pallets/flask"})
    listing = repo_client.get("/repos").json()
    assert listing["count"] == 1
    assert listing["repos"][0]["full_name"] == "pallets/flask"
    assert repo_client.get("/repos/pallets/flask").status_code == 200
    assert repo_client.get("/repos/nope/missing").status_code == 404


def test_invalid_repo_name_rejected(repo_client):
    assert repo_client.post("/repos", json={"repo": "noSlash"}).status_code == 422
    assert repo_client.post("/repos", json={"repo": "a/b/c"}).status_code == 422
    assert repo_client.post("/repos", json={"repo": "../evil/x"}).status_code == 422


def test_missing_remote_is_404(repo_client):
    res = repo_client.post("/repos", json={"repo": "nope/missing"})
    assert res.status_code == 404


def test_clone_timeout_maps_to_504(repo_settings):
    async def slow_runner(args, timeout):
        raise CloneTimeoutError("git timed out after 0.01s")

    app = create_app(repo_settings)
    app.state.repo_service = RepoService(repo_settings, runner=slow_runner)
    client = TestClient(app)
    assert client.post("/repos", json={"repo": "pallets/flask"}).status_code == 504


def test_subprocess_timeout_raises_clone_timeout(repo_settings, tmp_path):
    service = RepoService(repo_settings)
    url = repo_settings.clone_url_template.replace("{repo}", "pallets/flask")
    with pytest.raises(CloneTimeoutError):
        asyncio.run(service._run_git_subprocess(["clone", url, str(tmp_path / "t")], 0.001))


def test_registry_survives_a_new_service_instance(repo_settings, remotes):
    async def go():
        first = RepoService(repo_settings)
        info = await first.clone("pallets/flask")
        again = RepoService(repo_settings)
        assert again.get("pallets", "flask").commit_sha == info.commit_sha
        assert again.list_repos().count == 1

    asyncio.run(go())


def test_per_request_token_travels_as_extraheader_and_is_scrubbed(tmp_path):
    """A token passed to clone() rides as a git extraheader and never leaks into errors."""
    from app.services.repo_service import CloneError

    calls = []

    async def runner(args, timeout_s):
        calls.append(args)
        if "rev-parse" in args:
            return "main\n" if "--abbrev-ref" in args else "abc123\n"
        return ""

    settings = Settings(repo_store_dir=str(tmp_path / "store"), clone_url_template="https://github.com/{repo}.git")
    service = RepoService(settings, runner=runner)
    info = asyncio.run(service.clone("a/b", token="tok-secret-123"))
    assert info.commit_sha == "abc123"
    clone_args = " ".join(next(a for a in calls if "clone" in a))
    assert "http.https://github.com/.extraheader=Authorization: Basic" in clone_args
    assert "tok-secret-123" not in clone_args  # only its base64 form travels

    async def failing(args, timeout_s):
        raise CloneError("fatal: tok-secret-123 appeared in stderr")

    service2 = RepoService(settings, runner=failing)
    with pytest.raises(CloneError) as err:
        asyncio.run(service2.clone("c/d", token="tok-secret-123"))
    assert "tok-secret-123" not in str(err.value)


def test_clone_endpoint_accepts_per_request_token(repo_client, repo_settings, monkeypatch):
    """The endpoint forwards the request token to the service; file:// remotes ignore it."""
    res = repo_client.post("/repos", json={"repo": "pallets/flask", "github_token": "tok-irrelevant"})
    assert res.status_code == 201
    assert "tok-irrelevant" not in res.text
