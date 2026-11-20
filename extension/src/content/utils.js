// Small DOM and formatting helpers shared by components.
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

  // 12345 -> "12.3k"
  function formatCount(n) {
    if (n === null || n === undefined) return "";
    if (n < 1000) return String(n);
    if (n < 10000) return `${(n / 1000).toFixed(1).replace(/\.0$/, "")}k`;
    if (n < 1000000) return `${Math.round(n / 1000)}k`;
    return `${(n / 1000000).toFixed(1).replace(/\.0$/, "")}M`;
  }

  // ISO timestamp -> "3 days ago"
  function relativeTime(iso) {
    if (!iso) return "";
    const diff = Date.now() - new Date(iso).getTime();
    const units = [
      [31536000000, "year"],
      [2592000000, "month"],
      [604800000, "week"],
      [86400000, "day"],
      [3600000, "hour"],
      [60000, "minute"],
    ];
    for (const [ms, label] of units) {
      const n = Math.floor(diff / ms);
      if (n >= 1) return `${n} ${label}${n === 1 ? "" : "s"} ago`;
    }
    return "just now";
  }

  return { el, detectTheme, formatCount, relativeTime };
})();
