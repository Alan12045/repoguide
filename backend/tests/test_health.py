from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_ok():
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["version"]


def test_root_points_to_docs():
    assert client.get("/").json()["docs"] == "/docs"


def test_cors_allows_github():
    res = client.get("/health", headers={"Origin": "https://github.com"})
    assert res.headers["access-control-allow-origin"] == "https://github.com"
