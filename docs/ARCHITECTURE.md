# Architecture

```
extension/                 Chrome extension (Manifest V3, classic scripts, global `RepoGuide` namespace)
  manifest.json
  icons/
  src/
    shared/                config.js (all constants), strings.js (all UI text), http.js (fetch + timeouts),
                           settings-service.js, backend-client.js (clone/index/ask/summary),
                           github-client.js (repo metadata, token-aware), markdown.js (safe LLM output rendering),
                           repo-context.js
    background/            service-worker.js (health checks, GitHub API calls, message routing)
    content/               main.js (entry), components/ (launcher, panel, summary, chat with
                           answers, explains and impact cards, icons),
                           styles/ (tokens, launcher, panel, summary, chat)
    popup/                 toolbar popup
backend/                   FastAPI service
  app/core/config.py       env-driven Settings (REPOGUIDE_* variables, see .env.example)
  app/api/                 router, routes, dependencies
  app/schemas/             request/response models
  app/services/            business logic (health, repo store: shallow git clones + JSON registry,
                           parser: tree-sitter symbol chunks, index: Chroma embeddings + search,
                           llm: provider-agnostic Gemini/Ollama client, prompts,
                           answers: retrieved chunks -> cited answer + honesty gate,
                           explains: one file/folder -> cited walkthrough,
                           maps: top-level folders -> one purpose line each,
                           impact: repo import graph (Python modules, relative JS/TS,
                           hint lines for other compiled languages) -> one file's uses,
                           dependents and breadth-first blast radius, LLM-summarized,
                           story: deepened git history -> chapters split at silences
                           and releases, LLM-narrated per era,
                           similar: GitHub topic/language search -> projects
                           ranked by topic and project closeness, each with a
                           grounded reason,
                           reranker: local cross-encoder re-scores top candidates
                           summaries: README/layout -> LLM write-up,
                           keyword: BM25 ranking, fused with vectors via RRF)
  app/main.py              create_app() factory
  scripts/                 eval_retrieval.py (retrieval quality scores),
                           setup_wizard.py (first-run wizard behind root setup.py:
                           Gemini-or-Ollama choice, .env writer, live checks; stdlib only)
  tests/                   cloning is tested against local file:// remotes, never the network
setup.py                   repo-root launcher for the backend setup wizard
docs/
```

## Rules
- No hardcoded URLs, limits, ids, flags or UI text. They live in `shared/config.js`, `shared/strings.js`
  (extension) and `app/core/config.py` (backend).
- Components render state they are given. Fetching and wiring live in entry points.
- Network calls happen in the service worker (`github-client`, `backend-client` over `http.js`);
  content scripts ask for data over `chrome.runtime` messages.
- Routes stay thin. Logic lives in services.
- The service worker orchestrates clone -> index -> ask/summary and reports stages to the tab;
  content scripts never call the backend directly.
- The user's GitHub token lives in chrome.storage.local (never sync), is write-only in the popup,
  and travels to the backend as a per-request clone field - never stored server-side, scrubbed from errors.
- Clone failures map to HTTP by exception class (`CloneError.status_code`), not by string checks in routes.
- The optional GitHub token travels as a git extraheader and is stripped from error text; it never
  appears in URLs, the registry or logs.
- Embeddings run locally (Chroma default MiniLM); the embedding function is injectable so tests
  never download a model. Parsing failures degrade to whole-file chunks, never crash indexing.
- The LLM sits behind one interface (`generate(prompt)`) with Gemini and Ollama providers; tests
  inject a fake. LLM failures map to HTTP by exception class (502 upstream, 503 unconfigured).
  Failures marked transient (HTTP 5xx, 429, network errors) are retried with backoff
  (`llm_max_retries`, `llm_retry_backoff_s`); permanent failures surface immediately.
- Mutating requests pass through a sliding-window rate limit per client IP
  (`rate_limit_requests` per `rate_limit_window_s`; 0 disables). Reads, health and CORS
  preflight are never limited. Over-limit calls get 429, a Retry-After header and a
  plain-English detail that the extension shows with its Retry button.
- Index runs are guarded per repo: a second concurrent run for the same repo raises
  IndexBusyError -> 409 instead of corrupting the collection.
