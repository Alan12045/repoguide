// The side panel. It only renders state it is given; fetching and wiring live in main.js.
RepoGuide.Panel = class Panel {
  constructor({ onClose, onRetry }) {
    const { config, strings, icons, dom } = RepoGuide;
    const soon = (label, enabled) =>
      `<button class="rg-tab" role="tab" aria-selected="false" ${enabled ? "" : "disabled"}>${label}${
        enabled ? "" : `<span class="rg-soon">${strings.panel.soonBadge}</span>`
      }</button>`;

    this.onRetry = onRetry;
    this.host = dom.el("div", { attrs: { id: config.ui.hostId } });
    this.shadow = this.host.attachShadow({ mode: "open" });
    this.shadow.innerHTML = `
      <div class="rg" data-theme="${dom.detectTheme()}"><div class="rg-overlay">
        <aside class="rg-panel" role="complementary" aria-label="${strings.panel.ariaLabel}" data-open="false">
          <header class="rg-head">
            ${icons.logo()}
            <div class="rg-head-text"><div class="rg-title">${strings.appName}</div><div class="rg-sub" data-ref="sub"></div></div>
            <button class="rg-icon-btn" data-ref="close" aria-label="${strings.panel.close}">${icons.close}</button>
          </header>
          <nav class="rg-tabs" role="tablist">
            <button class="rg-tab" role="tab" aria-selected="true">${strings.tabs.ask}</button>
            ${soon(strings.tabs.map, config.features.purposeMap)}${soon(strings.tabs.similar, config.features.similarRepos)}
          </nav>
          <div class="rg-body">
            <div class="rg-empty">
              <div class="rg-empty-art">${icons.chat}</div>
              <h2>${strings.empty.title}</h2><p>${strings.empty.body}</p>
            </div>
            <section class="rg-card" aria-live="polite">
              <div class="rg-card-row"><span class="rg-card-label">${strings.panel.repositoryLabel}</span>
                <span class="rg-chip" data-ref="chip" data-state="loading">${strings.status.connecting}</span></div>
              <div class="rg-repo" data-ref="repo"></div>
              <div data-ref="detail"></div>
            </section>
          </div>
          <footer class="rg-foot"><span>${strings.panel.versionPrefix}${chrome.runtime.getManifest().version}</span><span data-ref="backend"></span></footer>
        </aside>
      </div></div>`;
    RepoGuide.styles.applyTo(this.shadow);
    this.refs = Object.fromEntries([...this.shadow.querySelectorAll("[data-ref]")].map((n) => [n.dataset.ref, n]));
    this.panel = this.shadow.querySelector(".rg-panel");
    this.refs.close.addEventListener("click", onClose);
  }

  mount() {
    document.documentElement.appendChild(this.host);
  }

  setRepo(repo) {
    this.refs.sub.textContent = repo ? repo.full : "";
    this.refs.repo.textContent = repo ? repo.full : "";
  }

  setOpen(open) {
    this.shadow.querySelector(".rg").dataset.theme = RepoGuide.dom.detectTheme();
    requestAnimationFrame(() => (this.panel.dataset.open = String(open)));
  }

  setConnecting() {
    this.refs.chip.dataset.state = "loading";
    this.refs.chip.textContent = RepoGuide.strings.status.connecting;
    this.refs.detail.innerHTML = "";
  }

  setStatus(res) {
    const { status } = RepoGuide.strings;
    this.refs.backend.textContent = (res.backendUrl || "").replace(/^https?:\/\//, "");
    if (res.ok) {
      this.refs.chip.dataset.state = "ok";
      this.refs.chip.textContent = status.online(res.ms);
      this.refs.detail.replaceChildren(RepoGuide.dom.el("div", { className: "rg-note", text: status.ready }));
      return;
    }
    this.refs.chip.dataset.state = "error";
    this.refs.chip.textContent = status.offline;
    const retry = RepoGuide.dom.el("button", { className: "rg-btn", text: status.retry });
    retry.addEventListener("click", this.onRetry);
    this.refs.detail.replaceChildren(
      RepoGuide.dom.el("div", { className: "rg-error-box", text: status.unreachable(res.error) }),
      RepoGuide.dom.el("div", { className: "rg-note", text: status.startHint }),
      retry
    );
  }
};
