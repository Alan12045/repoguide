// Minimal fetch wrapper with timeouts and methods. The backend and GitHub clients both build
// on this, so timeout, body and error handling live in exactly one place.
RepoGuide.http = (() => {
  async function request(baseUrl, path, { method = "GET", body, timeoutMs = 5000, headers = {}, as = "json" } = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetch(`${baseUrl}${path}`, {
        method,
        cache: "no-store",
        headers: body === undefined ? headers : { "Content-Type": "application/json", ...headers },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: controller.signal,
      });
      if (!res.ok) {
        // FastAPI errors carry {detail}; surface it and keep the status for flow control.
        let detail = "";
        try {
          detail = (await res.json()).detail || "";
        } catch {
          /* non-JSON error body */
        }
        const err = new Error(detail || `HTTP ${res.status}`);
        err.status = res.status;
        throw err;
      }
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
