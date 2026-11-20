// Service worker: relays backend and GitHub API calls for content scripts and seeds defaults on install.
importScripts(
  "../shared/namespace.js",
  "../shared/config.js",
  "../shared/http.js",
  "../shared/settings-service.js",
  "../shared/backend-client.js",
  "../shared/github-client.js"
);

const { messages } = RepoGuide.config;

chrome.runtime.onInstalled.addListener(async () => {
  await RepoGuide.settings.setBackendUrl((await RepoGuide.settings.get()).backendUrl);
});

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === messages.health) {
    RepoGuide.settings
      .get()
      .then(({ backendUrl }) => RepoGuide.backendClient.health(backendUrl))
      .then(sendResponse);
    return true; // keep the channel open for the async reply
  }
  if (msg?.type === messages.repoSummary) {
    RepoGuide.githubClient
      .summary(msg.repo)
      .then((data) => sendResponse({ ok: true, data }))
      .catch((err) => sendResponse({ ok: false, error: String(err.message || err) }));
    return true;
  }
  return false;
});
