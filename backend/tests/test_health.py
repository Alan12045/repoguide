def test_health_ok(client, settings):
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["version"] == settings.version


def test_root_points_to_docs(client, settings):
    body = client.get("/").json()
    assert body["docs"] == settings.docs_url
    assert body["name"] == settings.app_name


def test_cors_allows_configured_origin(client):
    res = client.get("/health", headers={"Origin": "https://github.com"})
    assert res.headers["access-control-allow-origin"] == "https://github.com"


def test_cors_allows_extension_origin(client):
    origin = "chrome-extension://abcdefghijklmnop"
    res = client.get("/health", headers={"Origin": origin})
    assert res.headers["access-control-allow-origin"] == origin


def test_cors_rejects_unknown_origin(client):
    res = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in res.headers


def test_settings_read_from_environment(monkeypatch):
    from app.core.config import Settings

    monkeypatch.setenv("REPOGUIDE_MAX_REPO_FILES", "42")
    monkeypatch.setenv("REPOGUIDE_API_PREFIX", "/v1")
    assert Settings().max_repo_files == 42
    assert Settings().api_prefix == "/v1"


def test_api_prefix_applies():
    from app.core.config import Settings
    from app.main import create_app
    from fastapi.testclient import TestClient

    client = TestClient(create_app(Settings(api_prefix="/v1")))
    assert client.get("/v1/health").status_code == 200
    assert client.get("/health").status_code == 404
