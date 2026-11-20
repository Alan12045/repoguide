// The only place that talks HTTP to the RepoGuide backend. Later days add more calls here.
RepoGuide.backendClient = (() => {
  const { backend } = RepoGuide.config;

  async function health(baseUrl) {
    const started = Date.now();
    try {
      const data = await RepoGuide.http.json(baseUrl, backend.healthPath, { timeoutMs: backend.timeoutMs });
      return { ok: true, ms: Date.now() - started, version: data.version, backendUrl: baseUrl };
    } catch (err) {
      const reason = err.name === "AbortError" ? "timed out" : String(err.message || err);
      return { ok: false, error: reason, backendUrl: baseUrl };
    }
  }

  return { health };
})();
