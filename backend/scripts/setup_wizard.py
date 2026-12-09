"""RepoGuide first-run setup wizard.

Run from the repo root (``python setup.py``) or as a module from ``backend/``
(``python -m scripts.setup_wizard``). Standard library only: this runs before
``pip install -r requirements.txt``, so it cannot rely on any dependency.

Asks the new user which AI brain they want - a free Google Gemini API key or a
fully offline Ollama model - then writes ``backend/.env`` and checks that the
choice actually works before declaring success.
"""

import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BACKEND_DIR = os.path.join(ROOT, "backend")
ENV_PATH = os.path.join(BACKEND_DIR, ".env")

OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "qwen2.5:7b"
GEMINI_KEY_URL = "https://aistudio.google.com/apikey"
GEMINI_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"


def apply_env_settings(path, values):
    """Write key=value pairs into a .env file, preserving everything else.

    Existing lines for the same keys are replaced in place; new keys are
    appended. Creates the file (with a short header) when it does not exist.
    Returns the list of keys written.
    """
    lines = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    else:
        lines = [
            "# RepoGuide settings - written by the setup wizard.",
            "# Every setting is documented in .env.example next to this file.",
        ]
    remaining = dict(values)
    out = []
    for line in lines:
        key = line.split("=", 1)[0].strip()
        if key and key in remaining:
            out.append("%s=%s" % (key, remaining.pop(key)))
        else:
            out.append(line)
    for key, value in remaining.items():
        out.append("%s=%s" % (key, value))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    return list(values)


def check_gemini_key(key):
    """True if the key works, False if Google rejects it, None if unreachable."""
    url = "%s?key=%s" % (GEMINI_MODELS_URL, urllib.parse.quote(key, safe=""))
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            return resp.status == 200
    except urllib.error.HTTPError:
        return False
    except (urllib.error.URLError, OSError):
        return None


def ollama_models():
    """List of pulled Ollama model names, or None when Ollama is unreachable."""
    try:
        with urllib.request.urlopen(OLLAMA_BASE_URL + "/api/tags", timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return [m.get("name", "") for m in data.get("models", [])]
    except (urllib.error.URLError, OSError, ValueError):
        return None


def ask(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print("\nSetup cancelled - run it again anytime.")
        sys.exit(1)


def offer_dependency_install():
    try:
        import fastapi  # noqa: F401
        return
    except ImportError:
        pass
    print("First, the backend's Python packages.")
    if ask("Install them now (pip install -r backend/requirements.txt)? [Y/n] ").lower() not in ("", "y", "yes"):
        print("Skipped - run: pip install -r backend/requirements.txt")
        return
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", "-r", os.path.join(BACKEND_DIR, "requirements.txt")]
    )


def setup_gemini():
    print()
    print("Get your free key first (about 2 minutes, no credit card):")
    print("  1. Open %s" % GEMINI_KEY_URL)
    print("  2. Sign in with any Google account and accept the terms.")
    print("  3. Click 'Create API key' (or copy the key already listed).")
    print()
    while True:
        key = ask("Paste your Gemini API key here: ")
        if key:
            break
        print("Nothing pasted - try again (or Ctrl+C to quit).")
    print("Checking the key with Google...")
    ok = check_gemini_key(key)
    if ok is True:
        print("Key works.")
    elif ok is False:
        print("WARNING: Google rejected that key. Check you copied the whole thing.")
        if ask("Save it anyway? [y/N] ").lower() not in ("y", "yes"):
            print("Not saved - run the wizard again when you have the key.")
            sys.exit(1)
    else:
        print("WARNING: could not reach Google to verify (offline?). Saving anyway;")
        print("if answers fail later, re-check the key.")
    apply_env_settings(ENV_PATH, {
        "REPOGUIDE_LLM_PROVIDER": "gemini",
        "REPOGUIDE_GEMINI_API_KEY": key,
    })


def setup_ollama():
    print()
    while True:
        models = ollama_models()
        if models is not None:
            break
        print("Ollama is not answering on %s yet." % OLLAMA_BASE_URL)
        print("  1. Install it from https://ollama.com (Mac: brew install ollama)")
        print("  2. Start it: run 'ollama serve' (the desktop app starts it for you)")
        if ask("Press Enter to check again, or type 'skip' to do this later: ").lower() == "skip":
            print("No problem - run the wizard again once Ollama is up.")
            sys.exit(1)
    print("Ollama is running.")
    model = DEFAULT_OLLAMA_MODEL
    have = {m.split(":")[0] + ":" + (m.split(":")[1] if ":" in m else "latest") for m in models}
    names = {m.split(":")[0] for m in models}
    if model not in have and model.split(":")[0] not in names:
        print("The model %s is not downloaded yet (about 5GB, one time)." % model)
        if shutil.which("ollama") and ask("Download it now (ollama pull %s)? [Y/n] " % model).lower() in ("", "y", "yes"):
            subprocess.check_call(["ollama", "pull", model])
        else:
            print("When ready, run: ollama pull %s" % model)
    else:
        print("Model %s is already downloaded." % model)
    apply_env_settings(ENV_PATH, {
        "REPOGUIDE_LLM_PROVIDER": "ollama",
        "REPOGUIDE_OLLAMA_MODEL": model,
    })


def main():
    print("=" * 60)
    print("RepoGuide setup")
    print("=" * 60)
    if os.path.exists(ENV_PATH):
        print("Found an existing backend/.env - your choice below will update it,")
        print("everything else in the file stays as it is.")
        print()
    offer_dependency_install()
    print()
    print("Which AI should RepoGuide use?")
    print("  1) Gemini  - free API key from Google, best answers, needs internet")
    print("  2) Ollama  - runs fully offline on this computer, no key needed")
    choice = ask("Choose 1 or 2: ")
    if choice == "1":
        setup_gemini()
    elif choice == "2":
        setup_ollama()
    else:
        print("Please run again and enter 1 or 2.")
        sys.exit(1)
    print()
    print("Setup done. Settings saved to backend/.env")
    print()
    print("Now start RepoGuide:")
    print("  1. cd backend && uvicorn app.main:app --port 8000")
    print("  2. In Chrome: chrome://extensions > Developer mode > Load unpacked >")
    print("     pick the extension/ folder")
    print("  3. Open any repo on github.com and click the RepoGuide button.")


if __name__ == "__main__":
    main()
