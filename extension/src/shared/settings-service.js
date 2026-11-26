// Reads and writes user settings. Defaults come from config, never from literals here.
// The GitHub token lives in chrome.storage.local: sync storage would upload it to the
// user's Google account, which a PAT must never do.
RepoGuide.settings = (() => {
  const { backend, storageKeys } = RepoGuide.config;

  async function get() {
    const synced = await chrome.storage.sync.get({
      [storageKeys.backendUrl]: backend.url,
      [storageKeys.beginnerMode]: false,
    });
    const local = await chrome.storage.local.get({ [storageKeys.githubToken]: "" });
    return {
      backendUrl: normalizeUrl(synced[storageKeys.backendUrl]),
      githubToken: local[storageKeys.githubToken] || "",
      beginnerMode: Boolean(synced[storageKeys.beginnerMode]),
    };
  }

  async function setBackendUrl(url) {
    const clean = normalizeUrl(url);
    new URL(clean); // throws on invalid input
    await chrome.storage.sync.set({ [storageKeys.backendUrl]: clean });
    return clean;
  }

  async function setGithubToken(token) {
    const clean = String(token || "").trim();
    if (clean) {
      await chrome.storage.local.set({ [storageKeys.githubToken]: clean });
    } else {
      await chrome.storage.local.remove(storageKeys.githubToken);
    }
    return clean;
  }

  function normalizeUrl(url) {
    return String(url || "").trim().replace(/\/+$/, "");
  }

  async function setBeginnerMode(on) {
    await chrome.storage.sync.set({ [storageKeys.beginnerMode]: Boolean(on) });
    return Boolean(on);
  }

  return { get, setBackendUrl, setGithubToken, setBeginnerMode, normalizeUrl };
})();
