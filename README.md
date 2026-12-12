# RepoGuide

**Read a codebase by asking it questions.**

RepoGuide is a Chrome extension with a local Python backend that makes any GitHub repository explain itself. Open a repo, click **RepoGuide** next to Star, and a side panel answers questions about the code with citations to exact files and lines, explains any file or folder, maps what each folder is for, traces what breaks when a file changes, tells the commit history as a story, and finds similar projects.

The backend runs on your own machine: repositories are cloned, indexed and searched locally, and every answer shows the code it was built from.

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
![Manifest V3](https://img.shields.io/badge/Chrome-Manifest%20V3-4285F4)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB)

![RepoGuide demo](docs/explainer.gif)

[45-second narrated demo](docs/explainer.mp4) · [Feature tour](docs/EXPLAINER.md) · [Architecture](docs/ARCHITECTURE.md) · [API key setup](docs/API_SETUP.md)

## Contents

- [Why RepoGuide](#why-repoguide)
- [Features](#features)
- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Quickstart](#quickstart)
- [Configuration](#configuration)
- [Choosing a model](#choosing-a-model)
- [Privacy and data flow](#privacy-and-data-flow)
- [Using the panel](#using-the-panel)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Limitations](#limitations)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)

## Why RepoGuide

Understanding an unfamiliar repository is mostly a navigation problem: find the entry point, work out which folders matter, follow the imports, and guess what a change will break. That reading pass is slow, and the answer usually lives in five files at once.

RepoGuide is built for people who have to read code they did not write: someone joining a project, a reviewer opening a pull request in an unfamiliar area, a student reading a library they want to learn from.

RepoGuide does that pass for you and shows its evidence. Answers cite the files and line ranges they were built from, and when the retrieved code does not support an answer the backend declines instead of inventing one. Nothing is guessed about your repository that the repository itself does not say.

## Features

**Ask with proof.** Ask anything about the code. Retrieval is hybrid: vector similarity fused with BM25 keyword ranking, then re-scored by a local cross-encoder. The answer carries `[n]` citations that open the exact lines on GitHub. An honesty gate checks the evidence before the model is called, so off-topic questions get "not covered by this repository" instead of a plausible guess.

**Explain any file or folder.** Every file and folder row in the file tree gets an Explain button on hover, and file pages get one next to the path. File explanations walk through the important classes, functions and constants. Folder explanations cover why the folder matters, what each important file does for that role, and how the rest of the codebase uses it, citing the files that import it.

**Impact analysis.** After a file is explained, **What breaks if this changes?** builds the repository's import graph and walks the blast radius: what the file uses, what uses it, and how far a change ripples out. A Technical / Plain English toggle rewrites the summary in either register.

**Purpose map.** One grounded line per top-level folder, saying what that folder is for in this project. Click a folder to get the in-depth explanation.

**Commit story.** The repository's history as a timeline of eras. The backend deepens the clone to full history on first use, splits the commits into chapters at long silences and release-looking commits, and narrates each era from its own commit subjects.

**Similar projects.** Projects that share the repository's topics and language, ranked by how close the topic and the project purpose are, with stars used only as a tiebreak. Each card carries one grounded line on why it is worth a look.

**Repository summary.** Description, language, stars, forks, open issues, license, topics and a README excerpt from the GitHub API, plus an AI summary written from the README, the manifest, the top-level layout and sampled symbols. Summaries are cached.

**Plain language mode.** A footer toggle rewrites answers, explanations, map lines and similar-project reasons for beginners. The choice follows you across browsers.

**Saved conversations.** The Ask thread is kept per repository in local browser storage and restored across panel closes, reloads and restarts, citations and feedback buttons intact. A toolbar above the thread exports the conversation as Markdown (questions as headings, answers verbatim, sources linked to the exact lines) or clears it. Every answer also has a copy button.

**Answer feedback.** Thumbs up and down under each answer, appended to a local JSONL log for quality review.

## How it works

```
GitHub page
└── extension panel (content script, Manifest V3)
    └── service worker
        └── FastAPI backend on 127.0.0.1:8000
            ├── clone     shallow git clone into a local store
            ├── parse     tree-sitter: one chunk per function, class or method
            ├── index     local MiniLM embeddings into Chroma, plus a BM25 index
            ├── retrieve  vector + keyword candidates, reciprocal rank fusion, FlashRank rerank
            ├── gate      evidence must clear both bars, otherwise decline
            └── answer    configured LLM, answer with [n] citations
```

- **Cloning** is shallow by default. The commit story deepens it when history is first requested.
- **Parsing** uses tree-sitter for Python, JavaScript/JSX, TypeScript/TSX, Go, Rust, Java, Ruby, C, C++, C# and PHP. Markdown, RST, TOML, YAML, INI and plain text are chunked by line windows. A file that fails to parse falls back to whole-file chunks rather than failing the index run.
- **Embeddings** (MiniLM) and the **reranker** (FlashRank, a 22 MB ONNX cross-encoder) always run locally, whichever model provider you use.
- **Retrieval** fuses vector and BM25 candidates by reciprocal rank, caps chunks per file so one large file cannot fill the results, then blends the reranker score with the fused rank. If the reranker is not installed, retrieval runs as plain hybrid.
- **Caching**: summaries, maps, impact reports, stories, the BM25 index and similar-project results are written next to the Chroma data, so repeat views are instant.
- **Routes stay thin.** Each feature is one service in `backend/app/services/`. Every limit, URL and tunable value lives in `backend/app/core/config.py` (environment variables) or `extension/src/shared/config.js`. The rules are written down in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Requirements

- Python 3.10 or newer, and `git` on your `PATH`
- Chrome or Edge (Manifest V3)
- One model provider: a Gemini API key, or [Ollama](https://ollama.com) running locally
- A few hundred MB of disk for Python packages and local models, plus room for the repositories you index

## Quickstart

### 1. Get the code

```bash
git clone https://github.com/Alan12045/repoguide
cd repoguide
```

### 2. Run the setup wizard

```bash
python setup.py
```

The wizard asks one question, Gemini key or fully offline Ollama, then installs the backend packages, writes `backend/.env` and checks that your choice actually works before it finishes. It uses the standard library only, so it runs before anything is installed.

### 3. Start the backend

```bash
cd backend
uvicorn app.main:app --port 8000
```

The API listens on `http://127.0.0.1:8000` and serves interactive docs at `/docs`.

### 4. Load the extension

Open `chrome://extensions`, turn on **Developer mode**, choose **Load unpacked**, and select the `extension/` folder. The toolbar popup shows backend health and lets you change the backend URL.

### 5. Use it

Open any repository on github.com and click **RepoGuide** next to Star. The first question about a repository indexes it, which takes about a minute for a mid-sized project; later questions are fast.

### Manual setup

If you prefer to see every step, the wizard does this by hand:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then set the two model-provider lines
uvicorn app.main:app --port 8000
```

Every setting is a `REPOGUIDE_*` environment variable; `backend/.env.example` documents all of them with their defaults. [docs/API_SETUP.md](docs/API_SETUP.md) walks through getting a free Gemini key click by click.

## Configuration

Settings are read from the environment or `backend/.env`. The ones most people change:

| Variable | Default | What it does |
| --- | --- | --- |
| `REPOGUIDE_LLM_PROVIDER` | `none` | `gemini`, `ollama`, or `none`. With `none`, the AI endpoints answer `503` until a provider is configured. |
| `REPOGUIDE_GEMINI_API_KEY` | empty | Key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey). |
| `REPOGUIDE_GEMINI_MODEL` | `gemini-3.1-flash-lite` | Gemini model name. |
| `REPOGUIDE_OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Where the local Ollama server listens. |
| `REPOGUIDE_OLLAMA_MODEL` | `qwen2.5:7b` | Local model name (built-in fallback if unset: `llama3.1:8b`). |
| `REPOGUIDE_GITHUB_TOKEN` | empty | Optional. Raises the GitHub API limit used by similar-project search. |
| `REPOGUIDE_MAX_REPO_FILES` | `500` | Files indexed per repository. |
| `REPOGUIDE_STORY_FETCH_DEPTH` | `0` | Commit-story history depth; `0` means full history. |
| `REPOGUIDE_RATE_LIMIT_REQUESTS` | `30` | Mutating requests allowed per client per window (seconds set by `REPOGUIDE_RATE_LIMIT_WINDOW_S`). |
| `REPOGUIDE_RERANK_ENABLED` | `true` | Use the local cross-encoder reranker. |

Private repositories are handled from the extension: paste a GitHub personal access token in the popup and it travels with each request for that clone, without being stored server-side.

## Choosing a model

RepoGuide is bring-your-own-model. Nothing is bundled and there is no shared key.

| | Gemini | Ollama |
| --- | --- | --- |
| API key | Required (free tier is enough) | None |
| Works offline | No | Yes, after the first clone |
| Code excerpts go to | Google's Generative Language API | Nowhere |
| Answer quality | Higher | Lower, but usable on small models |
| Setup | `REPOGUIDE_LLM_PROVIDER=gemini` and a key | `ollama pull qwen2.5:7b`, then `REPOGUIDE_LLM_PROVIDER=ollama` |

To run fully offline with Ollama:

1. Install Ollama from [ollama.com](https://ollama.com) (on macOS, `brew install ollama`).
2. Start it with `ollama serve`, or let the desktop app start it for you.
3. Download the model once: `ollama pull qwen2.5:7b` (about 5 GB).
4. Set `REPOGUIDE_LLM_PROVIDER=ollama` and `REPOGUIDE_OLLAMA_MODEL=qwen2.5:7b` in `backend/.env`.
5. Restart the backend. Turn off Wi-Fi and ask a question about a repository you have already indexed: it still answers.

Two things still need a network connection by nature: cloning a repository the first time, and the Similar tab, which searches GitHub. If Ollama is unreachable the backend returns `503` with a plain message instead of failing halfway.

## Privacy and data flow

**Stays on your machine.** Cloned repositories, the Chroma vector index, the BM25 index, summaries, maps, impact reports, stories, similar-project results and the feedback log all live under `backend/data/`, which is gitignored.

**Local processing.** Embeddings (MiniLM) and reranking (FlashRank) run in the backend on your CPU, in both provider modes. Your code is never embedded by a third party.

**With Gemini configured**, the question and the retrieved code excerpts go to Google's Generative Language API: the file paths, the line ranges and the code text of the chunks used to answer, plus the prompt. Nothing else about the repository is sent. If you would rather send nothing, use Ollama.

**With Ollama configured**, nothing leaves the machine once a repository is cloned.

**The extension** reads repository metadata directly from `api.github.com` in your browser.

**Your GitHub token** is stored in `chrome.storage.local` only (never synced), is write-only in the popup, and is sent to the backend per request for clones and history fetches. It is never stored server-side, and it is stripped from logs and error text.

**Logs** record one line per request: method, path, status and duration. Bodies are never logged, so questions and code cannot leak into them.

## Using the panel

- **Header**: the repository summary from GitHub, with an AI summary you can generate on demand.
- **Ask**: questions with cited answers, the saved conversation, Markdown export and copy.
- **Map**: what each top-level folder is for, with in-depth explains on click.
- **Similar**: related projects with a reason for each.
- **Story**: the commit history as chapters and eras.
- **Explain buttons** on file and folder rows, and **What breaks if this changes?** under any explained file.
- **Footer**: the Plain language toggle.

## Project structure

```
extension/            Chrome extension (Manifest V3, no build step)
  manifest.json
  src/shared/         config, UI strings, HTTP, settings, backend and GitHub clients, markdown
  src/background/     service worker: health checks, GitHub calls, message routing
  src/content/        launcher, panel, summary, chat, explain, impact, map, similar, story
  src/popup/          toolbar popup: backend URL and GitHub token
backend/              FastAPI service
  app/core/config.py  every setting, environment-driven
  app/api/            router, thin routes, dependencies, rate limit, request logging
  app/schemas/        request and response models
  app/services/       cloning, parsing, indexing, retrieval, LLM, and one service per feature
  scripts/            setup wizard, retrieval evaluation
  tests/              99 tests, no network
setup.py              launcher for the first-run wizard
docs/                 architecture, feature tour, API key setup, demo video
```

## Testing

```bash
cd backend && pytest
```

99 tests cover the API surface, indexing, retrieval, rate limiting, caching, offline mode, the setup wizard and the contract the extension depends on. They run without a network: cloning is tested against local `file://` remotes, model calls are faked, and the Ollama path uses a stub.

Retrieval quality is measured rather than assumed:

```bash
cd backend && python -m scripts.eval_retrieval
```

On a fixed ten-question set against the Flask repository, hit@5 is 8/10 for vector-only search, 9/10 for hybrid, and 10/10 for hybrid plus reranking. That is a sanity check on one repository, not a benchmark, and it is re-run after every retrieval change.

## Limitations

- **Local and single-user by design.** The backend has no authentication and binds to `127.0.0.1`. CORS only accepts `github.com` and extension origins. Do not expose it to the internet as it stands.
- **Indexing is capped** at 500 files and 200 KB per file by default. Both are configurable, but very large monorepos will be partially indexed.
- **Language coverage** is the eleven languages listed above. Other source files are skipped; text files are searched by line windows rather than symbols.
- **Quality numbers come from one repository** with ten questions. They show the pipeline works; they do not predict accuracy on your code.
- **Small local models are noticeably weaker** than Gemini, especially on long explanations and the commit story.
- **The first commit-story request deepens the clone** to full history, which can take a while on repositories with large histories.
- **Similar-project search** uses the unauthenticated GitHub API by default, which allows 10 searches per minute. Set `REPOGUIDE_GITHUB_TOKEN` to raise it.
- **Chrome and Edge only.** Firefox needs a manifest port.
- **GitHub only.** There is no GitLab or Bitbucket support.
- **Not published yet.** The extension is loaded unpacked from this repository; there is no Chrome Web Store listing.

## Roadmap

The next step is a hosted, multi-user version: GitHub OAuth sign-in, a shared backend with per-user quotas, and a published extension, so RepoGuide works without a local Python install. The current design was built with that move in mind: secrets travel per request rather than being stored, state is namespaced per repository, and the rate limiter can key on a user instead of a client address.

## Contributing

Issues and pull requests are welcome.

- Run `cd backend && pytest` before opening a pull request.
- Keep limits, URLs, flags and UI text out of the logic: they belong in `backend/app/core/config.py`, `extension/src/shared/config.js` and `extension/src/shared/strings.js`.
- Routes stay thin; logic lives in `backend/app/services/`, one service per concern.
- Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the rules the codebase follows.

## License

MIT. See [LICENSE](LICENSE). Copyright (c) 2026 Alan B.
