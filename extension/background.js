// RepoGuide service worker. Day 1: keeps defaults in place on install.
chrome.runtime.onInstalled.addListener(async () => {
  const { backendUrl } = await chrome.storage.sync.get("backendUrl");
  if (!backendUrl) await chrome.storage.sync.set({ backendUrl: "http://localhost:8000" });
});

// Content scripts can't always reach localhost directly, so they ask us.
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg && msg.type === "repoguide:health") {
    (async () => {
      const { backendUrl } = await chrome.storage.sync.get({ backendUrl: "http://localhost:8000" });
      const started = Date.now();
      try {
        const res = await fetch(`${backendUrl.replace(/\/$/, "")}/health`, { cache: "no-store" });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        sendResponse({ ok: true, ms: Date.now() - started, version: data.version, backendUrl });
      } catch (err) {
        sendResponse({ ok: false, error: String(err.message || err), backendUrl });
      }
    })();
    return true; // async response
  }
});
