// Tab Keeper — closes duplicate windows and duplicate tabs.
//
// Duplicate WINDOW: a window whose tab URLs are all already open (in the same
// order) in another window. Typical cause: Ctrl+Shift+T restoring the same
// window twice. The newer window is closed and the older one kept, but only
// once no new window has opened for 60 seconds (see QUIET_MS).
//
// Duplicate TAB: a newly opened tab whose URL is already open in another tab.
// The new tab is closed and the existing one is focused. A tab you navigate
// inside (with its own back history) is never closed automatically; the popup
// lists those duplicates and can close them on demand.

const DEFAULTS = {
  dedupeWindows: true,
  dedupeNewTabs: true,
  // Off by default: Gmail, claude.ai artifacts and many web apps keep the real
  // page in the #part, so ignoring it would treat different emails as duplicates.
  ignoreHash: false,       // treat page#a and page#b as the same page
  ignoreQuery: false,      // treat page?x=1 and page?x=2 as the same page
  closedCount: 0,
};

async function settings() {
  return { ...DEFAULTS, ...(await chrome.storage.local.get(Object.keys(DEFAULTS))) };
}

function tabUrl(tab) {
  return tab.pendingUrl || tab.url || "";
}

function normalize(url, s) {
  if (!url) return "";
  try {
    const u = new URL(url);
    if (s.ignoreHash) u.hash = "";
    if (s.ignoreQuery) u.search = "";
    let out = u.toString();
    if (out.endsWith("/") && u.pathname !== "/") out = out.slice(0, -1);
    return out;
  } catch {
    return url;
  }
}

// Pages that are legitimately open many times.
function ignorable(url) {
  return (
    !url ||
    url === "about:blank" ||
    url.startsWith("chrome://newtab") ||
    url.startsWith("chrome://new-tab-page") ||
    url.startsWith("chrome-search://")
  );
}

async function bumpCounter(n) {
  const { closedCount = 0 } = await chrome.storage.local.get("closedCount");
  await chrome.storage.local.set({ closedCount: closedCount + n });
}

// ---------- per-tab back/forward history (via native helper) ----------
//
// Extensions cannot see a tab's history. tabkeeper_history_host.py reads it from
// Chrome's own session file, matched by tab id + current URL. Returns
// Map(tabId -> [urls]) or null when the helper is not installed.

const HOST = "com.tabkeeper.history";

async function getHistories(tabs) {
  if (!tabs.length) return new Map();
  try {
    const r = await chrome.runtime.sendNativeMessage(HOST, {
      tabs: tabs.map((t) => ({ id: t.id, url: tabUrl(t) })),
    });
    if (!r || r.error) return null;
    return new Map(Object.entries(r.history).map(([k, v]) => [+k, v]));
  } catch {
    return null; // helper not installed / failed
  }
}

// Pages of `hist` that are not in `keptHist` (ignoring new-tab pages).
function ownPages(hist, keptHist) {
  const kept = new Set(keptHist);
  return hist.filter((u) => !ignorable(u) && !kept.has(u));
}

// ---------- duplicate windows ----------

// Closing a window puts it at the top of Chrome's Ctrl+Shift+T list. If we
// closed a duplicate while you were still pressing Ctrl+Shift+T, the next press
// would reopen that duplicate instead of the next older window. So we wait
// until no window has been opened for QUIET_MS before closing duplicates.
// An alarm is used because the service worker can sleep after ~30s.
const QUIET_MS = 60000;
const ALARM = "dedupeWindows";

async function scheduleWindowCheck() {
  await chrome.storage.session.set({ lastWindowOpened: Date.now() });
  await chrome.alarms.create(ALARM, { when: Date.now() + QUIET_MS });
}

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name !== ALARM) return;
  const { lastWindowOpened = 0 } = await chrome.storage.session.get("lastWindowOpened");
  const wait = lastWindowOpened + QUIET_MS - Date.now();
  if (wait > 1000) {
    await chrome.alarms.create(ALARM, { when: Date.now() + wait }); // not quiet yet
  } else {
    await closeDuplicateWindows();
  }
});

async function closeDuplicateWindows() {
  const s = await settings();
  if (!s.dedupeWindows) return 0;
  const { restoringUntil = 0 } = await chrome.storage.session.get("restoringUntil");
  if (Date.now() < restoringUntil) { await scheduleWindowCheck(); return 0; }
  const wins = await chrome.windows.getAll({ populate: true, windowTypes: ["normal"] });
  // Window ids increase over time, so lower id = older window = the one to keep.
  wins.sort((a, b) => a.id - b.id);
  const sigs = wins.map((w) => ({
    id: w.id,
    tabs: w.tabs.filter((t) => !ignorable(tabUrl(t))),
    urls: w.tabs.map((t) => normalize(tabUrl(t), s)).filter((u) => !ignorable(u)),
  }));
  const hist = await getHistories(wins.flatMap((w) => w.tabs));
  // With the helper: the newer window is only a duplicate if none of its tabs
  // has history pages the matching tab in the older window lacks.
  // Without it: same-tabs-same-order is enough (almost always a double restore).
  const historyCovered = (a, b) =>
    !hist ||
    b.tabs.every((bt, i) => {
      const bh = hist.get(bt.id), ah = hist.get(a.tabs[i].id);
      return bh && ah && ownPages(bh, ah).length === 0;
    });
  const toClose = new Set();
  for (let i = 0; i < sigs.length; i++) {
    const a = sigs[i];
    if (toClose.has(a.id) || a.urls.length === 0) continue;
    const aKey = a.urls.join("\n");
    for (let j = i + 1; j < sigs.length; j++) {
      const b = sigs[j];
      if (toClose.has(b.id) || b.urls.length === 0) continue;
      // Identical window (same tabs, same order) -> close the newer copy.
      if (b.urls.join("\n") === aKey && historyCovered(a, b)) toClose.add(b.id);
    }
  }
  for (const id of toClose) {
    try { await chrome.windows.remove(id); } catch {}
  }
  if (toClose.size) await bumpCounter(toClose.size);
  return toClose.size;
}

