// Small DOM helpers shared by components.
RepoGuide.dom = (() => {
  function el(tag, { className, attrs = {}, text, html, children = [] } = {}) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (text !== undefined) node.textContent = text;
    if (html !== undefined) node.innerHTML = html;
    children.forEach((c) => node.appendChild(c));
    return node;
  }

  function detectTheme() {
    const root = document.documentElement;
    const mode = root.getAttribute("data-color-mode");
    if (mode === "dark") return "dark";
    if (mode === "auto" && globalThis.matchMedia("(prefers-color-scheme: dark)").matches) return "dark";
    return "light";
  }

  return { el, detectTheme };
})();
