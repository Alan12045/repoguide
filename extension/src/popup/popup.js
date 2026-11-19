// Toolbar popup: shows backend status and lets the user change the backend URL.
(() => {
  const { strings, settings, backendClient } = RepoGuide;
  const $ = (id) => document.getElementById(id);
  const lookup = (path) => path.split(".").reduce((o, k) => o?.[k], strings);

  document.querySelectorAll("[data-text]").forEach((n) => (n.textContent = lookup(n.dataset.text)));

  async function refresh() {
    const { backendUrl } = await settings.get();
    $("url").value = backendUrl;
    $("chip").dataset.state = "loading";
    $("chip").textContent = strings.popup.checking;
    const res = await backendClient.health(backendUrl);
    $("chip").dataset.state = res.ok ? "ok" : "error";
    $("chip").textContent = res.ok ? strings.popup.online(res.ms) : strings.popup.offline;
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

  refresh();
})();