// ---------- duplicate tabs ----------

// Tabs created recently whose first real URL has not been checked yet.
const freshTabs = new Map(); // tabId -> createdAt
let restoreBurstUntil = 0;   // while a restore burst is happening, leave tabs alone

chrome.windows.onCreated.addListener(() => {
  restoreBurstUntil = Date.now() + 8000;
  scheduleWindowCheck();
});

chrome.tabs.onCreated.addListener((tab) => {
  // Only watch tabs YOU open: a blank new tab, or a link opened from another
  // tab. A tab restored with Ctrl+Shift+T arrives with its URL and no opener;
  // closing it would put it back on top of the Ctrl+Shift+T list.
  const openedByYou = tab.openerTabId !== undefined || ignorable(tabUrl(tab));
  if (!openedByYou) return;
  freshTabs.set(tab.id, Date.now());
  setTimeout(() => freshTabs.delete(tab.id), 60000);
});

chrome.tabs.onRemoved.addListener((tabId) => freshTabs.delete(tabId));

chrome.tabs.onUpdated.addListener(async (tabId, change, tab) => {
  if (!change.url && change.status !== "loading") return;
  if (!freshTabs.has(tabId)) return;
  const url = tabUrl(tab);
  if (ignorable(url)) return;          // still on the new-tab page: keep waiting
  freshTabs.delete(tabId);             // only the first real URL counts

  const s = await settings();
  if (!s.dedupeNewTabs || Date.now() < restoreBurstUntil || tab.incognito) return;

  const key = normalize(url, s);
  const all = await chrome.tabs.query({ windowType: "normal" });
  const existing = all.find(
    (t) => t.id !== tabId && t.incognito === tab.incognito && normalize(tabUrl(t), s) === key
  );
  if (!existing) return;
  try {
    await chrome.tabs.update(existing.id, { active: true });
    await chrome.windows.update(existing.windowId, { focused: true });
    await chrome.tabs.remove(tabId);
    await bumpCounter(1);
  } catch {}
});

// ---------- popup API ----------

// Groups tabs showing the same page. In each group the tab with the most
// history is kept; another copy is closable only if all of its back/forward
// pages are also in the kept tab's history. Copies with pages of their own,
// or whose history cannot be read, are left open and reported.
async function findDuplicateTabs() {
  const s = await settings();
  const all = (await chrome.tabs.query({ windowType: "normal" })).filter((t) => !ignorable(tabUrl(t)));
  const groups = new Map();
  for (const t of all) {
    const key = (t.incognito ? "i:" : "") + normalize(tabUrl(t), s);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(t);
  }
  const dupGroups = [...groups.values()].filter((g) => g.length > 1);
  const hist = await getHistories(dupGroups.flat());
  const closable = [], kept = [];
  for (const g of dupGroups) {
    const len = (t) => (hist?.get(t.id)?.length ?? -1);
    g.sort((a, b) => len(b) - len(a) || a.id - b.id); // most history, then oldest
    const keep = g[0];
    for (const t of g.slice(1)) {
      const item = { id: t.id, title: t.title, url: tabUrl(t), keep: keep.id };
      const th = hist?.get(t.id), kh = hist?.get(keep.id);
      if (!hist) kept.push({ ...item, reason: "history helper not installed" });
      else if (!th || !kh) kept.push({ ...item, reason: "history unknown" });
      else {
        const own = ownPages(th, kh);
        if (own.length) kept.push({ ...item, reason: "has its own history", own });
        else closable.push(item);
      }
    }
  }
  return { closable, kept, helper: !!hist };
}

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  handle(msg, reply).catch((e) => reply({ error: String(e?.message || e) }));
  return true; // async reply
});

async function handle(msg, reply) {
  {
    if (msg.type === "listDuplicates") {
      reply(await findDuplicateTabs());
    } else if (msg.type === "closeDuplicateTabs") {
      const ids = (await findDuplicateTabs()).closable.map((d) => d.id);
      if (ids.length) {
        await chrome.tabs.remove(ids);
        await bumpCounter(ids.length);
      }
      reply({ closed: ids.length });
    } else if (msg.type === "closeDuplicateWindows") {
      reply({ closed: await closeDuplicateWindows() });
    }
  }
}

// Startup: Chrome may have just restored windows (possibly twice).
chrome.runtime.onStartup.addListener(() => scheduleWindowCheck());
chrome.runtime.onInstalled.addListener(async (details) => {
  const cur = await chrome.storage.local.get(null);
  // v1.0/1.1 defaulted ignoreHash to true, which could close a Gmail tab as a
  // "duplicate" of another Gmail tab. Turn it off once when upgrading.
  if (details.reason === "update" && /^1\.[01]\./.test(details.previousVersion || "")) {
    cur.ignoreHash = false;
  }
  await chrome.storage.local.set({ ...DEFAULTS, ...cur });
});
