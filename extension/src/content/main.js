// Content script entry point: decides when the launcher exists and wires it to the panel,
// the repository summary (GitHub metadata + AI summary) and the Ask chat (real answers
// with citations, orchestrated through the service worker).
(() => {
  if (globalThis.__repoguideLoaded) return;
  globalThis.__repoguideLoaded = true;
  const { config, repoContext, strings } = RepoGuide;

  let launcher;
  let panel;
  let isOpen = false;
  const summaryCache = new Map(); // repo full name -> GitHub metadata, for this page session

  const ensureLauncher = () => (launcher ||= new RepoGuide.Launcher({ onToggle: () => setOpen(!isOpen) }));
  const ensurePanel = () => {
    if (!panel) {
      panel = new RepoGuide.Panel({ onClose: () => setOpen(false), onAsk: askQuestion });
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
      loadAiSummary(repo);
      return;
    }
    p.summary.setLoading();
    chrome.runtime.sendMessage({ type: config.messages.repoSummary, repo }, (res) => {
      if (res?.ok) {
        summaryCache.set(repo.full, res.data);
        p.summary.setData(res.data);
        p.chat.setRepoContext({ full: repo.full, branch: res.data.defaultBranch || "main" });
        loadAiSummary(repo);
      } else {
        p.summary.setError(res?.error || chrome.runtime.lastError?.message || "no response", () => loadSummary(repo));
      }
    });
  }

  // The AI summary: show the cached one if the backend has it, otherwise offer to write it.
  function loadAiSummary(repo) {
    const p = ensurePanel();
    p.summary.setAiChecking();
    chrome.runtime.sendMessage({ type: config.messages.summaryGet, repo: repo.full }, (res) => {
      if (res?.ok) {
        p.summary.setAiData(res.data);
      } else if (res?.status === 404) {
        p.summary.setAiGenerate(() => generateAiSummary(repo));
      } else {
        p.summary.setAiError(res?.error || chrome.runtime.lastError?.message || "no response", () => loadAiSummary(repo));
      }
    });
  }

  function generateAiSummary(repo) {
    const p = ensurePanel();
    p.summary.setAiWorking(strings.stages.summaryPrep);
    chrome.runtime.sendMessage({ type: config.messages.summaryGenerate, repo: repo.full }, (res) => {
      if (res?.ok) {
        p.summary.setAiData(res.data);
      } else {
        p.summary.setAiError(res?.error || chrome.runtime.lastError?.message || "no response", () => generateAiSummary(repo));
      }
    });
  }

  function askQuestion(question) {
    const p = ensurePanel();
    const repo = repoContext.current();
    if (!repo) return;
    p.chat.setRepoContext(p.chat.repo || { full: repo.full, branch: "main" });
    p.chat.setBusy(true);
    p.chat.showThinking(strings.stages.ask);
    chrome.runtime.sendMessage({ type: config.messages.ask, repo: repo.full, question }, (res) => {
      p.chat.setBusy(false);
      if (res?.ok) {
        p.chat.addAnswer(res.data);
      } else {
        const reason = res?.error || chrome.runtime.lastError?.message || strings.chat.offline;
        p.chat.addError(reason, () => {
          p.chat.addMessage("user", question);
          askQuestion(question);
        });
      }
    });
  }

  // Long-running stage updates from the service worker ("Cloning…", "Indexing…", "Writing…").
  chrome.runtime.onMessage.addListener((msg) => {
    if (msg?.type !== config.messages.progress || !panel) return;
    if (msg.op === "ask") panel.chat.updateStatus(msg.stage);
    if (msg.op === "summary") panel.summary.updateAiStage(msg.stage);
  });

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
