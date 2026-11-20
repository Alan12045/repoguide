// Minimal fetch wrapper with timeouts. The backend and GitHub clients both build on this,
// so timeout and error handling live in exactly one place.
RepoGuide.http = (() => {
  async function request(baseUrl, path, { timeoutMs = 5000, headers = {}, as = "json" } = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetch(`${baseUrl}${path}`, { cache: "no-store", headers, signal: controller.signal });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return as === "text" ? await res.text() : await res.json();
    } finally {
      clearTimeout(timer);
    }
  }

  return {
    json: (baseUrl, path, opts = {}) => request(baseUrl, path, { ...opts, as: "json" }),
    text: (baseUrl, path, opts = {}) => request(baseUrl, path, { ...opts, as: "text" }),
  };
})();
