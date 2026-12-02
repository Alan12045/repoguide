// Service worker: relays backend and GitHub API calls for content scripts, orchestrates the
// clone -> index -> answer/summary flow, and reports long stages back to the tab.
importScripts(
  "../shared/namespace.js",
  "../shared/config.js",
  "../shared/strings.js",
  "../shared/http.js",
  "../shared/settings-service.js",
  "../shared/backend-client.js",
  "../shared/github-client.js"
);

const { messages } = RepoGuide.config;
const { backendClient, settings, strings } = RepoGuide;

chrome.runtime.onInstalled.addListener(async () => {
  await settings.setBackendUrl((await settings.get()).backendUrl);
});

// Ensure the backend has this repo cloned and indexed, reporting each stage to the tab.
async function ensureIndexed(backendUrl, fullName, token, report) {
  const status = await backendClient.indexStatus(backendUrl, fullName);
  if (status.ok) return;
  report(strings.stages.clone);
  const cloned = await backendClient.cloneRepo(backendUrl, fullName, token);
  if (!cloned.ok) throw toError(cloned);
  report(strings.stages.index);
  const indexed = await backendClient.indexRepo(backendUrl, fullName);
  if (!indexed.ok) throw toError(indexed);
}

function toError(res) {
  const err = new Error(res.error);
  err.status = res.status;
  return err;
}

function reporter(sender, op) {
  const tabId = sender?.tab?.id;
  if (tabId === undefined) return () => {};
  return (stage) => chrome.tabs.sendMessage(tabId, { type: messages.progress, op, stage }).catch(() => {});
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.type === messages.health) {
    settings
      .get()
      .then(({ backendUrl }) => backendClient.health(backendUrl))
      .then(sendResponse);
    return true; // keep the channel open for the async reply
  }

  if (msg?.type === messages.repoSummary) {
    settings
      .get()
      .then(({ githubToken }) => RepoGuide.githubClient.summary(msg.repo, githubToken))
      .then((data) => sendResponse({ ok: true, data }))
      .catch((err) => sendResponse({ ok: false, status: err.status, error: String(err.message || err) }));
    return true;
  }

  if (msg?.type === messages.ask) {
    (async () => {
      const { backendUrl, githubToken } = await settings.get();
      const report = reporter(sender, "ask");
      try {
        await ensureIndexed(backendUrl, msg.repo, githubToken, report);
        report(strings.stages.ask);
        sendResponse(await backendClient.ask(backendUrl, msg.repo, msg.question, msg.style));
      } catch (err) {
        sendResponse({ ok: false, status: err.status, error: String(err.message || err) });
      }
    })();
    return true;
  }

  if (msg?.type === messages.feedback) {
    (async () => {
      const { backendUrl } = await settings.get();
      try {
        sendResponse(await backendClient.feedback(backendUrl, msg.repo, msg.feedback));
      } catch (err) {
        sendResponse({ ok: false, status: err.status, error: String(err.message || err) });
      }
    })();
    return true;
  }

  if (msg?.type === messages.explain) {
    (async () => {
      const { backendUrl, githubToken } = await settings.get();
      const report = reporter(sender, "ask"); // same op: the chat thread shows the stages
      try {
        await ensureIndexed(backendUrl, msg.repo, githubToken, report);
        report(strings.stages.explain(msg.path));
        sendResponse(await backendClient.explain(backendUrl, msg.repo, msg.path, msg.kind, msg.style));
      } catch (err) {
        sendResponse({ ok: false, status: err.status, error: String(err.message || err) });
      }
    })();
    return true;
  }

  if (msg?.type === messages.mapGet) {
    (async () => {
      const { backendUrl } = await settings.get();
      sendResponse(await backendClient.getMap(backendUrl, msg.repo));
    })();
    return true;
  }

  if (msg?.type === messages.mapGenerate) {
    (async () => {
      const { backendUrl, githubToken } = await settings.get();
      const report = reporter(sender, "map");
      try {
        report(strings.stages.summaryPrep);
        await ensureIndexed(backendUrl, msg.repo, githubToken, report);
        report(strings.stages.map);
        sendResponse(await backendClient.createMap(backendUrl, msg.repo, msg.style));
      } catch (err) {
        sendResponse({ ok: false, status: err.status, error: String(err.message || err) });
      }
    })();
    return true;
  }

  if (msg?.type === messages.similarGet) {
    (async () => {
      const { backendUrl } = await settings.get();
      sendResponse(await backendClient.getSimilar(backendUrl, msg.repo));
    })();
    return true;
  }

  if (msg?.type === messages.similarGenerate) {
    (async () => {
      const { backendUrl } = await settings.get();
      const report = reporter(sender, "similar");
      try {
        // Similar works from GitHub metadata alone - no clone or index needed.
        report(strings.stages.similar);
        sendResponse(await backendClient.createSimilar(backendUrl, msg.repo, msg.style));
      } catch (err) {
        sendResponse({ ok: false, status: err.status, error: String(err.message || err) });
      }
    })();
    return true;
  }

  if (msg?.type === messages.impactGet) {
    (async () => {
      const { backendUrl } = await settings.get();
      sendResponse(await backendClient.getImpact(backendUrl, msg.repo, msg.path, msg.style));
    })();
    return true;
  }

  if (msg?.type === messages.impactGenerate) {
    (async () => {
      const { backendUrl, githubToken } = await settings.get();
      const report = reporter(sender, "ask"); // same op: the chat thread shows the stages
      try {
        await ensureIndexed(backendUrl, msg.repo, githubToken, report);
        report(strings.stages.impact(msg.path));
        sendResponse(await backendClient.createImpact(backendUrl, msg.repo, msg.path, msg.style));
      } catch (err) {
        sendResponse({ ok: false, status: err.status, error: String(err.message || err) });
      }
    })();
    return true;
  }

  if (msg?.type === messages.storyGet) {
    (async () => {
      const { backendUrl } = await settings.get();
      sendResponse(await backendClient.getStory(backendUrl, msg.repo, msg.style));
    })();
    return true;
  }

  if (msg?.type === messages.storyGenerate) {
    (async () => {
      const { backendUrl, githubToken } = await settings.get();
      const report = reporter(sender, "story");
      try {
        // The story reads git history, not the index: clone is enough. If the repo is
        // missing, clone it first; the backend deepens the shallow clone itself.
        const have = await backendClient.getRepo(backendUrl, msg.repo);
        if (!have.ok) {
          report(strings.stages.clone);
          const cloned = await backendClient.cloneRepo(backendUrl, msg.repo, githubToken);
          if (!cloned.ok) throw toError(cloned);
        }
        report(strings.stages.story);
        sendResponse(await backendClient.createStory(backendUrl, msg.repo, msg.style, githubToken));
      } catch (err) {
        sendResponse({ ok: false, status: err.status, error: String(err.message || err) });
      }
    })();
    return true;
  }

  if (msg?.type === messages.summaryGet) {
    (async () => {
      const { backendUrl } = await settings.get();
      sendResponse(await backendClient.getSummary(backendUrl, msg.repo));
    })();
    return true;
  }

  if (msg?.type === messages.summaryGenerate) {
    (async () => {
      const { backendUrl, githubToken } = await settings.get();
      const report = reporter(sender, "summary");
      try {
        report(strings.stages.summaryPrep);
        await ensureIndexed(backendUrl, msg.repo, githubToken, report);
        report(strings.stages.summary);
        sendResponse(await backendClient.createSummary(backendUrl, msg.repo));
      } catch (err) {
        sendResponse({ ok: false, status: err.status, error: String(err.message || err) });
      }
    })();
    return true;
  }

  return false;
});
