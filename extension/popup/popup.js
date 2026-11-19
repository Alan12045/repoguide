const $ = (id) => document.getElementById(id);
async function refresh() {
  const { backendUrl } = await getSettings();
  $("url").value = backendUrl;
  const chip = $("chip");
  chip.dataset.state = "loading"; chip.textContent = "Checking";
  const res = await checkBackend(backendUrl);
  chip.dataset.state = res.ok ? "ok" : "error";
  chip.textContent = res.ok ? `Online · ${res.ms} ms` : "Offline";
}
$("save").addEventListener("click", async () => {
  const value = $("url").value.trim().replace(/\/$/, "");
  try { new URL(value); } catch { $("msg").textContent = "Enter a valid URL"; return; }
  await chrome.storage.sync.set({ backendUrl: value });
  $("msg").textContent = "Saved";
  refresh();
});
refresh();
