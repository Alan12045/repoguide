"""Commit-story endpoint tests: multi-era git history, injected fake LLM - no network."""
import subprocess

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.llm_service import LLMService
from app.services.story_service import StoryService

from test_answers import FakeLLM, make_remote

STORY_REPLY = '''[
  {"chapter": 1, "title": "Getting started", "summary": "The project boots up with its first code."},
  {"chapter": 2, "title": "First release", "summary": "The team ships version 1.2 and tidies up."},
  {"chapter": 3, "title": "Modern era", "summary": "Recent work polishes the request handling."}
]'''


def commit(path, message, date, author="Alan", email="alan@example.com"):
    env = {
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_DATE": date,
        "PATH": "/usr/bin:/bin:/usr/local/bin",
    }
    subprocess.run(
        ["git", "-C", str(path), "-c", f"user.name={author}", "-c", f"user.email={email}",
         "commit", "-q", "--allow-empty", "-m", message],
        check=True, env=env,
    )


@pytest.fixture
def story_setup(tmp_path):
    remotes = tmp_path / "remotes"
    remote = remotes / "pallets" / "flask"
    make_remote(remote, {"src/flask/app.py": "class Flask:\n    pass\n"})
    # Date the initial commit too, so the eras read oldest to newest.
    subprocess.run(
        ["git", "-C", str(remote), "commit", "-q", "--amend", "--no-edit", "--date=2022-01-05T10:00:00+00:00"],
        check=True,
        env={"GIT_COMMITTER_DATE": "2022-01-05T10:00:00+00:00", "PATH": "/usr/bin:/bin:/usr/local/bin"},
    )
    # Three eras: two close commits, a release, then a long silence and recent work.
    commit(remote, "add routing", "2022-01-10T10:00:00+00:00")
    commit(remote, "release version 1.2", "2022-02-01T10:00:00+00:00", author="Bhavya")
    commit(remote, "fix request handling", "2023-09-15T10:00:00+00:00", author="Bhavya")

    settings = Settings(
        repo_store_dir=str(tmp_path / "store"),
        clone_url_template="file://" + str(remotes) + "/{repo}",
        chroma_dir=str(tmp_path / "chroma"),
        clone_timeout_s=30,
    )
    app = create_app(settings)
    llm = FakeLLM(reply=STORY_REPLY)
    app.state.llm_service = llm
    app.state.story_service = StoryService(settings, app.state.repo_service, llm)
    client = TestClient(app)
    assert client.post("/repos", json={"repo": "pallets/flask"}).status_code == 201
    return client, llm


def test_story_deepens_shallow_clone_and_chapters(story_setup):
    client, llm = story_setup
    res = client.post("/repos/pallets/flask/story", json={})
    assert res.status_code == 200
    body = res.json()
    assert body["cached"] is False
    # the clone arrived depth-1; the story read all four commits anyway
    assert body["total_commits"] == 4
    assert body["contributors"] == 3  # t (init), Alan, Bhavya
    assert body["first_commit"] < body["last_commit"]
    titles = [c["title"] for c in body["chapters"]]
    assert titles == ["Getting started", "First release", "Modern era"]
    # chapter boundaries: init+routing together, release on its own, recent era after the silence
    assert [c["commits"] for c in body["chapters"]] == [2, 1, 1]
    assert body["chapters"][1]["authors"] == ["Bhavya"]
    # the LLM was grounded in real commit subjects from every era
    prompt = llm.prompts[-1]
    assert "add routing" in prompt and "release version 1.2" in prompt and "fix request handling" in prompt


def test_story_caches_per_style(story_setup):
    client, _ = story_setup
    client.post("/repos/pallets/flask/story", json={})
    res = client.get("/repos/pallets/flask/story")
    assert res.status_code == 200
    assert res.json()["cached"] is True
    assert res.json()["style"] == "normal"
    # the other style is not confused with it
    assert client.get("/repos/pallets/flask/story", params={"style": "beginner"}).status_code == 404


def test_story_get_404_before_build(story_setup):
    client, _ = story_setup
    assert client.get("/repos/pallets/flask/story").status_code == 404


def test_story_requires_clone(tmp_path):
    settings = Settings(
        repo_store_dir=str(tmp_path / "store"),
        clone_url_template="file://" + str(tmp_path / "remotes") + "/{repo}",
        chroma_dir=str(tmp_path / "chroma"),
    )
    client = TestClient(create_app(settings))
    assert client.post("/repos/pallets/flask/story", json={}).status_code == 404


def test_story_tolerates_messy_llm_json(story_setup):
    client, _ = story_setup
    client.app.state.llm_service.reply = '```json\n[{"chapter": 1, "title": "Origins", "summary": "It began."}]\n```'
    res = client.post("/repos/pallets/flask/story", json={})
    assert res.status_code == 200
    chapters = res.json()["chapters"]
    assert chapters[0]["title"] == "Origins"
    # unparsed chapters fall back to a date title and still show their facts
    assert chapters[1]["commits"] == 1
    assert chapters[1]["summary"]


def test_beginner_style_reaches_the_prompt(story_setup):
    client, llm = story_setup
    res = client.post("/repos/pallets/flask/story", json={"style": "beginner"})
    assert "plain, everyday language" in llm.prompts[-1]
    assert res.json()["style"] == "beginner"


def test_real_llm_unconfigured_returns_503(tmp_path):
    remotes = tmp_path / "remotes"
    make_remote(remotes / "pallets" / "flask", {"a.py": "x = 1\n"})
    settings = Settings(
        repo_store_dir=str(tmp_path / "store"),
        clone_url_template="file://" + str(remotes) + "/{repo}",
        chroma_dir=str(tmp_path / "chroma"),
        llm_provider="none",
    )
    app = create_app(settings)
    app.state.llm_service = LLMService(settings)
    app.state.story_service = StoryService(settings, app.state.repo_service, app.state.llm_service)
    client = TestClient(app)
    assert client.post("/repos", json={"repo": "pallets/flask"}).status_code == 201
    assert client.post("/repos/pallets/flask/story", json={}).status_code == 503
