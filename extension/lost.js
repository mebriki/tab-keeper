// Asks the history helper which pages from the backup snapshots are no longer
// open in this profile (not even in a tab's back/forward history).

const $ = (id) => document.getElementById(id);
let report = null;

async function run() {
  $("msg").textContent = "Checking snapshots…";
  $("list").innerHTML = "";
  let email = "";
  try {
    email = (await chrome.identity.getProfileUserInfo({ accountStatus: "ANY" })).email || "";
  } catch {}
  // Tab ids let the helper find this profile if it has no signed-in email.
  const tabs = (await chrome.tabs.query({})).map((t) => ({ id: t.id, url: t.pendingUrl || t.url }));
  const days = $("days").value ? +$("days").value : null;
  try {
    report = await chrome.runtime.sendNativeMessage("com.tabkeeper.history", { action: "lost", email, tabs, days });
  } catch (e) {
    $("msg").textContent = "The history helper isn't available (" + e.message + "). Run ~/chrome-tab-keeper/install.sh, then reload the extension.";
    return;
  }
  if (!report || report.error) {
    $("msg").textContent = "Error: " + (report?.error || "no answer from the helper");
    return;
  }
  $("who").textContent =
    `${report.profile_name}${report.profile_email ? " <" + report.profile_email + ">" : ""} (${report.profile}) · ` +
    `open now: ${report.now.windows} windows, ${report.now.tabs} tabs · compared with ${report.snapshots} snapshots`;
  render();
}

function render() {
  const showMinor = $("minor").checked;
  const pages = report.pages.filter((p) => showMinor || !p.minor);
  const hidden = report.pages.length - pages.length;
  $("msg").textContent = pages.length
    ? `${pages.length} lost page(s)` + (hidden ? `, plus ${hidden} logins/searches hidden` : "") +
      (report.truncated ? " (list cut short, choose a shorter period)" : "") + "."
    : "Nothing lost in this period" + (hidden ? ` (${hidden} logins/searches hidden)` : "") + ".";
  const list = $("list");
  list.innerHTML = "";
  for (const p of pages) {
    const div = document.createElement("div");
    div.className = "page card" + (p.minor ? " minor" : "");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.className = "pick";
    cb.value = p.url;
    cb.onchange = count;
    cb.setAttribute("aria-label", "Select " + (p.title || p.url));
    const a = document.createElement("a");
    a.href = p.url;
    a.target = "_blank";
    a.textContent = p.title || p.url;
    const head = document.createElement("div");
    head.className = "title-row";
    head.append(cb, a, tag("last seen " + p.last_seen.replace("_", " ").replace(/-(\d\d)-(\d\d)$/, ":$1")));
    if (p.minor) head.append(tag("login/search", "minor"));
    div.append(head);
    const url = document.createElement("div");
    url.className = "url";
    url.textContent = p.url;
    div.append(url);
    // The tab it was in, so you can see what led to it.
    const d = document.createElement("details");
    const s = document.createElement("summary");
    s.textContent = `In a tab showing “${(p.tab.title || "").slice(0, 70)}” (${p.tab.history.length} pages of history)`;
    d.append(s);
    const lostSet = new Set(report.pages.map((x) => x.url));
    p.tab.history.forEach((h, i) => {
      const row = document.createElement("div");
      row.className = "h" + (i === p.tab.current_index ? " cur" : lostSet.has(h.url) ? " gone" : "") +
        (h.url === p.url ? " this" : "");
      const l = document.createElement("a");
      l.href = h.url;
      l.target = "_blank";
      l.textContent = `${i + 1}. ${h.title || h.url}`;
      l.title = h.url;
      row.append(l);
      if (h.url === p.url) row.append(" ◀");
      d.append(row);
    });
    div.append(d);
    list.append(div);
  }
  count();
}

function tag(text, cls = "") {
  const s = document.createElement("span");
  s.className = "tag " + cls;
  s.textContent = text;
  return s;
}

function count() {
  const n = document.querySelectorAll("input.pick:checked").length;
  $("count").textContent = n ? `${n} selected` : "";
}

async function openSelected() {
  const urls = [...document.querySelectorAll("input.pick:checked")].map((c) => c.value);
  if (!urls.length) return alert("Select some pages first.");
  if (urls.length > 30 && !confirm(`Open ${urls.length} tabs?`)) return;
  // Keep the duplicate closer from touching these while they open.
  await chrome.storage.session.set({ restoringUntil: Date.now() + 120000 });
  await chrome.windows.create({ url: urls });
}

$("run").onclick = run;
$("days").onchange = run;
$("minor").onchange = () => report && render();
$("all").onclick = () => { document.querySelectorAll("input.pick").forEach((c) => (c.checked = true)); count(); };
$("none").onclick = () => { document.querySelectorAll("input.pick").forEach((c) => (c.checked = false)); count(); };
$("open").onclick = openSelected;
run();
