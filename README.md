# RepoGuide

Understand any GitHub repository without reading all of it. RepoGuide is a Chrome extension with a Python backend: it explains files and folders, answers questions with file-and-line proof, and finds similar projects.

## What works today

- RepoGuide button in the GitHub repo header opens a side panel.
- The panel shows a repository summary (description, language, stars, forks, open issues, license, topics and a README excerpt) from the GitHub API.
- The Ask tab is a working chat interface; answers with file-and-line citations arrive once the backend indexing lands.
- Toolbar popup shows backend health and lets you change the backend URL.
- Backend can shallow-clone any public GitHub repo into its local store and list what it holds: `POST /repos`, `GET /repos`, `GET /repos/{owner}/{name}` (see /docs).
- Backend indexes cloned repos: tree-sitter splits code into functions/classes with exact line ranges, chunks are embedded locally (MiniLM, no API key) into Chroma. `POST /repos/{owner}/{name}/index`, then `POST .../search` for semantic search over chunks. Answers with citations use this next.

## Layout

- `extension/` Manifest V3 Chrome extension (content script, side panel, popup)
- `backend/` FastAPI service (clones and stores repos; indexing, retrieval and answers arrive in later commits)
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
