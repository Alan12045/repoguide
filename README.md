# RepoGuide

Understand any GitHub repository without reading all of it. RepoGuide is a Chrome extension with a Python backend: it explains files and folders, traces the impact of changing a file, tells the commit history as a story, answers questions with file-and-line proof, and finds similar projects.

![RepoGuide demo](docs/explainer.gif)

**[Watch the 45-second narrated demo](docs/explainer.mp4)** (the GIF above is silent), or read the full tour in [docs/EXPLAINER.md](docs/EXPLAINER.md).

## What works today

- RepoGuide button in the GitHub repo header opens a side panel.
- The panel shows a repository summary (description, language, stars, forks, open issues, license, topics and a README excerpt) from the GitHub API, plus a cached AI summary written by the backend.
- The Ask tab answers real questions: the backend clones and indexes the repo on first ask, then replies with answers whose every claim links to the exact file and lines. Citations open the matching lines on GitHub.
- Private repos work: paste a GitHub personal access token in the popup. It is stored only on the device (never synced), sent to the GitHub API for metadata and to the backend for the clone.
- Toolbar popup shows backend health and lets you change the backend URL.
- Backend can shallow-clone any public GitHub repo into its local store and list what it holds: `POST /repos`, `GET /repos`, `GET /repos/{owner}/{name}` (see /docs).
- Backend indexes cloned repos: tree-sitter splits code into functions/classes with exact line ranges, chunks are embedded locally (MiniLM, no API key) into Chroma. `POST /repos/{owner}/{name}/index`, then `POST .../search` for semantic search over chunks.
- Backend answers questions with numbered citations into the indexed chunks: `POST /repos/{owner}/{name}/ask`. Retrieval is hybrid (vector similarity fused with BM25 keyword ranking, with per-file diversity), and the top candidates are re-scored by a local cross-encoder reranker (FlashRank, ~22MB ONNX model, no API key), blended with the fused rank so neither signal alone decides; if the reranker is missing, retrieval simply runs hybrid. An honesty gate declines questions the repo cannot answer instead of guessing (`grounded: false`). It can also write a repo summary grounded in the README, manifest, top-level layout and sampled symbols: `POST /repos/{owner}/{name}/summary` (cached, `GET` reads the cache).
- Retrieval quality is measured, not guessed: `python -m scripts.eval_retrieval` runs a fixed question set against an indexed repo and reports hit@5 for vector-only vs hybrid vs hybrid+rerank, plus the honesty-gate signals for off-topic questions. Current scores on flask: 8/10, 9/10, 10/10.
- Performance: one shared MiniLM embedding model serves the indexer and the similar-repos ranker (lazy, loaded once); the Similar tab's per-topic GitHub searches run concurrently (~12x faster on that step); BM25 indexes, summaries, maps and similar results are all cached on disk.
- Similar repos: the panel's Similar tab searches GitHub for projects that share the repo's topics and language (skipping topics that just name the repo itself), ranks them by how close their topic and project are to this repo - a blend of topic overlap and project-purpose similarity, with stars only as a tiebreak - and shows the match score and shared topics on each card. One grounded line per project says why it is worth a look (`POST /repos/{owner}/{name}/similar`, cached; `GET` reads the cache). Works from GitHub metadata alone - no indexing needed. Clicking a project opens it on GitHub.
- A purpose map: the panel's Map tab writes one grounded line per top-level folder - what it is for in the project - from a single pass over the indexed code (`POST /repos/{owner}/{name}/map`, cached; `GET` reads the cache). Clicking a folder explains it in depth.
- A "Plain language" toggle in the panel footer switches answers, explanations, the map and similar-reason lines to beginner-friendly wording (a `style` parameter on /ask, /explain, /map and /similar); it syncs across the user's browsers.
- One-click explanations anywhere on GitHub: every file and folder row in the file tree gets an Explain button on hover, and file/folder pages get one next to the path. The backend explains from that path's own indexed chunks with citations: `POST /repos/{owner}/{name}/explain`. File explains walk through the important classes, functions and constants; folder explains go deeper - why the folder matters to the project, what each important file does for that role, and how the rest of the codebase uses it, citing the referencing files. Paths with no indexed code (binary, skipped) get a plain "nothing to explain" answer, no LLM call.
- Impact view: after a file is explained, a "What breaks if this changes?" chip traces that file's blast radius - what it uses, what uses it, and how far a change ripples through the repo. The backend builds the repo's import graph from the indexed files (Python imports resolved to modules, relative JS/TS imports resolved to files, import-line hints for other compiled languages; docs and prose never count as dependencies), walks it breadth-first for the transitive blast radius, and asks the LLM for a grounded summary covering what the file does, what breaks if it is edited, and what happens to the project if it is removed: `POST /repos/{owner}/{name}/impact` (cached per file, `GET` reads the cache). A Technical / Plain English toggle on the card rewrites the summary in either register (both are cached per file and style), and every listed file links to it on GitHub.
- Commit story: the panel's Story tab tells how the project evolved as a timeline of eras. The backend deepens the shallow clone for history on first call (full history by default, configurable), splits the commits into chapters at long silences and release-looking commits, and one grounded LLM pass names and narrates each era from its own commit subjects: `POST /repos/{owner}/{name}/story` (cached per style, `GET` reads the cache). Private repos work - the extension's token travels with the story request so the deepen can authenticate, and it is never stored server-side.
- The LLM provider is configurable: Gemini (API key), Ollama (local, no key), or none (endpoints answer 503 until configured). See `.env.example`. With Ollama, RepoGuide runs fully offline - see "Run fully offline with Ollama" below.
- Chat history and export: the Ask thread is saved per repo on the user's machine (capped, local browser storage only) and comes back after panel closes, reloads and restarts - restored answers keep their citations and feedback buttons. A toolbar above the thread exports the whole conversation as a Markdown file (questions as headings, answers verbatim, sources linked to the exact lines on GitHub) or clears the saved history. Every answer also has a copy button.
- Answer feedback: every chat answer carries thumbs up/down buttons; a rating is sent once, the buttons collapse to a thank-you, and the backend appends it as a JSON line (question, truncated answer, rating, style) to a feedback log for quality review (`POST /repos/{owner}/{name}/feedback`).
- Hardening: every request is logged as one line (method, path, status, milliseconds - never bodies, so tokens and questions cannot leak into logs) and responses carry nosniff + no-referrer headers. `{owner}/{name}` path segments are validated (GitHub characters, never `.` or `..`) so a crafted URL cannot walk out of the repo store. Mutating API calls are rate-limited per client (sliding window, `429` + `Retry-After`, plain-English detail the panel shows with its Retry button; reads are never limited, configurable or off). Two concurrent index runs for the same repo are refused with `409`. Transient LLM failures (5xx, 429, network wobble) get a short backoff and one retry before the error surfaces.

