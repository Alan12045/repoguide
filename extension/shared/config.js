// Shared settings. The backend URL is stored in chrome.storage so it can be
// changed without rebuilding (day 15 deployment just points it at the live URL).
const REPOGUIDE_DEFAULTS = { backendUrl: "http://localhost:8000" };

async function getSettings() {
  const stored = await chrome.storage.sync.get(REPOGUIDE_DEFAULTS);
  return { ...REPOGUIDE_DEFAULTS, ...stored };
}

async function checkBackend(baseUrl) {
  const started = performance.now();
  try {
    const res = await fetch(`${baseUrl.replace(/\/$/, "")}/health`, { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    return { ok: true, ms: Math.round(performance.now() - started), version: data.version };
  } catch (err) {
    return { ok: false, error: String(err.message || err) };
  }
}
