// The Explain affordance: a small spark button on every file and folder row in GitHub's
// file tree, plus a header action on file (blob) and folder (tree) pages. Clicking one
// asks the backend to explain that path and shows the answer in the panel chat.
// These elements live in GitHub's page DOM, not the panel's shadow root, so the component
// injects its own small stylesheet once.
RepoGuide.Explain = class Explain {
  constructor({ onExplain, getBranch }) {
    this.onExplain = onExplain;
    this.getBranch = getBranch;
    this.seen = new WeakSet();
    this.stylesInjected = false;
  }

  injectStyles() {
    if (this.stylesInjected) return;
    this.stylesInjected = true;
    fetch(chrome.runtime.getURL(RepoGuide.config.ui.explainSheet))
      .then((r) => r.text())
      .then((css) => document.head.appendChild(RepoGuide.dom.el("style", { text: css })))
      .catch(() => {}); // styles are progressive; the buttons still work unstyled
  }

  scan() {
    const repo = RepoGuide.repoContext.current();
    if (!repo) return;
    this.repo = repo;
    this.injectStyles();
    for (const row of document.querySelectorAll(RepoGuide.config.explain.rowSelector)) {
      this.decorateRow(row);
    }
    this.decoratePageHeader();
  }

  makeButton(target, header) {
    const { strings, icons, dom } = RepoGuide;
    const btn = dom.el("button", {
      className: header ? "rg-explain-btn rg-explain-header" : "rg-explain-btn",
      attrs: {
        type: "button",
        title: strings.explain.buttonTitle(target.path),
        "aria-label": strings.explain.buttonTitle(target.path),
      },
      html: header ? `${icons.explain}<span>${strings.explain.headerButton}</span>` : icons.explain,
    });
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      this.onExplain(target);
    });
    return btn;
  }

  decorateRow(row) {
    if (this.seen.has(row)) return;
    const link = row.querySelector(RepoGuide.config.explain.linkSelector);
    if (!link) return;
    const target = RepoGuide.repoContext.pathFromHref(link.href, this.repo, this.getBranch());
    if (!target) return;
    this.seen.add(row);
    row.appendChild(this.makeButton(target, false));
  }

  // File (blob) and folder (tree) pages: one header action explaining the open path.
  decoratePageHeader() {
    if (document.getElementById(RepoGuide.config.explain.headerButtonId)) return;
    const target = RepoGuide.repoContext.pathFromHref(globalThis.location.href, this.repo, this.getBranch());
    if (!target) return;
    for (const selector of RepoGuide.config.explain.headerMountSelectors) {
      const mount = document.querySelector(selector);
      if (mount) {
        const btn = this.makeButton(target, true);
        btn.id = RepoGuide.config.explain.headerButtonId;
        mount.appendChild(btn);
        return;
      }
    }
  }
};
