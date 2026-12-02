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

  const feedback = (baseUrl, fullName, payload) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/feedback`, {
      method: "POST",
      body: payload,
    });

  const ask = (baseUrl, fullName, question, style) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/ask`, {
      method: "POST",
      body: style && style !== "normal" ? { question, style } : { question },
      timeoutMs: backend.askTimeoutMs,
    });

  const explain = (baseUrl, fullName, path, kind, style) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/explain`, {
      method: "POST",
      body: style && style !== "normal" ? { path, kind, style } : { path, kind },
      timeoutMs: backend.explainTimeoutMs,
    });

  const getMap = (baseUrl, fullName) => call(baseUrl, `${backend.reposPath}/${fullName}/map`);

  const createMap = (baseUrl, fullName, style) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/map`, {
      method: "POST",
      body: style && style !== "normal" ? { style } : {},
      timeoutMs: backend.mapTimeoutMs,
    });

  const getSimilar = (baseUrl, fullName) => call(baseUrl, `${backend.reposPath}/${fullName}/similar`);

  const createSimilar = (baseUrl, fullName, style) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/similar`, {
      method: "POST",
      body: style && style !== "normal" ? { style } : {},
      timeoutMs: backend.similarTimeoutMs,
    });

  const getImpact = (baseUrl, fullName, path, style) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/impact?path=${encodeURIComponent(path)}&style=${encodeURIComponent(style || "normal")}`);

  const createImpact = (baseUrl, fullName, path, style) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/impact`, {
      method: "POST",
      body: style && style !== "normal" ? { path, style } : { path },
      timeoutMs: backend.impactTimeoutMs,
    });

  const getRepo = (baseUrl, fullName) => call(baseUrl, `${backend.reposPath}/${fullName}`);

  const getStory = (baseUrl, fullName, style) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/story?style=${encodeURIComponent(style || "normal")}`);

  const createStory = (baseUrl, fullName, style, token) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/story`, {
      method: "POST",
      body: { ...(style && style !== "normal" ? { style } : {}), ...(token ? { github_token: token } : {}) },
      timeoutMs: backend.storyTimeoutMs,
    });

  const getSummary = (baseUrl, fullName) => call(baseUrl, `${backend.reposPath}/${fullName}/summary`);

  const createSummary = (baseUrl, fullName) =>
    call(baseUrl, `${backend.reposPath}/${fullName}/summary`, { method: "POST", timeoutMs: backend.summaryTimeoutMs });

  return { health, cloneRepo, indexRepo, indexStatus, feedback, ask, explain, getMap, createMap, getSimilar, createSimilar, getImpact, createImpact, getRepo, getStory, createStory, getSummary, createSummary };
})();
