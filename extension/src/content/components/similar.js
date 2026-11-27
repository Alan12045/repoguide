// The Similar tab: repos related to the one being viewed, each with a grounded
// one-line reason it is worth a look. It only renders state it is given; fetching
// lives in main.js and the service worker. Clicking a repo opens it on GitHub.
RepoGuide.SimilarRepos = class SimilarRepos {
  constructor() {
    this.element = RepoGuide.dom.el("section", { className: "rg-similar", attrs: { "aria-live": "polite", "data-state": "idle", hidden: "" } });
  }

  setChecking() {
    const { dom } = RepoGuide;
    this.element.dataset.state = "loading";
    this.element.replaceChildren(
      dom.el("div", { className: "rg-sk", attrs: { style: "width:64%" } }),
      dom.el("div", { className: "rg-sk", attrs: { style: "width:86%" } }),
      dom.el("div", { className: "rg-sk", attrs: { style: "width:52%" } })
    );
  }

  setGenerate(onGenerate) {
    const { strings, dom, icons } = RepoGuide;
    this.element.dataset.state = "empty";
    const btn = dom.el("button", { className: "rg-btn", text: strings.similar.generate });
    btn.addEventListener("click", onGenerate);
    this.element.replaceChildren(
      dom.el("div", { className: "rg-similar-empty", children: [
        dom.el("div", { className: "rg-empty-art", html: icons.star }),
        dom.el("h2", { text: strings.similar.emptyTitle }),
        dom.el("p", { text: strings.similar.emptyBody }),
        btn,
      ] })
    );
  }

  setWorking(stage) {
    const { dom } = RepoGuide;
    this.element.dataset.state = "working";
    this.element.replaceChildren(
      dom.el("div", { className: "rg-similar-working", children: [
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
      dom.el("div", { className: "rg-similar-list", children: data.similar.map((r) => {
        const url = `${RepoGuide.config.github.webUrl}/${r.full_name}`;
        const row = dom.el("a", { className: "rg-similar-row", attrs: { href: url, target: "_blank", rel: "noopener noreferrer", title: strings.similar.openTitle(r.full_name) }, children: [
          dom.el("span", { className: "rg-similar-head", children: [
            dom.el("span", { className: "rg-similar-name", text: r.full_name }),
            dom.el("span", { className: "rg-similar-meta", children: [
              dom.el("span", { className: "rg-similar-match", text: strings.similar.match(Math.round((r.similarity || 0) * 100)) }),
              r.language ? dom.el("span", { className: "rg-similar-lang", text: r.language }) : null,
              dom.el("span", { className: "rg-similar-stars", html: icons.star, children: [
                dom.el("span", { text: formatStars(r.stars) }),
              ] }),
            ].filter(Boolean) }),
          ] }),
          dom.el("span", { className: "rg-similar-reason", text: r.reason }),
          (r.shared_topics || []).length
            ? dom.el("span", { className: "rg-similar-topics", children: r.shared_topics.slice(0, 4).map((t) =>
                dom.el("span", { className: "rg-similar-topic", text: t })) })
            : null,
        ].filter(Boolean) });
        return row;
      }) })
    );
  }

  setError(reason, onRetry) {
    const { strings, dom } = RepoGuide;
    this.element.dataset.state = "error";
    const retry = dom.el("button", { className: "rg-btn", text: strings.similar.retry });
    retry.addEventListener("click", onRetry);
    this.element.replaceChildren(
      dom.el("div", { className: "rg-error-box", text: `${strings.similar.errorTitle}. ${reason}` }),
      retry
    );
  }
};

// 6500 -> "6.5k", 999 -> "999"
function formatStars(n) {
  if (n >= 1000) {
    const k = n / 1000;
    return `${k >= 100 ? Math.round(k) : k.toFixed(1).replace(/\.0$/, "")}k`;
  }
  return String(n);
}
