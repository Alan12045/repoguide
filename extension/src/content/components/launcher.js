// The RepoGuide button that sits in GitHub's repo header.
RepoGuide.Launcher = class Launcher {
  constructor({ onToggle }) {
    const { ui } = RepoGuide.config;
    const { strings, dom, icons } = RepoGuide;
    this.onToggle = onToggle;
    // <li> cannot host a shadow root, so the li wraps a div that does.
    this.element = dom.el("li", { attrs: { id: ui.launcherId } });
    this.element.style.cssText = "list-style:none;display:inline-flex;align-items:center;margin-left:8px;";
    this.host = dom.el("div");
    this.element.appendChild(this.host);
    this.shadow = this.host.attachShadow({ mode: "open" });
    this.shadow.innerHTML = `<div class="rg" data-theme="${dom.detectTheme()}">
      <button class="rg-launch" aria-haspopup="dialog" aria-expanded="false" title="${strings.launcher.title}">
        ${icons.logo("")}${strings.launcher.label}</button></div>`;
    RepoGuide.styles.applyTo(this.shadow);
    this.button.addEventListener("click", () => this.onToggle());
  }

  get button() {
    return this.shadow.querySelector(".rg-launch");
  }

  setExpanded(open) {
    this.button.setAttribute("aria-expanded", String(open));
  }

  /** Mount in the first matching header container, or float bottom-right as a last resort. */
  mount() {
    const target = document.querySelector(RepoGuide.config.github.launcherMounts.join(","));
    if (target) {
      target.prepend(this.element);
    } else {
      this.element.classList.add("rg-floating");
      this.element.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:2147482000;list-style:none;";
      document.body.appendChild(this.element);
    }
  }

  unmount() {
    this.element.remove();
  }
};
