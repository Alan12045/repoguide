// All tunable values live here. Nothing else in the extension hardcodes URLs, selectors,
// keys, timings or feature switches. User-editable values are overridden from chrome.storage.
RepoGuide.config = Object.freeze({
  backend: Object.freeze({
    url: "http://localhost:8000", // default, user-editable in the popup
    healthPath: "/health",
    timeoutMs: 5000,
    reposPath: "/repos",
    // Per-call timeouts: indexing a large repo is the long pole.
    cloneTimeoutMs: 180000,
    indexTimeoutMs: 600000,
    askTimeoutMs: 90000,
    explainTimeoutMs: 90000,
    mapTimeoutMs: 120000,
    similarTimeoutMs: 120000,
    impactTimeoutMs: 120000,
    storyTimeoutMs: 180000,
    summaryTimeoutMs: 120000,
  }),
  storageKeys: Object.freeze({
    backendUrl: "backendUrl",
    githubToken: "githubToken", // chrome.storage.local only: a PAT must not sync to a Google account
    beginnerMode: "beginnerMode", // plain-language answers; not sensitive, can sync
  }),
  messages: Object.freeze({
    health: "repoguide:health",
    repoSummary: "repoguide:repo-summary",
    ask: "repoguide:ask",
    feedback: "repoguide:feedback",
    explain: "repoguide:explain",
    mapGet: "repoguide:map-get",
    mapGenerate: "repoguide:map-generate",
    similarGet: "repoguide:similar-get",
    similarGenerate: "repoguide:similar-generate",
    summaryGet: "repoguide:summary-get",
    storyGet: "repoguide:story-get",
    storyGenerate: "repoguide:story-generate",
    impactGet: "repoguide:impact-get",
    impactGenerate: "repoguide:impact-generate",
    summaryGenerate: "repoguide:summary-generate",
    progress: "repoguide:progress",
  }),
  github: Object.freeze({
    webUrl: "https://github.com",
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
    // Read-only GitHub REST API access for repository metadata.
    api: Object.freeze({
      baseUrl: "https://api.github.com",
      repoPath: "/repos/{owner}/{name}",
      readmePath: "/repos/{owner}/{name}/readme",
      readmeAccept: "application/vnd.github.raw+json",
      timeoutMs: 8000,
      readmeMaxChars: 900,
      topicsMax: 6,
    }),
    // Dot colors for common languages; unlisted languages get the neutral fallback in CSS.
    languageColors: Object.freeze({
      Python: "#3572A5", JavaScript: "#f1e05a", TypeScript: "#3178c6", Go: "#00ADD8",
      Rust: "#dea584", Java: "#b07219", "C++": "#f34b7d", C: "#555555", Ruby: "#701516",
      PHP: "#4F5D95", "C#": "#178600", Swift: "#F05138", Kotlin: "#A97BFF", HTML: "#e34c26",
      CSS: "#563d7c", Shell: "#89e051", Dart: "#00B4AB", Scala: "#c22d40",
    }),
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
      "src/content/styles/summary.css",
      "src/content/styles/chat.css",
      "src/content/styles/map.css",
      "src/content/styles/similar.css",
      "src/content/styles/story.css",
    ]),
    // Page-level (injected into GitHub's DOM, not the panel shadow root).
    explainSheet: "src/content/styles/explain.css",
  }),
  chat: Object.freeze({
    maxLength: 500,
    historyLimit: 50, // messages kept per repo in chrome.storage.local
    suggestions: Object.freeze([
      "What does this project do?",
      "How do I install and run it?",
      "Where is the main entry point?",
    ]),
  }),
  explain: Object.freeze({
    // GitHub's file tree rows and the file/folder links inside them.
    rowSelector: "tr.react-directory-row",
    linkSelector: "a[href*='/blob/'], a[href*='/tree/']",
    // File (blob) and folder (tree) pages get a header action next to the path breadcrumb.
    headerMountSelectors: Object.freeze([
      ".react-blob-header",
      "[data-testid='blob-header']",
      ".react-tree-header",
    ]),
    headerButtonId: "repoguide-explain-header",
  }),
  features: Object.freeze({
    // Switches for features that arrive in later days. Off means the UI shows a "soon" tab.
    chat: true,
    purposeMap: true,
    similarRepos: true,
    commitStory: true,
    repoSummary: true,
  }),
});