- Every request is logged as one line (method, path, status, ms) through the
  repoguide.requests logger; request bodies are never logged. Responses carry
  X-Content-Type-Options: nosniff and Referrer-Policy: no-referrer.
- {owner}/{name} path segments are validated against REPO_SEGMENT_PATTERN (GitHub
  characters with at least one non-dot), so "." and ".." can never reach the repo store.
- Chat history is client-side only: chat-history.js stores the per-repo thread in
  chrome.storage.local (capped by chat.historyLimit) and replays it on restore; nothing
  about past questions is kept server-side. Markdown export builds the file in the page
  from that same store - questions as headings, answers verbatim, sources as GitHub
  blob links - no backend call involved.
- Answer feedback (POST .../feedback) appends one JSON line per rating to a JSONL file
  under a lock; question and answer are truncated by config. The extension sends it
  fire-and-forget from thumbs up/down buttons under each chat answer.
- Answers ground on retrieved chunks and cite with [n] markers; summaries ground on README, manifest,
  top-level layout and sampled symbols, and are cached as JSON next to the Chroma data.
- The commit story deepens the shallow clone on first request (configurable depth, full by
  default) and reads git log, never the index; a per-request token authenticates the deepen
  for private repos and is never stored.
- Impact graphs read file text from the local clone, not from tree-sitter chunks: chunks hold
  symbol bodies only and drop module-level import lines. The indexed file set still decides
  which files count, so skip rules and binary exclusions apply. Docs and prose never count
  as dependencies.
- Retrieval is hybrid: vector candidates and BM25 keyword candidates fused by reciprocal rank,
  capped per file for diversity. Keyword tokenization splits snake_case and camelCase so
  identifier queries match natural language.
- The honesty gate refuses to answer when neither half clears its bar (`grounded: false`, no
  LLM call). The keyword bar scores content terms only (stopwords removed) so off-topic
  questions cannot pass on common words. Thresholds are config, calibrated by scripts/eval_retrieval.py.
- The purpose map (panel Map tab -> POST .../map) samples each top-level folder's chunks
  (definitions first) and asks the LLM for one JSON line per folder in a single call, with a
  tolerant line parser as fallback; results cache next to the summaries.
- The retrieval pipeline ends in a rerank: vector+BM25 reciprocal rank fusion gathers
  candidates, then a local FlashRank cross-encoder re-scores the top 20; the final order
  blends reranker score with the normalized fused rank (0.6/0.4), and a per-file
  diversity cap keeps one file from flooding the results. The reranker is optional -
  no package or no model means plain hybrid. scripts/eval_retrieval.py measures all
  three passes (vector / hybrid / hybrid+rerank).
- One shared lazy MiniLM embedding instance (app.state.embedding) serves the indexer and
  the similar-ranker; the similar flow's per-topic GitHub searches run concurrently.
- The similar-repos flow (panel Similar tab -> POST .../similar) fetches the repo's topics
  and language from the GitHub API, searches once per meaningful topic (skipping topics that
  name the repo, its owner or its language - those match tutorials ABOUT the repo, not
  projects LIKE it), ranks by topic and project closeness (a config-weighted blend of
  topic overlap and MiniLM project-purpose similarity, stars only as tiebreak), and asks
  the LLM for one grounded worth-a-look line per project; the repo's own description is
  the fallback reason. A bare language search only rescues a sparse topic search.
  Results cache on disk.
- A style parameter ("normal"/"beginner") on ask, explain, map and similar appends a
  plain-language instruction to the prompt; the extension's "Plain language" footer toggle
  drives it and syncs the choice via chrome.storage.sync.
- The explain flow (extension Explain buttons -> POST .../explain) reads the path's own chunks
  straight from the collection (exact path for files, prefix for folders), picks definitions
  first with a per-file cap, and uses the same [n] citation contract. A path with no indexed
  chunks returns a fixed decline (`grounded: false`) without calling the LLM.
- tree-sitter is pinned to 0.21.x because tree-sitter-languages 1.10 is incompatible with newer cores.
- Content scripts are classic scripts (MV3 content scripts cannot be ES modules), loaded in dependency order
  from the manifest.
