// Toolbar popup: backend status and URL, plus the GitHub token for private repos.
// The token is write-only here: after saving it is never rendered back into the field.
(() => {
  const { strings, settings, backendClient } = RepoGuide;
  const $ = (id) => document.getElementById(id);
  const lookup = (path) => path.split(".").reduce((o, k) => o?.[k], strings);

  document.querySelectorAll("[data-text]").forEach((n) => (n.textContent = lookup(n.dataset.text)));
  $("token").placeholder = strings.popup.tokenPlaceholder;

  async function refresh() {
    const { backendUrl, githubToken } = await settings.get();
    $("url").value = backendUrl;

    $("chip").dataset.state = "loading";
    $("chip").textContent = strings.popup.checking;
    const res = await backendClient.health(backendUrl);
    $("chip").dataset.state = res.ok ? "ok" : "error";
    $("chip").textContent = res.ok ? strings.popup.online(res.ms) : strings.popup.offline;

    $("tchip").dataset.state = githubToken ? "ok" : "off";
    $("tchip").textContent = githubToken ? strings.popup.tokenSavedOn : strings.popup.tokenSavedOff;
    $("tclear").style.display = githubToken ? "" : "none";
  }

  $("save").addEventListener("click", async () => {
    try {
      await settings.setBackendUrl($("url").value);
    } catch {
      $("msg").textContent = strings.popup.invalidUrl;
      return;
    }
    $("msg").textContent = strings.popup.saved;
    refresh();
  });

  $("tsave").addEventListener("click", async () => {
    const token = $("token").value.trim();
    if (!token) {
      $("tmsg").textContent = strings.popup.tokenInvalid;
      return;
    }
    await settings.setGithubToken(token);
    $("token").value = "";
    $("tmsg").textContent = strings.popup.saved;
    refresh();
  });

  $("tclear").addEventListener("click", async () => {
    await settings.setGithubToken("");
    $("tmsg").textContent = strings.popup.tokenCleared;
    refresh();
  });

  refresh();
})();
