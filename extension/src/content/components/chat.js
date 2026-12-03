// The Ask tab chat: message thread, empty state with suggested questions, and the composer.
// It renders messages (answers carry markdown and citation links) and reports sends through
// onSend; the answering flow lives in main.js and the service worker.
RepoGuide.Chat = class Chat {
  constructor({ onSend }) {
    const { strings, dom, icons, config } = RepoGuide;
    this.onSend = onSend;
    this.repo = null; // { full, branch } - set once the repo context and branch are known
    this.messages = []; // {type:"user"|"answer", ...} mirrors the persisted history

    this.exportButton = dom.el("button", {
      className: "rg-tool-btn",
      attrs: { type: "button", title: strings.chat.exportChat, "aria-label": strings.chat.exportChat },
      html: icons.download,
    });
    this.exportButton.addEventListener("click", () => this.exportMarkdown());
    this.clearButton = dom.el("button", {
      className: "rg-tool-btn",
      attrs: { type: "button", title: strings.chat.clearChat, "aria-label": strings.chat.clearChat },
      html: icons.trash,
    });
    this.clearButton.addEventListener("click", () => this.clearChat());
    this.toolbar = dom.el("div", { className: "rg-chat-tools", attrs: { hidden: "" }, children: [
      this.exportButton, this.clearButton,
    ] });

    this.thread = dom.el("div", { className: "rg-thread", attrs: { "aria-live": "polite" } });

    this.empty = dom.el("div", { className: "rg-chat-empty", children: [
      dom.el("div", { className: "rg-empty-art", html: icons.chat }),
      dom.el("h2", { text: strings.chat.emptyTitle }),
      dom.el("p", { text: strings.chat.emptyBody }),
      dom.el("div", { className: "rg-suggs", children: config.chat.suggestions.map((q) => {
        const chip = dom.el("button", { className: "rg-sugg", text: q });
        chip.addEventListener("click", () => this.send(q));
        return chip;
      }) }),
    ] });
    this.thread.appendChild(this.empty);

    this.input = dom.el("textarea", {
      className: "rg-input",
      attrs: { rows: "1", placeholder: strings.chat.inputPlaceholder, maxlength: String(config.chat.maxLength), "aria-label": strings.chat.inputPlaceholder },
    });
    this.sendButton = dom.el("button", { className: "rg-send", attrs: { type: "submit", title: strings.chat.send, "aria-label": strings.chat.send, disabled: "" }, html: icons.send });
    const form = dom.el("form", { className: "rg-composer", children: [this.input, this.sendButton] });
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      this.send(this.input.value);
    });
    this.input.addEventListener("input", () => {
      this.sendButton.toggleAttribute("disabled", this.busy || !this.input.value.trim());
      this.input.style.height = "auto";
      this.input.style.height = `${this.input.scrollHeight}px`;
    });
    this.input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        this.send(this.input.value);
      }
    });

    this.element = dom.el("section", { className: "rg-chat", children: [this.toolbar, this.thread, form] });
  }

  setRepoContext(repo) {
    this.repo = repo;
  }

  setBeginner(on) {
    this.input.placeholder = on ? RepoGuide.strings.chat.inputPlaceholderBeginner : RepoGuide.strings.chat.inputPlaceholder;
  }

  setBusy(busy) {
    this.busy = busy;
    this.input.toggleAttribute("disabled", busy);
    this.sendButton.toggleAttribute("disabled", busy || !this.input.value.trim());
  }

  send(text) {
    const question = String(text || "").trim();
    if (!question || this.busy) return;
    this.input.value = "";
    this.input.style.height = "auto";
    this.addMessage("user", question);
    this.onSend(question);
  }

  addMessage(role, text, record = true) {
    this.empty.remove();
    if (record && role === "user") this._record({ type: "user", text });
    const bubble = RepoGuide.dom.el("div", { className: `rg-msg rg-msg-${role}`, text });
    this.thread.appendChild(bubble);
    this.thread.scrollTop = this.thread.scrollHeight;
    return bubble;
  }

  // Mirror one entry into memory and storage, and show the toolbar once there is anything.
  _record(entry) {
    this.messages.push(entry);
    this.toolbar.hidden = false;
    if (this.repo) RepoGuide.chatHistory.append(this.repo.full, entry);
  }

  // A thinking bubble whose status line follows the backend's stages ("Cloning…", "Thinking…").
  showThinking(stage) {
    this.empty.remove();
    this.thinking = RepoGuide.dom.el("div", { className: "rg-msg rg-msg-assistant rg-thinking", children: [
      RepoGuide.dom.el("span", { className: "rg-dots", html: "<i></i><i></i><i></i>" }),
      RepoGuide.dom.el("span", { className: "rg-stage", text: stage }),
    ] });
    this.thread.appendChild(this.thinking);
    this.thread.scrollTop = this.thread.scrollHeight;
  }

  updateStatus(stage) {
    const el = this.thinking?.querySelector(".rg-stage");
    if (el) el.textContent = stage;
  }

  clearThinking() {
    this.thinking?.remove();
    this.thinking = null;
  }

  // The answer: markdown rendered, [n] markers turned into links, sources listed below.
  // onFeedback(rating) is optional; when given, the bubble gets thumbs up/down buttons.
  addAnswer({ answer, citations, question }, onFeedback, record = true) {
    this.clearThinking();
    this.empty.remove();
    const { dom, strings, markdown, config } = RepoGuide;
    const byIndex = new Map(citations.map((c) => [c.index, c]));
    const citeUrl = (c) =>
      `${config.github.webUrl}/${this.repo.full}/blob/${this.repo.branch}/${c.path}#L${c.start_line}` +
      (c.end_line > c.start_line ? `-L${c.end_line}` : "");

    let html = markdown.render(answer);
    html = html.replace(/\[(\d+(?:\s*,\s*\d+)*)\]/g, (match, group) =>
      group
        .split(/\s*,\s*/)
        .map((n) => {
          const c = byIndex.get(Number(n));
          return c ? `<a class="rg-cite" href="${citeUrl(c)}" target="_blank" rel="noopener noreferrer">[${n}]</a>` : `[${n}]`;
        })
        .join("")
    );

    const children = [dom.el("div", { className: "rg-answer", html })];
    if (citations.length) {
      children.push(
        dom.el("div", { className: "rg-sources", children: [
          dom.el("div", { className: "rg-sources-label", text: strings.chat.sources }),
          ...citations.slice(0, 6).map((c) =>
            dom.el("a", {
              className: "rg-source",
              attrs: { href: citeUrl(c), target: "_blank", rel: "noopener noreferrer" },
              children: [
                dom.el("span", { className: "rg-source-n", text: String(c.index) }),
                dom.el("span", {
                  className: "rg-source-path",
                  text: `${c.path}:${c.start_line}${c.end_line > c.start_line ? `-${c.end_line}` : ""}`,
                }),
              ],
            })
          ),
        ] })
      );
    }

    if (record) this._record({ type: "answer", question, answer, citations });
    children.push(this._actionsRow(answer, question, onFeedback));

    const bubble = dom.el("div", { className: "rg-msg rg-msg-assistant", children });
    this.thread.appendChild(bubble);
    this.thread.scrollTop = this.thread.scrollHeight;
  }

  // Actions under an answer: a copy button on the left, thumbs up/down on the right.
  // One rating sends the feedback and the thumbs collapse to a thank-you (one vote
  // per bubble); the copy button stays put.
  _actionsRow(answer, question, onFeedback) {
    const { dom, strings, icons } = RepoGuide;
    const copyBtn = dom.el("button", {
      className: "rg-feedback-btn",
      attrs: { type: "button", title: strings.chat.copyAnswer, "aria-label": strings.chat.copyAnswer },
      html: icons.copy,
    });
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(answer);
      } catch {
        const tmp = dom.el("textarea", { text: answer });
        document.body.appendChild(tmp);
        tmp.select();
        document.execCommand("copy");
        tmp.remove();
      }
      copyBtn.innerHTML = icons.check;
      copyBtn.classList.add("is-chosen");
      setTimeout(() => {
        copyBtn.innerHTML = icons.copy;
        copyBtn.classList.remove("is-chosen");
      }, 1200);
    });

    const right = dom.el("span", { className: "rg-feedback-right" });
    if (onFeedback) {
      const pick = (rating, btn) => {
        if (right.dataset.done) return;
        right.dataset.done = "1";
        btn.classList.add("is-chosen");
        onFeedback(rating);
        right.replaceChildren(dom.el("span", { className: "rg-feedback-thanks", text: strings.chat.feedbackThanks }));
      };
      const up = dom.el("button", {
        className: "rg-feedback-btn",
        attrs: { type: "button", title: strings.chat.feedbackHelpful, "aria-label": strings.chat.feedbackHelpful },
        html: icons.thumbUp,
      });
      const down = dom.el("button", {
        className: "rg-feedback-btn",
        attrs: { type: "button", title: strings.chat.feedbackNotHelpful, "aria-label": strings.chat.feedbackNotHelpful },
        html: icons.thumbDown,
      });
      up.addEventListener("click", () => pick("up", up));
      down.addEventListener("click", () => pick("down", down));
      right.append(up, down);
    }
    return dom.el("div", { className: "rg-feedback", children: [copyBtn, right] });
  }

  // Replay the saved thread for this repo (panel reopened, page reloaded, browser
  // restarted). makeFeedback(data) returns the rating callback for a restored answer.
  async restore(makeFeedback) {
    if (!this.repo || this._restored === this.repo.full) return;
    this._restored = this.repo.full;
    const items = await RepoGuide.chatHistory.load(this.repo.full);
    for (const item of items) {
      if (item.type === "user") {
        this.addMessage("user", item.text, false);
      } else if (item.type === "answer") {
        this.messages.push(item);
        this.addAnswer(item, makeFeedback ? makeFeedback(item) : null, false);
      }
    }
    this.toolbar.hidden = this.messages.length === 0;
    this.thread.scrollTop = this.thread.scrollHeight;
  }

  // Download the thread as a Markdown file with the sources linked to GitHub.
  exportMarkdown() {
    if (!this.repo || !this.messages.length) return;
    const md = RepoGuide.chatHistory.toMarkdown(this.repo.full, this.repo.branch, this.messages);
    const url = URL.createObjectURL(new Blob([md], { type: "text/markdown" }));
    const a = RepoGuide.dom.el("a", {
      attrs: { href: url, download: `repoguide-chat-${this.repo.full.replace("/", "-")}.md` },
    });
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  }

  clearChat() {
    if (!this.messages.length || !confirm(RepoGuide.strings.chat.clearConfirm)) return;
    this.messages = [];
    if (this.repo) RepoGuide.chatHistory.clear(this.repo.full);
    this.thread.replaceChildren(this.empty);
    this.toolbar.hidden = true;
  }

  // After a file explain: a small action chip offering the impact view for that file.
  addImpactPrompt(path, onShow) {
    const { strings, dom, icons } = RepoGuide;
    const chip = dom.el("button", { className: "rg-impact-chip", attrs: { type: "button" }, children: [
      dom.el("span", { className: "rg-impact-chip-icon", html: icons.impact }),
      dom.el("span", { text: strings.impact.chipLabel }),
    ] });
    chip.addEventListener("click", () => {
      chip.remove();
      onShow();
    });
    const bubble = dom.el("div", { className: "rg-msg rg-msg-assistant rg-impact-prompt", children: [chip] });
    this.thread.appendChild(bubble);
    this.thread.scrollTop = this.thread.scrollHeight;
  }

  // The impact card: plain-language summary with a Technical/Plain English toggle,
  // then Used by / Uses lists linking to GitHub, and the blast radius - how far a
  // change or removal here ripples through the project. Toggling the style re-asks
  // the backend and updates this card in place.
  addImpact(data, onToggleStyle) {
    this.clearThinking();
    this.empty.remove();
    const { dom, strings, markdown, config } = RepoGuide;
    this.impactPath = data.path;
    const fileUrl = (p) => `${config.github.webUrl}/${this.repo.full}/blob/${this.repo.branch}/${p}`;
    const fileList = (files, emptyText) =>
      files.length
        ? dom.el("div", { className: "rg-impact-files", children: files.map((f) =>
            dom.el("a", { className: "rg-impact-file", attrs: { href: fileUrl(f), target: "_blank", rel: "noopener noreferrer" }, text: f })
          ) })
        : dom.el("div", { className: "rg-impact-empty", text: emptyText });

    this.impactSummary = dom.el("div", { className: "rg-answer rg-impact-summary", html: markdown.render(data.summary) });

    const styleBtn = (style, label) => {
      const b = dom.el("button", {
        className: "rg-impact-style" + (data.style === style ? " rg-impact-style-on" : ""),
        attrs: { type: "button", "aria-pressed": data.style === style ? "true" : "false" },
        text: label,
      });
      b.addEventListener("click", () => {
        if (b.classList.contains("rg-impact-style-on") || this.impactBusy) return;
        onToggleStyle(style);
      });
      return b;
    };
    this.impactToggle = dom.el("div", { className: "rg-impact-styles", attrs: { role: "group" }, children: [
      styleBtn("normal", strings.impact.technical),
      styleBtn("beginner", strings.impact.plain),
    ] });

    const children = [
      dom.el("div", { className: "rg-impact-head", children: [
        dom.el("span", { className: "rg-impact-title", attrs: { title: data.path }, text: strings.impact.title(data.path) }),
        this.impactToggle,
      ] }),
      this.impactSummary,
      dom.el("div", { className: "rg-impact-grid", children: [
        dom.el("div", { className: "rg-impact-col", children: [
          dom.el("div", { className: "rg-impact-label", text: strings.impact.usedBy(data.used_by.length) }),
          fileList(data.used_by, strings.impact.nothingUsesIt),
        ] }),
        dom.el("div", { className: "rg-impact-col", children: [
          dom.el("div", { className: "rg-impact-label", text: strings.impact.uses(data.uses.length) }),
          fileList(data.uses, strings.impact.usesNothing),
        ] }),
      ] }),
    ];
    if (data.blast_radius > 0) {
      children.push(dom.el("div", { className: "rg-impact-blast", children: [
        dom.el("div", { className: "rg-impact-label", text: strings.impact.blast(data.blast_radius) }),
        fileList(data.blast_sample, ""),
      ] }));
    }

    this.impactCard = dom.el("div", { className: "rg-msg rg-msg-assistant rg-impact", children });
    this.thread.appendChild(this.impactCard);
    this.thread.scrollTop = this.thread.scrollHeight;
  }

  // Same file, new wording: swap the summary text and toggle state without a new card.
  updateImpact(data) {
    if (!this.impactCard) return;
    this.impactSummary.innerHTML = RepoGuide.markdown.render(data.summary);
    for (const b of this.impactToggle.querySelectorAll(".rg-impact-style")) {
      const on = (b.textContent === RepoGuide.strings.impact.plain) === (data.style === "beginner");
      b.classList.toggle("rg-impact-style-on", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    }
    this.setImpactBusy(false);
    this.impactCard.scrollIntoView({ block: "nearest" });
  }

  setImpactBusy(busy) {
    this.impactBusy = busy;
    this.impactCard?.classList.toggle("rg-impact-busy", busy);
  }

  addError(text, onRetry) {
    this.clearThinking();
    this.empty.remove();
    const { strings, dom } = RepoGuide;
    // Server detail strings start lowercase; keep the sentence capitalized.
    const reason = text ? text.charAt(0).toUpperCase() + text.slice(1) : "";
    const children = [
      dom.el("div", { className: "rg-error-box", text: `${strings.chat.errorTitle}. ${reason}` }),
    ];
    if (onRetry) {
      const retry = dom.el("button", { className: "rg-btn", text: strings.chat.retry });
      retry.addEventListener("click", onRetry);
      children.push(retry);
    }
    const bubble = dom.el("div", { className: "rg-msg rg-msg-assistant", children });
    this.thread.appendChild(bubble);
    this.thread.scrollTop = this.thread.scrollHeight;
  }
};
