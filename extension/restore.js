// Restore windows/tabs from a chrome_session_backup.py snapshot (.json.gz).
// Each restored window opens as a new window. Back/forward history cannot be
// put back into a tab by an extension, so it is shown here as links instead.

const $ = (id) => document.getElementById(id);
let snap = null;       // parsed snapshot
let openNow = new Set(); // URLs open right now in this profile

async function readFile(file) {
  let stream = file.stream();
  if (file.name.endsWith(".gz")) stream = stream.pipeThrough(new DecompressionStream("gzip"));
  return JSON.parse(await new Response(stream).text());
}

async function load(file) {
  try {
    snap = await readFile(file);
  } catch (e) {
    alert("Could not read this file: " + e.message);
    return;
  }
  if (!snap.profiles) snap = { taken: file.name, profiles: [snap] }; // single-profile json
  const tabs = await chrome.tabs.query({});
  openNow = new Set(tabs.map((t) => t.pendingUrl || t.url));

  // Pick the profile this browser window belongs to, by account email.
  let myEmail = "";
  try {
    myEmail = (await chrome.identity.getProfileUserInfo({ accountStatus: "ANY" })).email || "";
  } catch {}
  const sel = $("profile");
  sel.innerHTML = "";
  let best = 0, bestScore = -1;
  snap.profiles.forEach((p, i) => {
    const o = document.createElement("option");
    o.value = i;
    o.textContent = `${p.profile_name}${p.profile_email ? " <" + p.profile_email + ">" : ""} — ${p.profile_dir} (${p.windows.length} windows)`;
    sel.appendChild(o);
    // email match wins; otherwise the profile sharing the most open URLs
    const score = p.profile_email && p.profile_email === myEmail
      ? 1e9
      : p.windows.reduce((n, w) => n + w.tabs.filter((t) => openNow.has(t.url)).length, 0);
    if (score > bestScore) { bestScore = score; best = i; }
  });
  sel.value = best;
  $("who").textContent = `Snapshot ${snap.taken}` + (myEmail ? ` · this Chrome profile: ${myEmail}` : "");
  $("main").hidden = false;
  render();
}

function render() {
  const p = snap.profiles[$("profile").value];
  const onlyMissing = $("onlyMissing").checked;
  const box = $("wins");
  box.innerHTML = "";
  p.windows.forEach((w, wi) => {
    const missing = w.tabs.filter((t) => !openNow.has(t.url)).length;
    const d = document.createElement("details");
    d.className = "win card" + (missing === 0 ? " allopen" : "");
    d.open = missing > 0 && missing <= 30;
    const s = document.createElement("summary");
    const wcb = document.createElement("input");
    wcb.type = "checkbox";
    wcb.setAttribute("aria-label", `Select all tabs in window ${wi + 1}`);
    wcb.onclick = (e) => {
      e.stopPropagation();
      d.querySelectorAll("input.t").forEach((c) => (c.checked = wcb.checked));
      updateSummary();
    };
    s.append(wcb, ` Window ${wi + 1} — ${w.tabs.length} tabs`,
      tag(missing ? `${missing} not open now` : "all open now", missing ? "missing" : ""),
      ` ${w.title || w.tabs[0]?.title || ""}`.slice(0, 90));
    d.appendChild(s);
    w.tabs.forEach((t, ti) => {
      const isOpen = openNow.has(t.url);
      if (onlyMissing && isOpen) return;
      const row = document.createElement("div");
      row.className = "tab" + (isOpen ? " open" : "");
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.className = "t";
      cb.dataset.w = wi;
      cb.dataset.t = ti;
      cb.onchange = updateSummary;
      cb.setAttribute("aria-label", "Select " + (t.title || t.url));
      const a = document.createElement("a");
      a.href = t.url;
      a.target = "_blank";
      a.textContent = t.title || t.url;
      a.title = t.url;
      row.append(cb, " ", a);
      if (t.pinned) row.append(tag("pinned"));
      if (isOpen) row.append(tag("open now"));
      d.appendChild(row);
      if (t.history && t.history.length > 1) {
        const h = document.createElement("div");
        h.className = "hist";
        h.textContent = "history: ";
        t.history.filter((_, i) => i !== t.current_index).forEach((x, n) => {
          const l = document.createElement("a");
          l.href = x.url;
          l.target = "_blank";
          l.textContent = (x.title || x.url).slice(0, 40);
          l.title = x.url;
          if (n) h.append(" · ");
          h.append(l);
        });
        d.appendChild(h);
      }
    });
    box.appendChild(d);
  });
  updateSummary();
}

