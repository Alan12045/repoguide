// The Ask tab chat: message thread, empty state with suggested questions, and the composer.
// It renders messages and reports sends through onSend; answering logic lives outside.
RepoGuide.Chat = class Chat {
  constructor({ onSend }) {
    const { strings, dom, icons, config } = RepoGuide;
    this.onSend = onSend;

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
      this.sendButton.toggleAttribute("disabled", !this.input.value.trim());
      this.input.style.height = "auto";
      this.input.style.height = `${this.input.scrollHeight}px`;
    });
    this.input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        this.send(this.input.value);
      }
    });

    this.element = dom.el("section", { className: "rg-chat", children: [this.thread, form] });
  }

  send(text) {
    const question = String(text || "").trim();
    if (!question) return;
    this.input.value = "";
    this.input.style.height = "auto";
    this.sendButton.toggleAttribute("disabled", true);
    this.addMessage("user", question);
    this.onSend(question);
  }

  addMessage(role, text) {
    this.empty.remove();
    const bubble = RepoGuide.dom.el("div", { className: `rg-msg rg-msg-${role}`, text });
    this.thread.appendChild(bubble);
    this.thread.scrollTop = this.thread.scrollHeight;
    return bubble;
  }
};
