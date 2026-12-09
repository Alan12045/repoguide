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
