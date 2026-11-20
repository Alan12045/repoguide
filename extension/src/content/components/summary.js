// The repository summary card: GitHub API metadata rendered state by state.
// It only renders what it is given; fetching lives in main.js and the service worker.
RepoGuide.Summary = class Summary {
  constructor() {
    this.element = RepoGuide.dom.el("section", {
      className: "rg-summary",
      attrs: { "aria-live": "polite", "data-state": "idle" },
    });
  }

  setLoading() {
    const { strings, dom } = RepoGuide;
    this.element.dataset.state = "loading";
    this.element.replaceChildren(
      dom.el("div", { className: "rg-sum-head", children: [
        dom.el("span", { className: "rg-sum-label", text: strings.summary.label }),
      ] }),
      dom.el("div", { className: "rg-sk", attrs: { style: "width:88%" } }),
      dom.el("div", { className: "rg-sk", attrs: { style: "width:62%" } }),
      dom.el("div", { className: "rg-sk", attrs: { style: "width:74%" } })
    );
  }

  setData(d) {
    const { strings, dom, icons, config } = RepoGuide;
    const stat = (icon, text, label) =>
      dom.el("span", { className: "rg-stat", attrs: { title: label }, html: icon, children: [document.createTextNode(text)] });

    const meta = dom.el("div", { className: "rg-sum-meta" });
    if (d.language) {
      const color = config.github.languageColors[d.language];
      meta.appendChild(
        dom.el("span", { className: "rg-stat rg-lang", children: [
          dom.el("i", { className: "rg-lang-dot", attrs: color ? { style: `background:${color}` } : {} }),
          document.createTextNode(d.language),
        ] })
      );
    }
    meta.appendChild(stat(icons.star, dom.formatCount(d.stars), "Stars"));
    meta.appendChild(stat(icons.fork, dom.formatCount(d.forks), "Forks"));
    meta.appendChild(stat(icons.issue, dom.formatCount(d.openIssues), "Open issues"));
    if (d.license) meta.appendChild(dom.el("span", { className: "rg-stat rg-license", text: d.license }));

    const children = [
      dom.el("div", { className: "rg-sum-head", children: [
        dom.el("span", { className: "rg-sum-label", text: strings.summary.label }),
        dom.el("span", { className: "rg-sum-updated", text: strings.summary.updated(dom.relativeTime(d.updatedAt)) }),
      ] }),
      dom.el("p", { className: "rg-sum-desc", text: d.description || strings.summary.noDescription }),
      meta,
    ];

    if (d.topics.length) {
      children.push(
        dom.el("div", { className: "rg-topics", children: d.topics.map((t) => dom.el("span", { className: "rg-topic", text: t })) })
      );
    }
    if (d.readmeExcerpt) {
      children.push(
        dom.el("div", { className: "rg-readme", children: [
          dom.el("div", { className: "rg-readme-label", text: strings.summary.readmeLabel }),
          dom.el("p", { text: d.readmeExcerpt }),
        ] })
      );
    }

    this.element.dataset.state = "ok";
    this.element.replaceChildren(...children);
  }

  setError(reason, onRetry) {
    const { strings, dom } = RepoGuide;
    const retry = dom.el("button", { className: "rg-btn", text: strings.summary.retry });
    retry.addEventListener("click", onRetry);
    this.element.dataset.state = "error";
    this.element.replaceChildren(
      dom.el("div", { className: "rg-sum-head", children: [
        dom.el("span", { className: "rg-sum-label", text: strings.summary.label }),
      ] }),
      dom.el("div", { className: "rg-error-box", text: `${strings.summary.errorTitle}. ${strings.summary.errorBody(reason)}` }),
      retry
    );
  }
};
