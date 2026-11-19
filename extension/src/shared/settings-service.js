// Reads and writes user settings. Defaults come from config, never from literals here.
RepoGuide.settings = (() => {
  const { backend, storageKeys } = RepoGuide.config;

  async function get() {
    const stored = await chrome.storage.sync.get({ [storageKeys.backendUrl]: backend.url });
    return { backendUrl: normalizeUrl(stored[storageKeys.backendUrl]) };
  }

  async function setBackendUrl(url) {
    const clean = normalizeUrl(url);
    new URL(clean); // throws on invalid input
    await chrome.storage.sync.set({ [storageKeys.backendUrl]: clean });
    return clean;
  }

  function normalizeUrl(url) {
    return String(url || "").trim().replace(/\/+$/, "");
  }

  return { get, setBackendUrl, normalizeUrl };
})();
