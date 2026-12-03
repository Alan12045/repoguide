// Content script entry point: decides when the launcher exists and wires it to the panel,
// the repository summary (GitHub metadata + AI summary) and the Ask chat (real answers
// with citations, orchestrated through the service worker).
(() => {
  if (globalThis.__repoguideLoaded) return;
  globalThis.__repoguideLoaded = true;
  const { config, repoContext, strings } = RepoGuide;

  let launcher;
  let panel;
  let explainer;
  let isOpen = false;
  let beginnerMode = false;
  const summaryCache = new Map(); // repo full name -> GitHub metadata, for this page session

  const ensureLauncher = () => (launcher ||= new RepoGuide.Launcher({ onToggle: () => setOpen(!isOpen) }));
  const ensureExplainer = () =>
    (explainer ||= new RepoGuide.Explain({
      onExplain: (target) => explainPath(target),
      getBranch: () => panel?.chat?.repo?.branch,
    }));
  const ensurePanel = () => {
    if (!panel) {
      panel = new RepoGuide.Panel({
        onClose: () => setOpen(false),
        onAsk: askQuestion,
        onExplain: explainPath,
        onTab: activateTab,
        onBeginner: toggleBeginner,
      });
      panel.mount();
      RepoGuide.settings.get().then(({ beginnerMode: saved }) => {
        beginnerMode = saved;
        panel.setBeginner(saved);
      });
    }
    return panel;
  };

  function toggleBeginner(on) {
    beginnerMode = on;
    RepoGuide.settings.setBeginnerMode(on);
    ensurePanel().setBeginner(on);
  }

  // The Map tab: show the cached purpose map, or offer to build one.
  function activateTab(name) {
    const p = ensurePanel();
    p.showTab(name);
    if (name === "map") {
      const repo = repoContext.current();
      if (repo) loadMap(repo);
    }
    if (name === "similar") {
      const repo = repoContext.current();
      if (repo) loadSimilar(repo);
    }
    if (name === "story") {
      const repo = repoContext.current();
      if (repo) loadStory(repo);
    }
  }

  // The Story tab: show the cached commit story, or offer to tell it.
  function loadStory(repo) {
    const p = ensurePanel();
    p.story.setChecking();
    chrome.runtime.sendMessage({ type: config.messages.storyGet, repo: repo.full, style: beginnerMode ? "beginner" : "normal" }, (res) => {
      if (res?.ok) {
        p.story.setData(res.data);
      } else if (res?.status === 404) {
        p.story.setGenerate(() => generateStory(repo));
      } else {
        p.story.setError(res?.error || chrome.runtime.lastError?.message || "no response", () => loadStory(repo));
      }
    });
  }

  function generateStory(repo) {
    const p = ensurePanel();
    p.story.setWorking(strings.stages.story);
    chrome.runtime.sendMessage({ type: config.messages.storyGenerate, repo: repo.full, style: beginnerMode ? "beginner" : "normal" }, (res) => {
      if (res?.ok) {
        p.story.setData(res.data);
      } else {
        p.story.setError(res?.error || chrome.runtime.lastError?.message || "no response", () => generateStory(repo));
      }
    });
  }

  function loadMap(repo) {
    const p = ensurePanel();
    p.map.setChecking();
    chrome.runtime.sendMessage({ type: config.messages.mapGet, repo: repo.full }, (res) => {
      if (res?.ok) {
        p.map.setData(res.data);
      } else if (res?.status === 404) {
        p.map.setGenerate(() => generateMap(repo));
      } else {
        p.map.setError(res?.error || chrome.runtime.lastError?.message || "no response", () => loadMap(repo));
      }
    });
  }

  function generateMap(repo) {
    const p = ensurePanel();
    p.map.setWorking(strings.stages.map);
    chrome.runtime.sendMessage({ type: config.messages.mapGenerate, repo: repo.full, style: beginnerMode ? "beginner" : "normal" }, (res) => {
      if (res?.ok) {
        p.map.setData(res.data);
      } else {
        p.map.setError(res?.error || chrome.runtime.lastError?.message || "no response", () => generateMap(repo));
      }
    });
  }

  function loadSimilar(repo) {
    const p = ensurePanel();
    p.similar.setChecking();
    chrome.runtime.sendMessage({ type: config.messages.similarGet, repo: repo.full }, (res) => {
      if (res?.ok) {
        p.similar.setData(res.data);
      } else if (res?.status === 404) {
        p.similar.setGenerate(() => generateSimilar(repo));
      } else {
        p.similar.setError(res?.error || chrome.runtime.lastError?.message || "no response", () => loadSimilar(repo));
      }
    });
  }

  function generateSimilar(repo) {
    const p = ensurePanel();
    p.similar.setWorking(strings.stages.similar);
    chrome.runtime.sendMessage({ type: config.messages.similarGenerate, repo: repo.full, style: beginnerMode ? "beginner" : "normal" }, (res) => {
      if (res?.ok) {
        p.similar.setData(res.data);
      } else {
        p.similar.setError(res?.error || chrome.runtime.lastError?.message || "no response", () => generateSimilar(repo));
      }
    });
  }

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
        p.chat.restore((data) => (rating) => sendAnswerFeedback(repo.full, data, rating));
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

  // A file/folder Explain click: opens the panel and asks the backend about that path.
  function explainPath(target) {
    const p = ensurePanel();
    const repo = repoContext.current();
    if (!repo) return;
    if (!isOpen) setOpen(true);
    p.showTab("ask"); // an explain click always lands in the chat thread
    p.chat.setRepoContext(p.chat.repo || { full: repo.full, branch: "main" });
    p.chat.setBusy(true);
    p.chat.addMessage("user", target.kind === "folder" ? strings.explain.userLabelFolder(target.path) : strings.explain.userLabelFile(target.path));
    p.chat.showThinking(strings.stages.explain(target.path));
    chrome.runtime.sendMessage({ type: config.messages.explain, repo: repo.full, path: target.path, kind: target.kind, style: beginnerMode ? "beginner" : "normal" }, (res) => {
      p.chat.setBusy(false);
      if (res?.ok) {
        p.chat.addAnswer(res.data);
        if (target.kind === "file") {
          p.chat.addImpactPrompt(target.path, () => showImpact(target.path));
        }
      } else {
        p.chat.addError(res?.error || chrome.runtime.lastError?.message || strings.chat.offline, () => explainPath(target));
      }
    });
  }

  // The impact view: serve the cached card when the backend has one, otherwise trace it.
  // style is "normal" (technical) or "beginner" (plain English); toggling it on the card
  // re-enters here and updates the same card in place.
  function showImpact(path, style) {
    const p = ensurePanel();
    const repo = repoContext.current();
    if (!repo) return;
    const wantStyle = style || (beginnerMode ? "beginner" : "normal");
    const sameCard = p.chat.impactPath === path && p.chat.impactCard;
    if (sameCard) {
      p.chat.setImpactBusy(true);
    } else {
      p.chat.setBusy(true);
      p.chat.showThinking(strings.stages.impact(path));
    }
    const render = (data) => {
      if (sameCard) {
        p.chat.updateImpact(data);
      } else {
        p.chat.addImpact(data, (newStyle) => showImpact(path, newStyle));
      }
    };
    const fail = (err) => {
      p.chat.setImpactBusy(false);
      p.chat.setBusy(false);
      p.chat.addError(err || strings.chat.offline, () => showImpact(path, wantStyle));
    };
    chrome.runtime.sendMessage({ type: config.messages.impactGet, repo: repo.full, path, style: wantStyle }, (res) => {
      if (res?.ok) {
        p.chat.setBusy(false);
        render(res.data);
      } else if (res?.status === 404) {
        chrome.runtime.sendMessage({ type: config.messages.impactGenerate, repo: repo.full, path, style: wantStyle }, (gen) => {
          p.chat.setBusy(false);
          if (gen?.ok) {
            render(gen.data);
          } else {
            fail(gen?.error || chrome.runtime.lastError?.message);
          }
        });
      } else {
        fail(res?.error || chrome.runtime.lastError?.message);
      }
    });
  }

  // Thumbs up/down on an answer -> the backend appends it to the feedback log.
  // Fire-and-forget: the row already thanked the user, a lost rating is harmless.
  function sendAnswerFeedback(fullName, data, rating) {
    chrome.runtime.sendMessage({
      type: config.messages.feedback,
      repo: fullName,
      feedback: {
        question: data.question || "",
        answer: data.answer || "",
        rating,
        style: beginnerMode ? "beginner" : "normal",
      },
    });
  }

  function askQuestion(question) {
    const p = ensurePanel();
    const repo = repoContext.current();
    if (!repo) return;
    p.chat.setRepoContext(p.chat.repo || { full: repo.full, branch: "main" });
    p.chat.restore((data) => (rating) => sendAnswerFeedback(repo.full, data, rating));
    p.chat.setBusy(true);
    p.chat.showThinking(strings.stages.ask);
    chrome.runtime.sendMessage({ type: config.messages.ask, repo: repo.full, question, style: beginnerMode ? "beginner" : "normal" }, (res) => {
      p.chat.setBusy(false);
      if (res?.ok) {
        p.chat.addAnswer(res.data, (rating) => sendAnswerFeedback(repo.full, res.data, rating));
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
    if (msg.op === "map") panel.map.updateStage(msg.stage);
    if (msg.op === "story") panel.story.updateStage(msg.stage);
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
    if (onRepo) ensureExplainer().scan();
  }

  document.addEventListener("keydown", (e) => e.key === config.ui.closeKey && isOpen && setOpen(false));
  new MutationObserver(sync).observe(document.documentElement, { childList: true, subtree: true });
  document.addEventListener("turbo:render", sync);
  globalThis.addEventListener("popstate", sync);
  sync();
})();
