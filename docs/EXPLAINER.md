# RepoGuide, explained

Everything about the project in one place: what it is, how to run it, how each feature
works, how it is built, and where it is going. If you have a question about RepoGuide,
the answer should be here.

## What it is

RepoGuide is a browser extension that makes any GitHub repository explain itself. Open a
repo on github.com, click the RepoGuide button, and a side panel answers your questions
about the code with citations to the exact files and lines, explains any file or folder,
maps what every top-level folder is for, traces what breaks if a file changes, finds
similar projects, and tells the repo's whole history as a readable story.

It has two parts:

- **The extension** (Chrome/Edge, Manifest V3) lives inside GitHub pages. All UI text,
  limits and URLs are config, and your GitHub token stays in local browser storage.
- **The backend** (Python, FastAPI) runs on your machine. It clones repos, indexes the
  code into a local vector database, and answers through a configurable AI provider.

## Quickstart

```bash
git clone https://github.com/Alan12045/repoguide
cd repoguide/backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add your Gemini key, or switch to Ollama (see below)
# never done this before? docs/API_SETUP.md walks through it click by click
uvicorn app.main:create_app --factory --reload
```

Then in Chrome: `chrome://extensions` -> Developer mode -> Load unpacked -> pick the
`extension/` folder. Open any GitHub repo and click the RepoGuide button.

## The features, one by one

**Ask.** Ask anything about the repo. The backend retrieves the most relevant code
chunks (hybrid search: vectors + BM25 keywords, fused and re-ranked by a local
cross-encoder), checks the evidence clears an honesty gate, and only then asks the AI.
Every answer carries [n] citations that link to the exact lines on GitHub. When the
evidence is weak, RepoGuide says so instead of guessing. A "Plain language" toggle
rewrites everything for beginners.

**Explain anywhere.** Every file and folder row on GitHub gets an Explain button on
hover. File explains walk through the important classes, functions and constants;
folder explains cover why the folder matters, what each important file does, and how
the rest of the codebase uses it.

**Impact view.** After explaining a file, "What breaks if this changes?" traces the
file's blast radius: what it uses, what uses it, and how far a change ripples, with a
Technical / Plain English toggle.

**Map.** One grounded line per top-level folder - what it is for in the project.

**Similar.** Finds similar repos by topic and project closeness (not just stars), each
with a grounded reason.

**Story.** The repo's whole git history as a timeline of eras: chapters split at long
silences and releases, named and narrated from their own commit subjects.

**Chat memory and export.** Conversations are saved per repo on your machine and
restored across reloads. One click exports the thread as a Markdown file with sources
linked to GitHub; a copy button grabs any answer.

**Feedback.** Thumbs up/down under every answer, appended to a feedback log for quality
review.

## Choosing your AI: online or fully offline

| | Gemini (default) | Ollama (offline) |
| --- | --- | --- |
| Needs an API key | Yes (free tier works) | No |
| Works offline | No | Yes - nothing leaves your machine |
| Setup | `REPOGUIDE_LLM_PROVIDER=gemini` + `REPOGUIDE_GEMINI_API_KEY` | Install Ollama, `ollama pull qwen2.5:7b`, set `REPOGUIDE_LLM_PROVIDER=ollama` |

Embeddings and the re-ranker always run locally (MiniLM + FlashRank ONNX) regardless of
provider, so even in Gemini mode your code is never embedded by a third party. With
Ollama, the entire pipeline - indexing, retrieval, answers - runs with zero network
calls to AI services.

## How it works under the hood

```
GitHub page -> extension panel -> service worker -> backend (FastAPI)
                                                   |- clone (shallow; deepened for story)
                                                   |- parse (tree-sitter chunks per symbol)
                                                   |- index (Chroma vectors + BM25, local)
                                                   |- ask: hybrid retrieve -> rerank ->
                                                     honesty gate -> LLM -> cited answer
```

- One service per concern (`app/services/`), thin routes, config-only tuning.
- Caches: summaries, maps, impacts, stories and the BM25 index all cache next to the
  Chroma data; chat history lives in the browser, never on the backend.
- Full architecture rules: [ARCHITECTURE.md](ARCHITECTURE.md).

## Security and privacy

- Your GitHub token travels per-request for private repos and is never stored or logged.
- Request logs record method, path, status and speed - never bodies, so questions and
  code cannot leak into logs.
- Mutating calls are rate-limited per client (429 + Retry-After); reads are unlimited.
- Owner/name URL segments are strictly validated; a crafted path can never escape the
  repo store. CORS is locked to GitHub and the extension origin.
- Concurrent index runs for the same repo are refused (409) instead of corrupting data.
- Transient AI failures (5xx/429/network) get one backoff retry before surfacing.

## Quality

- 92 automated tests run offline (local `file://` git remotes, injected fakes, an
  Ollama stub); no test ever touches the network.
- A retrieval eval harness (`scripts/eval_retrieval.py`) scores search quality on a
  fixed question set: vector 8/10, hybrid 9/10, hybrid + rerank 10/10. It re-runs after
  every retrieval-affecting change.

## FAQ

**Does my code leave my machine?** Only the retrieved chunks go to the configured AI
provider at answer time. Use Ollama and nothing leaves at all.

**Private repos?** Yes - add a GitHub token in the extension popup (stored locally,
never synced). It is sent per request for clones and never stored server-side.

**What does it cost?** The extension and backend are free. Gemini's free tier covers
normal use; Ollama is free forever.

**Which browsers?** Chrome and Edge (Manifest V3). Firefox needs a small manifest port.

**Can two people share one backend?** It is designed one-backend-per-user today. A
hosted multi-user mode (GitHub OAuth login, per-user quotas) is the planned public
launch - see below.

**The backend says "not indexed yet"?** Ask a question; the first one indexes the repo
(about a minute), later questions are fast.

## Where it is going

The roadmap after the build sprint: a public launch where every GitHub user can use
RepoGuide on their public and private repos - GitHub OAuth sign-in, a hosted backend
with per-user quotas, and a published extension. The current architecture was built
with this in mind: secrets already travel per-request, state is namespaced per repo,
and the rate limiter can key on a user instead of an IP with a one-file change.
