// The side panel: header, tabs, the summary card and the Ask chat.
// It only renders state it is given; fetching and wiring live in main.js.
RepoGuide.Panel = class Panel {
  constructor({ onClose, onAsk }) {
    const { config, strings, icons, dom } = RepoGuide;
    const soon = (label, enabled) =>
      `<button class="rg-tab" role="tab" aria-selected="false" ${enabled ? "" : "disabled"}>${label}${
        enabled ? "" : `<span class="rg-soon">${strings.panel.soonBadge}</span>`
      }</button>`;

    this.summary = new RepoGuide.Summary();
    this.chat = new RepoGuide.Chat({ onSend: onAsk });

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
          <div class="rg-body" data-ref="body"></div>
          <footer class="rg-foot"><span>${strings.panel.versionPrefix}${chrome.runtime.getManifest().version}</span><span class="rg-be" data-ref="backend" data-state="loading">${strings.status.connecting}</span></footer>
        </aside>
      </div></div>`;
    RepoGuide.styles.applyTo(this.shadow);
    this.refs = Object.fromEntries([...this.shadow.querySelectorAll("[data-ref]")].map((n) => [n.dataset.ref, n]));
    this.refs.body.append(this.summary.element, this.chat.element);
    this.panel = this.shadow.querySelector(".rg-panel");
    this.refs.close.addEventListener("click", onClose);
  }

  mount() {
    document.documentElement.appendChild(this.host);
  }

  setRepo(repo) {
    this.refs.sub.textContent = repo ? repo.full : "";
  }

  setOpen(open) {
    this.shadow.querySelector(".rg").dataset.theme = RepoGuide.dom.detectTheme();
    requestAnimationFrame(() => (this.panel.dataset.open = String(open)));
  }

  setBackendStatus(res) {
    const { status } = RepoGuide.strings;
    const el = this.refs.backend;
    if (res.ok) {
      el.dataset.state = "ok";
      el.textContent = status.backendOnline(res.ms);
    } else {
      el.dataset.state = "error";
      el.textContent = status.backendOffline;
    }
  }
};
