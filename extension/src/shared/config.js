// All tunable values live here. Nothing else in the extension hardcodes URLs, selectors,
// keys, timings or feature switches. User-editable values are overridden from chrome.storage.
RepoGuide.config = Object.freeze({
  backend: Object.freeze({
    url: "http://localhost:8000", // default, user-editable in the popup
    healthPath: "/health",
    timeoutMs: 5000,
  }),
  storageKeys: Object.freeze({
    backendUrl: "backendUrl",
  }),
  messages: Object.freeze({
    health: "repoguide:health",
  }),
  github: Object.freeze({
    // Paths whose first segment is a GitHub feature, not a repository owner.
    reservedOwners: Object.freeze([
      "settings", "marketplace", "explore", "notifications", "pulls", "issues", "codespaces", "sponsors",
      "orgs", "topics", "trending", "collections", "login", "signup", "new", "features", "pricing", "about",
      "search", "organizations", "users", "apps", "enterprise", "customer-stories", "readme", "events",
    ]),
    // Where the launcher is mounted, tried in order. The last resort is a floating button.
    launcherMounts: Object.freeze([
      "ul.pagehead-actions",
      "[data-testid='repository-actions']",
      "#repository-details-container ul",
    ]),
  }),
  ui: Object.freeze({
    hostId: "repoguide-root",
    launcherId: "repoguide-launcher",
    panelWidthPx: 400,
    closeKey: "Escape",
    styleSheets: Object.freeze([
      "src/content/styles/tokens.css",
      "src/content/styles/launcher.css",
      "src/content/styles/panel.css",
    ]),
  }),
  features: Object.freeze({
    // Switches for features that arrive in later days. Off means the UI shows a "soon" tab.
    chat: false,
    purposeMap: false,
    similarRepos: false,
    repoSummary: false,
  }),
});
