// Loads the extension's stylesheets (listed in config) once and hands the combined CSS to shadow roots.
RepoGuide.styles = (() => {
  let cached;

  async function load() {
    if (!cached) {
      cached = Promise.all(
        RepoGuide.config.ui.styleSheets.map((path) => fetch(chrome.runtime.getURL(path)).then((r) => r.text()))
      ).then((parts) => parts.join("\n"));
    }
    return cached;
  }

  async function applyTo(shadowRoot) {
    const style = document.createElement("style");
    style.textContent = (await load()) + `\n.rg{--rg-panel-width:${RepoGuide.config.ui.panelWidthPx}px}`;
    shadowRoot.prepend(style);
  }

  return { load, applyTo };
})();
