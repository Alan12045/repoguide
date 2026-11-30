// The Story tab: the repo's commit history told as chapters - a timeline of eras,
// each named and narrated from its own commits. It only renders state it is given;
// fetching lives in main.js and the service worker.
RepoGuide.CommitStory = class CommitStory {
  constructor() {
    this.element = RepoGuide.dom.el("section", { className: "rg-story", attrs: { "aria-live": "polite", "data-state": "idle", hidden: "" } });
  }

  setChecking() {
    const { dom } = RepoGuide;
    this.element.dataset.state = "loading";
    this.element.replaceChildren(
      dom.el("div", { className: "rg-sk", attrs: { style: "width:60%" } }),
      dom.el("div", { className: "rg-sk", attrs: { style: "width:85%" } }),
      dom.el("div", { className: "rg-sk", attrs: { style: "width:75%" } })
    );
  }

  setGenerate(onGenerate) {
    const { strings, dom, icons } = RepoGuide;
    this.element.dataset.state = "empty";
    const btn = dom.el("button", { className: "rg-btn", text: strings.story.generate });
    btn.addEventListener("click", onGenerate);
    this.element.replaceChildren(
      dom.el("div", { className: "rg-story-empty", children: [
        dom.el("div", { className: "rg-empty-art", html: icons.story }),
        dom.el("h2", { text: strings.story.emptyTitle }),
        dom.el("p", { text: strings.story.emptyBody }),
        btn,
      ] })
    );
  }

  setWorking(stage) {
    const { dom } = RepoGuide;
    this.element.dataset.state = "working";
    this.element.replaceChildren(
      dom.el("div", { className: "rg-story-working", children: [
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
    const { strings, dom } = RepoGuide;
    this.element.dataset.state = "ok";
    const chapterCard = (c, last) =>
      dom.el("div", { className: "rg-story-chapter", children: [
        dom.el("div", { className: last ? "rg-story-rail rg-story-rail-end" : "rg-story-rail", children: [
          dom.el("span", { className: "rg-story-dot" }),
        ] }),
        dom.el("div", { className: "rg-story-card", children: [
          dom.el("div", { className: "rg-story-card-head", children: [
            dom.el("span", { className: "rg-story-title", text: c.title }),
            dom.el("span", { className: "rg-story-dates", text: c.start === c.end ? c.start : `${c.start} – ${c.end}` }),
          ] }),
          dom.el("div", { className: "rg-story-meta", children: [
            dom.el("span", { text: strings.story.commitCount(c.commits) }),
            ...(c.authors.length ? [dom.el("span", { className: "rg-story-authors", text: c.authors.join(", ") })] : []),
          ] }),
          dom.el("p", { className: "rg-story-summary", text: c.summary }),
        ] }),
      ] });

    this.element.replaceChildren(
      dom.el("div", { className: "rg-story-stats", children: [
        dom.el("span", { className: "rg-story-stat", text: strings.story.statCommits(data.total_commits) }),
        dom.el("span", { className: "rg-story-stat", text: strings.story.statContributors(data.contributors) }),
        dom.el("span", { className: "rg-story-stat", text: strings.story.statSince(data.first_commit.slice(0, 4)) }),
      ] }),
      dom.el("div", { className: "rg-story-timeline", children: data.chapters.map((c, i) => chapterCard(c, i === data.chapters.length - 1)) })
    );
  }

  setError(reason, onRetry) {
    const { strings, dom } = RepoGuide;
    this.element.dataset.state = "error";
    const retry = dom.el("button", { className: "rg-btn", text: strings.story.retry });
    retry.addEventListener("click", onRetry);
    this.element.replaceChildren(
      dom.el("div", { className: "rg-error-box", text: `${strings.story.errorTitle}. ${reason}` }),
      retry
    );
  }
};
