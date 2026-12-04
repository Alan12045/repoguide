"""Fully-offline mode: the Ollama provider answers against a local model with no API key.
A stub /api/generate server stands in for Ollama; the round-trip is real HTTP."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.answer_service import AnswerService
from app.services.index_service import IndexService

from test_answers import FakeEmbedding, make_remote
from test_hardening import make_settings


class _OllamaStub(BaseHTTPRequestHandler):
    def do_POST(self):
        assert self.path == "/api/generate"
        length = int(self.headers["content-length"])
        body = json.loads(self.rfile.read(length))
        assert body["model"] == "test-model"
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"response": "Offline answer from the local model."}).encode())

    def log_message(self, *args):  # keep test output clean
        pass


@pytest.fixture
def ollama_stub():
    server = HTTPServer(("127.0.0.1", 0), _OllamaStub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_ask_works_fully_offline(tmp_path, ollama_stub):
    make_remote(tmp_path / "remotes" / "pallets" / "flask", {"app.py": "def create_app():\n    return 'app'\n"})
    settings = make_settings(
        tmp_path,
        llm_provider="ollama",
        ollama_base_url=ollama_stub,
        ollama_model="test-model",
        rerank_enabled=False,
        answer_min_vector=0.0,  # fake embeddings: always "covered"
    )
    app = create_app(settings)
    app.state.index_service = IndexService(settings, app.state.parser_service, embedding_function=FakeEmbedding())
    # Rewire the answer service to the fake index; the LLM service stays real, pointed
    # at the Ollama stub - the provider round-trip is what this test proves.
    app.state.answer_service = AnswerService(settings, app.state.index_service, app.state.llm_service)
    client = TestClient(app)
    assert client.post("/repos", json={"repo": "pallets/flask"}).status_code == 201
    assert client.post("/repos/pallets/flask/index").status_code == 200
    res = client.post("/repos/pallets/flask/ask", json={"question": "how is the app created?"})
    assert res.status_code == 200
    data = res.json()
    assert data["answer"] == "Offline answer from the local model."
    assert data["provider"] == "ollama"
    assert data["model"] == "test-model"


def test_offline_ollama_down_reports_503(tmp_path):
    make_remote(tmp_path / "remotes" / "pallets" / "flask", {"app.py": "x = 1\n"})
    settings = make_settings(
        tmp_path, llm_provider="ollama", ollama_base_url="http://127.0.0.1:9", rerank_enabled=False,
        answer_min_vector=0.0,
    )
    app = create_app(settings)
    app.state.index_service = IndexService(settings, app.state.parser_service, embedding_function=FakeEmbedding())
    app.state.answer_service = AnswerService(settings, app.state.index_service, app.state.llm_service)
    client = TestClient(app)
    client.post("/repos", json={"repo": "pallets/flask"})
    client.post("/repos/pallets/flask/index")
    res = client.post("/repos/pallets/flask/ask", json={"question": "hi"})
    assert res.status_code == 503
    assert "ollama" in res.json()["detail"].lower()
