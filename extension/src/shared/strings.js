// Every user-facing string. Keeping text out of the logic makes later translation or rewording trivial.
RepoGuide.strings = Object.freeze({
  appName: "RepoGuide",
  launcher: { label: "RepoGuide", title: "Open RepoGuide" },
  panel: {
    ariaLabel: "RepoGuide",
    close: "Close RepoGuide",
    soonBadge: "soon",
    versionPrefix: "RepoGuide v",
  },
  tabs: { ask: "Ask", map: "Map", similar: "Similar" },
  summary: {
    label: "Repository summary",
    loading: "Reading repository details…",
    errorTitle: "Could not load repository details",
    errorBody: (reason) => `GitHub returned: ${reason}.`,
    retry: "Retry",
    readmeLabel: "From the README",
    noDescription: "No description provided.",
    updated: (when) => `Updated ${when}`,
    issues: (n) => `${n} open issues`,
  },
  chat: {
    emptyTitle: "Ask this repository anything",
    emptyBody: "Answers with the exact file and lines as proof switch on once the backend indexes this repo over the next few days. Try a question below.",
    inputPlaceholder: "Ask about this repository…",
    send: "Send question",
    pendingReply:
      "This is where the answer with file-and-line citations will appear. The answer engine is wired up over the next few days; the chat itself is live now.",
  },
  status: {
    connecting: "Connecting",
    backendOnline: (ms) => `backend · online ${ms} ms`,
    backendOffline: "backend · offline",
  },
  popup: {
    tagline: "Understand any GitHub repo",
    backendLabel: "Backend",
    urlLabel: "Backend URL",
    save: "Save",
    saved: "Saved",
    invalidUrl: "Enter a valid URL",
    checking: "Checking",
    online: (ms) => `Online · ${ms} ms`,
    offline: "Offline",
    hint: "Open any repository on github.com and click RepoGuide next to Star.",
  },
});
