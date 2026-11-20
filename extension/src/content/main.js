// Content script entry point: decides when the launcher exists and wires it to the panel,
// the repository summary and the chat.
(() => {
  if (globalThis.__repoguideLoaded) return;
  globalThis.__repoguideLoaded = true;
  const { config, repoContext, strings } = RepoGuide;

  let launcher;
  let panel;
  let isOpen = false;
  const summaryCache = new Map(); // repo full name -> summary data, for this page session

  const ensureLauncher = () => (launcher ||= new RepoGuide.Launcher({ onToggle: () => setOpen(!isOpen) }));
  const ensurePanel = () => {
    if (!panel) {
      panel = new RepoGuide.Panel({ onClose: () => setOpen(false), onAsk: answerPlaceholder });
      panel.mount();
    }
    return panel;
  };

  function refreshBackend() {
    chrome.runtime.sendMessage({ type: config.messages.health }, (res) => {
      ensurePanel().setBackendStatus(res || { ok: false });
    });
  }

  function loadSummary(repo) {
    const p = ensurePanel();
    const cached = summaryCache.get(repo.full);
    if (cached) {
      p.summary.setData(cached);
      return;
    }
    p.summary.setLoading();
    chrome.runtime.sendMessage({ type: config.messages.repoSummary, repo }, (res) => {
      if (res?.ok) {
        summaryCache.set(repo.full, res.data);
        p.summary.setData(res.data);
      } else {
        p.summary.setError(res?.error || chrome.runtime.lastError?.message || "no response", () => loadSummary(repo));
      }
    });
  }

  // Real answers arrive once the backend indexes the repo (later days). For now the chat
  // acknowledges the question with an honest placeholder.
  function answerPlaceholder() {
    const p = ensurePanel();
    setTimeout(() => p.chat.addMessage("assistant", strings.chat.pendingReply), config.chat.replyDelayMs);
  }

  function setOpen(open) {
    isOpen = open;
    const repo = repoContext.current();
    const p = ensurePanel();
    p.setRepo(repo);
    p.setOpen(open);
    launcher?.setExpanded(open);
    if (open && repo) {
      refreshBackend();
      loadSummary(repo);
    }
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