function tag(text, cls = "") {
  const s = document.createElement("span");
  s.className = "tag " + cls;
  s.textContent = text;
  return s;
}

function selected() {
  const p = snap.profiles[$("profile").value];
  const byWin = new Map();
  document.querySelectorAll("input.t:checked").forEach((c) => {
    const w = +c.dataset.w;
    if (!byWin.has(w)) byWin.set(w, []);
    byWin.get(w).push(p.windows[w].tabs[+c.dataset.t]);
  });
  return [...byWin.values()];
}

function updateSummary() {
  const wins = selected();
  const n = wins.reduce((a, w) => a + w.length, 0);
  $("summary").textContent = n ? `${n} tabs in ${wins.length} windows selected` : "";
}

function waitForUrl(tabId, ms = 8000) {
  return new Promise((resolve) => {
    const done = () => { chrome.tabs.onUpdated.removeListener(fn); clearTimeout(timer); resolve(); };
    const fn = (id, ch) => { if (id === tabId && (ch.url || ch.status === "complete")) done(); };
    const timer = setTimeout(done, ms);
    chrome.tabs.onUpdated.addListener(fn);
  });
}

async function restore() {
  const wins = selected();
  const n = wins.reduce((a, w) => a + w.length, 0);
  if (!n) return alert("Select some tabs or windows first.");
  if (n > 40 && !confirm(`Open ${n} tabs in ${wins.length} windows?`)) return;
  const lazy = $("lazy").checked;
  const log = $("log");
  $("restore").disabled = true;
  // Tell the duplicate closer to leave these alone while we restore.
  await chrome.storage.session.set({ restoringUntil: Date.now() + 120000 });
  for (const tabs of wins) {
    const win = await chrome.windows.create({ url: tabs[0].url, focused: false });
    const first = win.tabs[0];
    if (tabs[0].pinned) await chrome.tabs.update(first.id, { pinned: true });
    for (const t of tabs.slice(1)) {
      const nt = await chrome.tabs.create({ windowId: win.id, url: t.url, active: false, pinned: !!t.pinned });
      if (lazy) {
        await waitForUrl(nt.id);
        try { await chrome.tabs.discard(nt.id); } catch {}
      }
    }
    log.textContent += `Restored a window with ${tabs.length} tabs: ${tabs[0].title || tabs[0].url}\n`;
  }
  $("restore").disabled = false;
  const all = await chrome.tabs.query({});
  openNow = new Set(all.map((t) => t.pendingUrl || t.url));
  render();
}

$("file").onchange = (e) => e.target.files[0] && load(e.target.files[0]);
const drop = $("drop");
drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = (e) => {
  e.preventDefault();
  drop.classList.remove("over");
  e.dataTransfer.files[0] && load(e.dataTransfer.files[0]);
};
$("profile").onchange = render;
$("onlyMissing").onchange = render;
$("selNone").onclick = () => { document.querySelectorAll("input[type=checkbox].t").forEach((c) => (c.checked = false)); updateSummary(); };
$("selMissing").onclick = () => {
  document.querySelectorAll("input.t").forEach((c) => {
    const t = snap.profiles[$("profile").value].windows[+c.dataset.w].tabs[+c.dataset.t];
    c.checked = !openNow.has(t.url);
  });
  updateSummary();
};
$("restore").onclick = restore;
