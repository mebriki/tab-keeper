const KEYS = ["dedupeWindows", "dedupeNewTabs", "ignoreHash", "ignoreQuery"];
const $ = (id) => document.getElementById(id);

async function refresh() {
  const s = await chrome.storage.local.get([...KEYS, "closedCount"]);
  KEYS.forEach((k) => ($(k).checked = !!s[k]));
  $("count").textContent = `Closed so far: ${s.closedCount || 0} duplicates`;
  let r;
  try {
    r = await chrome.runtime.sendMessage({ type: "listDuplicates" });
  } catch (e) {
    r = { error: e.message };
  }
  if (!r || r.error || !Array.isArray(r.closable)) {
    $("closeTabs").disabled = true;
    $("list").textContent = "Could not check duplicates" + (r?.error ? `: ${r.error}` : "") +
      ". Reload the extension in chrome://extensions and try again.";
    return;
  }
  $("closeTabs").textContent = `Close duplicate tabs now (${r.closable.length})`;
  $("closeTabs").disabled = r.closable.length === 0;
  $("list").innerHTML = "";
  const head = (text) => {
    const h = document.createElement("b");
    h.className = "group";
    h.textContent = text;
    $("list").appendChild(h);
  };
  const row = (t, note) => {
    const d = document.createElement("button");
    d.type = "button";
    d.className = "item";
    d.textContent = (t.title || t.url) + (note ? ` — ${note}` : "");
    d.title = "Go to this tab\n" + t.url + (t.own ? "\n\nPages only this tab has:\n" + t.own.join("\n") : "");
    d.onclick = async () => {
      const tab = await chrome.tabs.update(t.id, { active: true });
      chrome.windows.update(tab.windowId, { focused: true });
    };
    $("list").appendChild(d);
  };
  if (!r.helper) head("History helper not installed: run install.sh. Nothing will be closed until then.");
  if (r.closable.length) head("Will close (same history as the copy kept):");
  r.closable.forEach((t) => row(t));
  if (r.kept.length) head("Kept (closing could lose back/forward pages):");
  r.kept.forEach((t) => row(t, t.own ? `${t.own.length} page(s) of its own` : t.reason));
}

KEYS.forEach((k) =>
  $(k).addEventListener("change", (e) => chrome.storage.local.set({ [k]: e.target.checked }).then(refresh))
);
$("closeTabs").onclick = async () => {
  const r = await chrome.runtime.sendMessage({ type: "closeDuplicateTabs" });
  $("status").textContent = r?.error
    ? `Error: ${r.error}`
    : `Closed ${r.closed} duplicate tab(s). Copies with history of their own were kept.`;
  refresh();
};
$("closeWins").onclick = async () => {
  const r = await chrome.runtime.sendMessage({ type: "closeDuplicateWindows" });
  $("status").textContent = r?.error ? `Error: ${r.error}` : `Closed ${r.closed} duplicate window(s).`;
  refresh();
};
$("restore").onclick = () => chrome.tabs.create({ url: chrome.runtime.getURL("restore.html") });
$("lost").onclick = () => chrome.tabs.create({ url: chrome.runtime.getURL("lost.html") });
refresh();
