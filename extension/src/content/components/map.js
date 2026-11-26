// The Map tab: one grounded purpose line per top-level folder. It only renders state it is
// given; fetching lives in main.js and the service worker. Clicking a folder explains it.
RepoGuide.PurposeMap = class PurposeMap {
  constructor({ onExplain }) {
    this.onExplain = onExplain;
    this.element = RepoGuide.dom.el("section", { className: "rg-map", attrs: { "aria-live": "polite", "data-state": "idle", hidden: "" } });
  }

  setChecking() {
    const { dom } = RepoGuide;
    this.element.dataset.state = "loading";
    this.element.replaceChildren(
      dom.el("div", { className: "rg-sk", attrs: { style: "width:70%" } }),
      dom.el("div", { className: "rg-sk", attrs: { style: "width:88%" } }),
      dom.el("div", { className: "rg-sk", attrs: { style: "width:55%" } })
    );
  }

  setGenerate(onGenerate) {
    const { strings, dom, icons } = RepoGuide;
    this.element.dataset.state = "empty";
    const btn = dom.el("button", { className: "rg-btn", text: strings.map.generate });
    btn.addEventListener("click", onGenerate);
    this.element.replaceChildren(
      dom.el("div", { className: "rg-map-empty", children: [
        dom.el("div", { className: "rg-empty-art", html: icons.chat }),
        dom.el("h2", { text: strings.map.emptyTitle }),
        dom.el("p", { text: strings.map.emptyBody }),
        btn,
      ] })
    );
  }

  setWorking(stage) {
    const { dom } = RepoGuide;
    this.element.dataset.state = "working";
    this.element.replaceChildren(
      dom.el("div", { className: "rg-map-working", children: [
        dom.el("span", { className: "rg-dots", html: "<i></i><i></i><i></i>" }),
        dom.el("span", { className: "rg-stage", text: stage }),
      ] })
    );
  }

  updateStage(stage) {
    const el = this.element.querySelector(".rg-stage");
    if (el) el.textContent = stage;
  }

  setData(data) {
    const { strings, dom, icons } = RepoGuide;
    this.element.dataset.state = "ok";
    this.element.replaceChildren(
      dom.el("div", { className: "rg-map-list", children: data.folders.map((f) => {
        const row = dom.el("button", { className: "rg-map-row", attrs: { type: "button", title: RepoGuide.strings.explain.buttonTitle(f.path) }, children: [
          dom.el("span", { className: "rg-map-folder", html: icons.folder, children: [
            dom.el("span", { className: "rg-map-path", text: `${f.path}/` }),
            dom.el("span", { className: "rg-map-count", text: strings.map.files(f.file_count) }),
          ] }),
          dom.el("span", { className: "rg-map-purpose", text: f.purpose || "—" }),
        ] });
        row.addEventListener("click", () => this.onExplain({ kind: "folder", path: f.path }));
        return row;
      }) })
    );
  }

  setError(reason, onRetry) {
    const { strings, dom } = RepoGuide;
    this.element.dataset.state = "error";
    const retry = dom.el("button", { className: "rg-btn", text: strings.map.retry });
    retry.addEventListener("click", onRetry);
    this.element.replaceChildren(
      dom.el("div", { className: "rg-error-box", text: `${strings.map.errorTitle}. ${reason}` }),
      retry
    );
  }
};
