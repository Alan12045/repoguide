"""Tests for the first-run setup wizard's .env writer (pure function, no network)."""

from scripts.setup_wizard import apply_env_settings


def test_apply_env_settings_creates_file_with_header(tmp_path):
    env = tmp_path / ".env"
    written = apply_env_settings(str(env), {
        "REPOGUIDE_LLM_PROVIDER": "gemini",
        "REPOGUIDE_GEMINI_API_KEY": "test-key-123",
    })
    text = env.read_text()
    assert "REPOGUIDE_LLM_PROVIDER=gemini" in text
    assert "REPOGUIDE_GEMINI_API_KEY=test-key-123" in text
    assert ".env.example" in text  # header points at the documented reference
    assert set(written) == {"REPOGUIDE_LLM_PROVIDER", "REPOGUIDE_GEMINI_API_KEY"}


def test_apply_env_settings_updates_in_place_and_preserves_the_rest(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        "# my comment\n"
        "REPOGUIDE_LLM_PROVIDER=gemini\n"
        "REPOGUIDE_GEMINI_API_KEY=old-key\n"
        "REPOGUIDE_LOG_LEVEL=debug\n"
    )
    apply_env_settings(str(env), {
        "REPOGUIDE_LLM_PROVIDER": "ollama",
        "REPOGUIDE_OLLAMA_MODEL": "qwen2.5:7b",
    })
    text = env.read_text()
    assert "# my comment" in text
    assert "REPOGUIDE_LOG_LEVEL=debug" in text
    assert "REPOGUIDE_LLM_PROVIDER=ollama" in text
    assert "REPOGUIDE_GEMINI_API_KEY=old-key" in text  # untouched keys survive a provider switch
    assert "REPOGUIDE_OLLAMA_MODEL=qwen2.5:7b" in text
    # the provider line was replaced, not duplicated
    assert text.count("REPOGUIDE_LLM_PROVIDER=") == 1


"""Tests for the dependency pre-flight check (the Dec 9 Windows bug: a machine
with fastapi already installed skipped the install and crashed on chromadb)."""

import importlib.util
import subprocess  # noqa: F401  (patched in tests)
import sys

import pytest

from scripts import setup_wizard
from scripts.setup_wizard import missing_modules, offer_dependency_install


def _fake_find_spec(present):
    def find_spec(name):
        return object() if name in present else None
    return find_spec


def test_missing_modules_checks_every_requirement_not_just_fastapi(monkeypatch):
    # A machine that already has fastapi+uvicorn must still report chromadb missing.
    present = {"fastapi", "uvicorn", "pydantic", "pydantic_settings", "httpx", "pytest"}
    monkeypatch.setattr(importlib.util, "find_spec", _fake_find_spec(present))
    missing = missing_modules()
    assert "fastapi" not in missing
    assert "chromadb" in missing
    assert "tree-sitter" in missing
    assert "flashrank" in missing


def test_missing_modules_empty_when_all_installed(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object())
    assert missing_modules() == []


def test_offer_install_skips_pip_when_nothing_missing(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object())
    def boom(*args, **kwargs):
        raise AssertionError("pip must not run when everything is installed")
    monkeypatch.setattr(subprocess, "check_call", boom)
    offer_dependency_install()  # returns without asking or installing


def test_offer_install_fails_loudly_when_packages_still_missing(monkeypatch):
    # pip "succeeds" but the import probe still fails afterwards -> exit(1).
    monkeypatch.setattr(importlib.util, "find_spec", _fake_find_spec({"fastapi"}))
    monkeypatch.setattr(setup_wizard, "ask", lambda prompt: "y")
    monkeypatch.setattr(subprocess, "check_call", lambda *a, **k: 0)
    with pytest.raises(SystemExit) as exc:
        offer_dependency_install()
    assert exc.value.code == 1


def test_offer_install_verifies_successful_install(monkeypatch):
    state = {"installed": False}

    def find_spec(name):
        if state["installed"] or name in ("fastapi", "uvicorn"):
            return object()
        return None

    def check_call(cmd, *args, **kwargs):
        assert cmd[:3] == [sys.executable, "-m", "pip"]
        state["installed"] = True

    monkeypatch.setattr(importlib.util, "find_spec", find_spec)
    monkeypatch.setattr(setup_wizard, "ask", lambda prompt: "")
    monkeypatch.setattr(subprocess, "check_call", check_call)
    offer_dependency_install()  # no SystemExit
    assert state["installed"]
