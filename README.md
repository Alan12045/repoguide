# RepoGuide

Understand any GitHub repository without reading all of it. RepoGuide is a Chrome extension with a Python backend: it explains files and folders, answers questions with file-and-line proof, and finds similar projects.

## Layout

- `extension/` Manifest V3 Chrome extension (content script, side panel, popup)
- `backend/` FastAPI service (indexing, retrieval and answers arrive in later commits)
- `docs/` architecture notes, see `docs/ARCHITECTURE.md`

## Run it locally

Backend:

    cd backend
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    uvicorn app.main:app --reload --port 8000
    cp .env.example .env   # optional, all settings are REPOGUIDE_* environment variables
    pytest

Extension: open `chrome://extensions`, turn on Developer mode, choose **Load unpacked**, and select the `extension/` folder. Open any repo on github.com and click **RepoGuide** next to Star.

The backend URL defaults to `http://localhost:8000` and can be changed from the extension popup.
