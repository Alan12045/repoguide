// Every user-facing string. Keeping text out of the logic makes later translation or rewording trivial.
RepoGuide.strings = Object.freeze({
  appName: "RepoGuide",
  launcher: { label: "RepoGuide", title: "Open RepoGuide" },
  panel: {
    ariaLabel: "RepoGuide",
    close: "Close RepoGuide",
    repositoryLabel: "Repository",
    soonBadge: "soon",
    versionPrefix: "RepoGuide v",
  },
  tabs: { ask: "Ask", map: "Map", similar: "Similar" },
  empty: {
    title: "Ask this repository anything",
    body: "Soon you will get plain-language answers with the exact file and lines as proof. This is the project foundation: the extension and backend are wired together.",
  },
  status: {
    connecting: "Connecting",
    online: (ms) => `Backend online · ${ms} ms`,
    offline: "Backend offline",
    ready: "Ready for the next steps: indexing this repo and answering questions.",
    unreachable: (reason) => `Could not reach the RepoGuide backend (${reason}).`,
    startHint: "Start it from the backend folder (see the README), or fix the URL in the toolbar popup.",
    retry: "Try again",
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
