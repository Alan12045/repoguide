// The only place that talks HTTP to the RepoGuide backend. Every call returns a normalized
// { ok, data } or { ok, status, error } so callers never parse fetch exceptions.
RepoGuide.backendClient = (() => {
  const { backend } = RepoGuide.config;

  async function call(baseUrl, path, opts = {}) {
    try {
      const data = await RepoGuide.http.json(baseUrl, path, opts);
      return { ok: true, data };
    } catch (err) {
      const reason = err.name === "AbortError" ? "timed out" : String(err.message || err);
      return { ok: false, status: err.status, error: reason };
    }
  }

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

  const cloneRepo = (baseUrl, fullName, token) =>
    call(baseUrl, backend.reposPath, {
      method: "POST",
      body: token ? { repo: fullName, github_token: token } : { repo: fullName },
      timeoutMs: backend.cloneTimeoutMs,
    });

  const indexRepo = (baseUrl, fullName) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/index`, { method: "POST", timeoutMs: backend.indexTimeoutMs });

  const indexStatus = (baseUrl, fullName) => call(baseUrl, `${backend.reposPath}/${fullName}/index`);

  const ask = (baseUrl, fullName, question) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/ask`, {
      method: "POST",
      body: { question },
      timeoutMs: backend.askTimeoutMs,
    });

  const explain = (baseUrl, fullName, path, kind) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/explain`, {
      method: "POST",
      body: { path, kind },
      timeoutMs: backend.explainTimeoutMs,
    });

  const getSummary = (baseUrl, fullName) => call(baseUrl, `${backend.reposPath}/${fullName}/summary`);

  const createSummary = (baseUrl, fullName) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/summary`, { method: "POST", timeoutMs: backend.summaryTimeoutMs });

  return { health, cloneRepo, indexRepo, indexStatus, ask, explain, getSummary, createSummary };
})();
