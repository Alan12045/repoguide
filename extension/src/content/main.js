// Content script entry point: decides when the launcher exists and wires it to the panel.
(() => {
  if (globalThis.__repoguideLoaded) return;
  globalThis.__repoguideLoaded = true;
  const { config, repoContext } = RepoGuide;

  let launcher;
  let panel;
  let isOpen = false;

  const ensureLauncher = () => (launcher ||= new RepoGuide.Launcher({ onToggle: () => setOpen(!isOpen) }));
  const ensurePanel = () => {
    if (!panel) {
      panel = new RepoGuide.Panel({ onClose: () => setOpen(false), onRetry: refreshStatus });
      panel.mount();
    }
    return panel;
  };

  function refreshStatus() {
    const p = ensurePanel();
    p.setConnecting();
    chrome.runtime.sendMessage({ type: config.messages.health }, (res) => {
      p.setStatus(res || { ok: false, error: chrome.runtime.lastError?.message || "no response" });
    });
  }

  function setOpen(open) {
    isOpen = open;
    const p = ensurePanel();
    p.setRepo(repoContext.current());
    p.setOpen(open);
    launcher?.setExpanded(open);
    if (open) refreshStatus();
  }

  function sync() {
    const onRepo = Boolean(repoContext.current());
    const mounted = Boolean(document.getElementById(config.ui.launcherId));
    if (!onRepo) {
      launcher?.unmount();
      if (isOpen) setOpen(false);
    } else if (!mounted) {
      ensureLauncher().mount();
    }
  }

  document.addEventListener("keydown", (e) => e.key === config.ui.closeKey && isOpen && setOpen(false));
  new MutationObserver(sync).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("turbo:render", sync);
  globalThis.addEventListener("popstate", sync);
  sync();
})();