## Layout

- `extension/` Manifest V3 Chrome extension (content script, side panel, popup)
- `backend/` FastAPI service (clones, stores, indexes and answers questions about repos)
- `setup.py` first-run wizard: asks Gemini key or offline Ollama, writes `backend/.env`, checks it works
- `docs/` architecture notes (`docs/ARCHITECTURE.md`), the API key setup guide (`docs/API_SETUP.md`), the explainer doc (`docs/EXPLAINER.md`) and the explainer video (`docs/explainer.mp4`)

## Run it locally

Guided setup (recommended for the first time): run `python setup.py` from the repo root. It installs the backend packages, asks whether you want a free Gemini API key or fully-offline Ollama, writes `backend/.env` for you and checks that your choice actually works.

Manual setup:

Backend:

    cd backend
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    uvicorn app.main:app --reload --port 8000
    cp .env.example .env   # optional, all settings are REPOGUIDE_* environment variables
    pytest

New to API keys? [docs/API_SETUP.md](docs/API_SETUP.md) walks you through getting a free Gemini key and plugging it in, step by step (the `python setup.py` wizard above automates the same thing).

Extension: open `chrome://extensions`, turn on Developer mode, choose **Load unpacked**, and select the `extension/` folder. Open any repo on github.com and click **RepoGuide** next to Star.

The backend URL defaults to `http://localhost:8000` and can be changed from the extension popup.

## Run fully offline with Ollama

RepoGuide can run its AI entirely on your machine - no API key, no internet, nothing leaves your PC. [Ollama](https://ollama.com) is a free app that runs AI models locally; RepoGuide then sends its questions to that local model instead of Gemini.

1. Install Ollama from [ollama.com](https://ollama.com) (on macOS: `brew install ollama`).
2. Start it: `ollama serve` (the desktop app starts it for you).
3. Download the model once: `ollama pull qwen2.5:7b` (~5GB, then it lives on your disk).
4. Point RepoGuide at it in `backend/.env`:

       REPOGUIDE_LLM_PROVIDER=ollama
       REPOGUIDE_OLLAMA_MODEL=qwen2.5:7b

5. Restart the backend. To prove it is fully offline, turn your Wi-Fi off and ask a question about a repo you already indexed - it still answers.

What runs where: tree-sitter chunking, MiniLM embeddings, BM25 keyword search, the FlashRank reranker and the Ollama model all run on your machine, and every answer carries the provider and model that wrote it (`provider` / `model` on the API response). After a repo is indexed once, Ask, Explain, Map, Story and Impact work with the internet off. Two things still need internet by nature: cloning a repo the first time (it downloads the code), and the Similar tab (it searches GitHub for look-alike projects). If Ollama is unreachable the backend answers `503` with a plain-English message instead of failing halfway.

Trade-off: a small local model is less sharp than Gemini - good for offline demos and privacy-sensitive repos. To go back, set `REPOGUIDE_LLM_PROVIDER=gemini` with your key (or leave the provider unset for `503`s).

## Tests

    cd backend && pytest

92 tests cover the API, indexing, retrieval, rate limiting, caching, offline mode, the setup wizard and the extension-facing contract.
