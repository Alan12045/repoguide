// Service worker: relays backend calls for content scripts and seeds defaults on install.
importScripts("../shared/namespace.js", "../shared/config.js", "../shared/settings-service.js", "../shared/backend-client.js");

const { messages } = RepoGuide.config;

chrome.runtime.onInstalled.addListener(async () => {
  await RepoGuide.settings.setBackendUrl((await RepoGuide.settings.get()).backendUrl);
});

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type !== messages.health) return false;
  RepoGuide.settings
    .get()
    .then(({ backendUrl }) => RepoGuide.backendClient.health(backendUrl))
    .then(sendResponse);
  return true; // keep the channel open for the async reply
});
