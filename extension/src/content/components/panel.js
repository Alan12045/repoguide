// The side panel: header, tabs, the summary card and the Ask chat.
// It only renders state it is given; fetching and wiring live in main.js.
RepoGuide.Panel = class Panel {
  constructor({ onClose, onAsk, onExplain, onTab, onBeginner }) {
    const { config, strings, icons, dom } = RepoGuide;
    const tab = (name, label, enabled) =>
      `<button class="rg-tab" role="tab" data-tab="${name}" aria-selected="${name === "ask"}" ${enabled ? "" : "disabled"}>${label}${
        enabled ? "" : `<span class="rg-soon">${strings.panel.soonBadge}</span>`
      }</button>`;

    this.summary = new RepoGuide.Summary();
    this.chat = new RepoGuide.Chat({ onSend: onAsk });
    this.map = new RepoGuide.PurposeMap({ onExplain });
    this.similar = new RepoGuide.SimilarRepos();
    this.story = new RepoGuide.CommitStory();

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
            ${tab("ask", strings.tabs.ask, true)}${tab("map", strings.tabs.map, config.features.purposeMap)}${tab("similar", strings.tabs.similar, config.features.similarRepos)}${tab("story", strings.tabs.story, config.features.commitStory)}
          </nav>
          <div class="rg-body" data-ref="body"></div>
          <footer class="rg-foot"><button class="rg-beginner" data-ref="beginner" data-on="false" title="${strings.beginner.title}">${strings.beginner.label}</button><span class="rg-ver">${strings.panel.versionPrefix}${chrome.runtime.getManifest().version}</span><span class="rg-be" data-ref="backend" data-state="loading">${strings.status.connecting}</span></footer>
        </aside>
      </div></div>`;
    RepoGuide.styles.applyTo(this.shadow);
    this.refs = Object.fromEntries([...this.shadow.querySelectorAll("[data-ref]")].map((n) => [n.dataset.ref, n]));
    this.refs.body.append(this.summary.element, this.chat.element, this.map.element, this.similar.element, this.story.element);
    this.panel = this.shadow.querySelector(".rg-panel");
    this.refs.close.addEventListener("click", onClose);
    // GitHub binds hotkeys (s = search, t = file finder, ...) on the document.
    // Key events are composed, so they bubble out of this shadow root, and
    // retargeting hides the textarea from GitHub - so typing in the chat used
    // to fire GitHub's hotkeys. Keep keys born in editable elements inside.
    for (const type of ["keydown", "keypress", "keyup"]) {
      this.shadow.addEventListener(type, (e) => {
        const target = e.target;
        if (target && (target.tagName === "TEXTAREA" || target.tagName === "INPUT" || target.isContentEditable)) {
          e.stopPropagation();
        }
      });
    }
    this.activeTab = "ask";
    for (const btn of this.shadow.querySelectorAll(".rg-tab[data-tab]")) {
      btn.addEventListener("click", () => !btn.disabled && onTab(btn.dataset.tab));
    }
    this.refs.beginner.addEventListener("click", () => onBeginner(this.refs.beginner.dataset.on !== "true"));
  }

  showTab(name) {
    this.activeTab = name;
    for (const btn of this.shadow.querySelectorAll(".rg-tab[data-tab]")) {
      btn.setAttribute("aria-selected", String(btn.dataset.tab === name));
    }
    this.summary.element.toggleAttribute("hidden", name !== "ask");
    this.chat.element.toggleAttribute("hidden", name !== "ask");
    this.map.element.toggleAttribute("hidden", name !== "map");
    this.similar.element.toggleAttribute("hidden", name !== "similar");
    this.story.element.toggleAttribute("hidden", name !== "story");
  }

  setBeginner(on) {
    this.refs.beginner.dataset.on = String(on);
    this.chat.setBeginner(on);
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
