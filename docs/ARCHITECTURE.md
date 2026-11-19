# Architecture

```
extension/                 Chrome extension (Manifest V3, classic scripts, global `RepoGuide` namespace)
  manifest.json
  icons/
  src/
    shared/                config.js (all constants), strings.js (all UI text), settings-service.js,
                           backend-client.js, repo-context.js
    background/            service-worker.js (health checks, message routing)
    content/               main.js (entry), components/ (launcher, panel, icons), styles/ (tokens, launcher, panel)
    popup/                 toolbar popup
backend/                   FastAPI service
  app/core/config.py       env-driven Settings (REPOGUIDE_* variables, see .env.example)
  app/api/                 router, routes, dependencies
  app/schemas/             response models
  app/services/            business logic
  app/main.py              create_app() factory
  tests/
docs/
```

## Rules
- No hardcoded URLs, limits, ids, flags or UI text. They live in `shared/config.js`, `shared/strings.js`
  (extension) and `app/core/config.py` (backend).
- Components render state they are given. Fetching and wiring live in entry points.
- Routes stay thin. Logic lives in services.
- Content scripts are classic scripts (MV3 content scripts cannot be ES modules), loaded in dependency order
  from the manifest.
