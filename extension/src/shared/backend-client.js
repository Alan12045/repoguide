// The only place that talks HTTP to the RepoGuide backend. Later days add more calls here.
RepoGuide.backendClient = (() => {
  const { backend } = RepoGuide.config;

  async function request(baseUrl, path, { timeoutMs = backend.timeoutMs, ...init } = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetch(`${baseUrl}${path}`, { cache: "no-store", ...init, signal: controller.signal });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return await res.json();
    } finally {
      clearTimeout(timer);
    }
  }

  async function health(baseUrl) {
    const started = Date.now();
    try {
      const data = await request(baseUrl, backend.healthPath);
      return { ok: true, ms: Date.now() - started, version: data.version, backendUrl: baseUrl };
    } catch (err) {
      const reason = err.name === "AbortError" ? "timed out" : String(err.message || err);
      return { ok: false, error: reason, backendUrl: baseUrl };
    }
  }

  return { request, health };
})();
