# Architecture

```
extension/                 Chrome extension (Manifest V3, classic scripts, global `RepoGuide` namespace)
  manifest.json
  icons/
  src/
    shared/                config.js (all constants), strings.js (all UI text), http.js (fetch + timeouts),
                           settings-service.js, backend-client.js, github-client.js (repo metadata),
                           repo-context.js
    background/            service-worker.js (health checks, GitHub API calls, message routing)
    content/               main.js (entry), components/ (launcher, panel, summary, chat, icons),
                           styles/ (tokens, launcher, panel, summary, chat)
    popup/                 toolbar popup
backend/                   FastAPI service
  app/core/config.py       env-driven Settings (REPOGUIDE_* variables, see .env.example)
  app/api/                 router, routes, dependencies
  app/schemas/             request/response models
  app/services/            business logic (health, repo store: shallow git clones + JSON registry,
                           parser: tree-sitter symbol chunks, index: Chroma embeddings + search)
  app/main.py              create_app() factory
  tests/                   cloning is tested against local file:// remotes, never the network
docs/
```

## Rules
- No hardcoded URLs, limits, ids, flags or UI text. They live in `shared/config.js`, `shared/strings.js`
  (extension) and `app/core/config.py` (backend).
- Components render state they are given. Fetching and wiring live in entry points.
- Network calls happen in the service worker (`github-client`, `backend-client` over `http.js`);
  content scripts ask for data over `chrome.runtime` messages.
- Routes stay thin. Logic lives in services.
- Clone failures map to HTTP by exception class (`CloneError.status_code`), not by string checks in routes.
- The optional GitHub token travels as a git extraheader and is stripped from error text; it never
  appears in URLs, the registry or logs.
- Embeddings run locally (Chroma default MiniLM); the embedding function is injectable so tests
  never download a model. Parsing failures degrade to whole-file chunks, never crash indexing.
- tree-sitter is pinned to 0.21.x because tree-sitter-languages 1.10 is incompatible with newer cores.
- Content scripts are classic scripts (MV3 content scripts cannot be ES modules), loaded in dependency order
  from the manifest.
