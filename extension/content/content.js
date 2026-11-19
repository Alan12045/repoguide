// RepoGuide content script: adds a launcher to GitHub repo pages and a side panel shell.
(() => {
  if (window.__repoguideLoaded) return;
  window.__repoguideLoaded = true;

  const RESERVED = new Set(["settings", "marketplace", "explore", "notifications", "pulls", "issues", "codespaces",
    "sponsors", "orgs", "topics", "trending", "collections", "login", "signup", "new", "features", "pricing",
    "about", "search", "organizations", "users", "apps", "enterprise", "customer-stories", "readme", "events"]);

  const ICON_LOGO = `<svg class="rg-logo" viewBox="0 0 32 32" fill="none" aria-hidden="true">
    <rect width="32" height="32" rx="9" fill="var(--rg-accent)"/>
    <path d="M9.5 11.5 6.5 16l3 4.5M22.5 11.5l3 4.5-3 4.5" stroke="var(--rg-on-accent)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="16" cy="16" r="4.2" stroke="var(--rg-on-accent)" stroke-width="2"/><path d="m19.2 19.2 2.6 2.6" stroke="var(--rg-on-accent)" stroke-width="2.2" stroke-linecap="round"/>
  </svg>`;
  const ICON_SMALL = ICON_LOGO.replace('class="rg-logo"', "");
  const ICON_CLOSE = `<svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M3.72 3.72a.75.75 0 0 1 1.06 0L8 6.94l3.22-3.22a.749.749 0 0 1 1.06 1.06L9.06 8l3.22 3.22a.749.749 0 0 1-1.06 1.06L8 9.06l-3.22 3.22a.749.749 0 0 1-1.06-1.06L6.94 8 3.72 4.78a.75.75 0 0 1 0-1.06Z"/></svg>`;
  const ICON_CHAT = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z"/><path d="M9 11h6M9 14h3.5"/></svg>`;

  function currentRepo() {
    const parts = location.pathname.split("/").filter(Boolean);
    if (parts.length < 2) return null;
    const [owner, name] = parts;
    if (RESERVED.has(owner.toLowerCase())) return null;
    return { owner, name, full: `${owner}/${name}` };
  }

  function detectTheme() {
    const mode = document.documentElement.getAttribute("data-color-mode");
    const dark = document.documentElement.getAttribute("data-dark-theme");
    if (mode === "dark") return "dark";
    if (mode === "auto" && window.matchMedia("(prefers-color-scheme: dark)").matches) return "dark";
    return "light";
  }

  let host, root, panel, launcherHost, state = { open: false, repo: null };

  async function loadCss() {
    const res = await fetch(chrome.runtime.getURL("content/panel.css"));
    return res.text();
  }

  async function ensurePanel() {
    if (host) return;
    host = document.createElement("div");
    host.id = "repoguide-root";
    root = host.attachShadow({ mode: "open" });
    const css = await loadCss();
    root.innerHTML = `<style>${css}</style>
      <div class="rg" data-theme="${detectTheme()}">
        <div class="rg-overlay">
          <aside class="rg-panel" role="complementary" aria-label="RepoGuide" data-open="false">
            <header class="rg-head">
              ${ICON_LOGO}
              <div class="rg-head-text"><div class="rg-title">RepoGuide</div><div class="rg-sub" id="rg-sub"></div></div>
              <button class="rg-icon-btn" id="rg-close" aria-label="Close RepoGuide">${ICON_CLOSE}</button>
            </header>
            <nav class="rg-tabs" role="tablist">
              <button class="rg-tab" role="tab" aria-selected="true">Ask</button>
              <button class="rg-tab" role="tab" aria-selected="false" disabled>Map<span class="rg-soon">soon</span></button>
              <button class="rg-tab" role="tab" aria-selected="false" disabled>Similar<span class="rg-soon">soon</span></button>
            </nav>
            <div class="rg-body">
              <div class="rg-empty">
                <div class="rg-empty-art">${ICON_CHAT}</div>
                <h2>Ask this repository anything</h2>
                <p>Soon you will get plain-language answers with the exact file and lines as proof. This is the project foundation: the extension and backend are wired together.</p>
              </div>
              <section class="rg-card" aria-live="polite">
                <div class="rg-card-row"><span class="rg-card-label">Repository</span><span class="rg-chip" id="rg-status" data-state="loading">Connecting</span></div>
                <div class="rg-repo" id="rg-repo"></div>
                <div id="rg-detail"></div>
              </section>
            </div>
            <footer class="rg-foot"><span>RepoGuide v${chrome.runtime.getManifest().version}</span><span id="rg-backend"></span></footer>
          </aside>
        </div>
      </div>`;
    panel = root.querySelector(".rg-panel");
    root.getElementById("rg-close").addEventListener("click", () => setOpen(false));
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && state.open) setOpen(false); });
    document.documentElement.appendChild(host);
  }

  function setStatus(res) {
    const chip = root.getElementById("rg-status");
    const detail = root.getElementById("rg-detail");
    const backend = root.getElementById("rg-backend");
    backend.textContent = res.backendUrl ? res.backendUrl.replace(/^https?:\/\//, "") : "";
    if (res.ok) {
      chip.dataset.state = "ok";
      chip.textContent = `Backend online · ${res.ms} ms`;
      detail.innerHTML = `<div class="rg-note">Ready for the next steps: indexing this repo and answering questions.</div>`;
    } else {
      chip.dataset.state = "error";
      chip.textContent = "Backend offline";
      detail.innerHTML = `<div class="rg-error-box">Could not reach the RepoGuide backend (${res.error}).</div>
        <div class="rg-note">Start it with <code>uvicorn app.main:app</code> in the <code>backend</code> folder.</div>
        <button class="rg-btn" id="rg-retry">Try again</button>`;
      root.getElementById("rg-retry").addEventListener("click", refreshStatus);
    }
  }

  function refreshStatus() {
    const chip = root.getElementById("rg-status");
    chip.dataset.state = "loading";
    chip.textContent = "Connecting";
    root.getElementById("rg-detail").innerHTML = "";
    chrome.runtime.sendMessage({ type: "repoguide:health" }, (res) => {
      setStatus(res || { ok: false, error: chrome.runtime.lastError?.message || "no response" });
    });
  }

  async function setOpen(open) {
    await ensurePanel();
    state.open = open;
    const repo = currentRepo();
    state.repo = repo;
    root.getElementById("rg-sub").textContent = repo ? repo.full : "";
    root.getElementById("rg-repo").textContent = repo ? repo.full : "";
    root.querySelector(".rg").dataset.theme = detectTheme();
    // next frame so the slide-in transition runs
    requestAnimationFrame(() => { panel.dataset.open = String(open); });
    if (open) refreshStatus();
    const btn = launcherHost && launcherHost.shadowRoot.querySelector(".rg-launch");
    if (btn) btn.setAttribute("aria-expanded", String(open));
  }

  function buildLauncher() {
    // <li> cannot host a shadow root, so the li wraps a div that does.
    const li = document.createElement("li");
    li.id = "repoguide-launcher";
    li.style.cssText = "list-style:none;display:inline-flex;align-items:center;margin-left:8px;";
    launcherHost = document.createElement("div");
    li.appendChild(launcherHost);
    const sr = launcherHost.attachShadow({ mode: "open" });
    loadCss().then((css) => {
      sr.innerHTML = `<style>${css}</style><div class="rg" data-theme="${detectTheme()}">
        <button class="rg-launch" aria-haspopup="dialog" aria-expanded="false" title="Open RepoGuide">${ICON_SMALL}RepoGuide</button></div>`;
      sr.querySelector(".rg-launch").addEventListener("click", () => setOpen(!state.open));
    });
    return li;
  }

  function mountLauncher() {
    const repo = currentRepo();
    const existing = document.getElementById("repoguide-launcher");
    if (!repo) { existing && existing.remove(); if (state.open) setOpen(false); return; }
    if (existing) return;
    const actions = document.querySelector("ul.pagehead-actions, [data-testid='repository-actions'], #repository-details-container ul");
    const li = buildLauncher();
    if (actions) {
      actions.prepend(li);
    } else {
      // Fallback when GitHub's header markup changes: a floating launcher.
      li.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:2147482000;list-style:none;";
      document.body.appendChild(li);
    }
  }

  const obs = new MutationObserver(() => mountLauncher());
  obs.observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("turbo:render", mountLauncher);
  window.addEventListener("popstate", mountLauncher);
  mountLauncher();
})();
