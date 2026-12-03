#!/usr/bin/env python3
"""
chrome_session_backup.py — snapshot every Chrome window / tab / per-tab
back-forward history from Chrome's own session files (SNSS format), so
nothing is lost when Chrome crashes, the system reboots, or a restore goes
wrong.

Reads  : ~/.config/google-chrome/<profile>/Sessions/Session_*   (read-only)
Writes : ~/ChromeSessionBackups/latest.html   clickable view of the newest snapshot
         ~/ChromeSessionBackups/snapshots/<YYYY-MM-DD_HH-MM-SS>.json.gz
             full data: profiles -> windows -> tabs -> back/forward history
         Keeps every snapshot for 3 days, then one per day up to --keep-days.

A new snapshot is written only when something changed since the last one.

Usage:
  chrome_session_backup.py                 # take a snapshot now
  chrome_session_backup.py --keep-days 60  # prune snapshots older than N days
  chrome_session_backup.py --list          # list saved snapshots
  chrome_session_backup.py --lost you@gmail.com   # pages you no longer have open
  chrome_session_backup.py --html SNAP.json.gz out.html   # view an old snapshot
  chrome_session_backup.py --file PATH     # dump one session file to stdout
"""
import argparse
import datetime as dt
import glob
import gzip
import hashlib
import html
import json
import os
import shutil
import struct
import sys

# Chromium-based browsers whose session files are read: (label, user-data folder).
if sys.platform == "darwin":
    _base = os.path.expanduser("~/Library/Application Support")
    BROWSERS = [
        ("google-chrome", os.path.join(_base, "Google/Chrome")),
        ("chromium", os.path.join(_base, "Chromium")),
        ("brave", os.path.join(_base, "BraveSoftware/Brave-Browser")),
        ("edge", os.path.join(_base, "Microsoft Edge")),
    ]
else:
    _base = os.path.expanduser("~/.config")
    BROWSERS = [
        ("google-chrome", os.path.join(_base, "google-chrome")),
        ("chromium", os.path.join(_base, "chromium")),
        ("brave", os.path.join(_base, "BraveSoftware/Brave-Browser")),
        ("edge", os.path.join(_base, "microsoft-edge")),
    ]
CHROME_DIRS = [d for _, d in BROWSERS]
BROWSER_LABEL = {d: label for label, d in BROWSERS}
BACKUP_ROOT = os.path.expanduser(os.environ.get("TABKEEPER_BACKUP_DIR", "~/ChromeSessionBackups"))

# Command ids from chromium components/sessions/core/session_service_commands.cc
CMD_SET_TAB_WINDOW = 0
CMD_SET_TAB_INDEX_IN_WINDOW = 2
CMD_PRUNED_FROM_BACK_OLD = 5
CMD_UPDATE_TAB_NAVIGATION = 6
CMD_SET_SELECTED_NAV_INDEX = 7
CMD_SET_SELECTED_TAB_IN_INDEX = 8
CMD_PRUNED_FROM_FRONT_OLD = 11
CMD_SET_PINNED = 12
CMD_TAB_CLOSED = 16
CMD_WINDOW_CLOSED = 17
CMD_LAST_ACTIVE_TIME = 21
CMD_NAV_PATH_PRUNED = 24
CMD_SET_TAB_GROUP = 25
CMD_SET_TAB_GROUP_METADATA2 = 27
CMD_SET_WINDOW_USER_TITLE = 31


class Pickle:
    """Minimal reader for base::Pickle payloads (4-byte aligned fields)."""

    def __init__(self, data):
        self.d = data
        self.size = struct.unpack_from("<I", data, 0)[0]
        self.p = 4

    def _align(self):
        self.p = (self.p + 3) & ~3

    def int(self):
        v = struct.unpack_from("<i", self.d, self.p)[0]
        self.p += 4
        return v

    def int64(self):
        v = struct.unpack_from("<q", self.d, self.p)[0]
        self.p += 8
        return v

    def string(self):
        n = self.int()
        s = self.d[self.p:self.p + n]
        self.p += n
        self._align()
        return s.decode("utf-8", "replace")

    def string16(self):
        n = self.int()
        s = self.d[self.p:self.p + 2 * n]
        self.p += 2 * n
        self._align()
        return s.decode("utf-16-le", "replace")


def read_commands(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"SNSS":
        raise ValueError(f"{path}: not an SNSS file")
    p = 8
    while p + 2 <= len(data):
        size = struct.unpack_from("<H", data, p)[0]
        p += 2
        if size == 0 or p + size > len(data):
            break  # truncated tail (Chrome was killed mid-write)
        yield data[p], data[p + 1:p + size]
        p += size


def parse_session(path):
    tabs = {}     # tab_id -> dict
    windows = {}  # window_id -> dict
    groups = {}   # group token -> title

    def tab(tid):
        return tabs.setdefault(tid, {"id": tid, "window": None, "index": 0,
                                     "nav": {}, "selected": 0, "pinned": False,
                                     "group": None, "last_active": 0})

    def win(wid):
        return windows.setdefault(wid, {"id": wid, "selected": 0, "title": ""})

    for cid, pl in read_commands(path):
        try:
            if cid == CMD_SET_TAB_WINDOW:
                wid, tid = struct.unpack_from("<ii", pl)
                tab(tid)["window"] = wid
                win(wid)
            elif cid == CMD_SET_TAB_INDEX_IN_WINDOW:
                tid, idx = struct.unpack_from("<ii", pl)
                tab(tid)["index"] = idx
            elif cid == CMD_UPDATE_TAB_NAVIGATION:
                r = Pickle(pl)
                tid, idx = r.int(), r.int()
                url, title = r.string(), r.string16()
                tab(tid)["nav"][idx] = {"url": url, "title": title}
            elif cid == CMD_SET_SELECTED_NAV_INDEX:
                tid, idx = struct.unpack_from("<ii", pl)
                tab(tid)["selected"] = idx
            elif cid == CMD_SET_SELECTED_TAB_IN_INDEX:
                wid, idx = struct.unpack_from("<ii", pl)
                win(wid)["selected"] = idx
            elif cid == CMD_SET_PINNED:
                tid, pinned = struct.unpack_from("<ib", pl)
                tab(tid)["pinned"] = bool(pinned)
            elif cid == CMD_TAB_CLOSED:
                tabs.pop(struct.unpack_from("<i", pl)[0], None)
            elif cid == CMD_WINDOW_CLOSED:
                windows.pop(struct.unpack_from("<i", pl)[0], None)
            elif cid == CMD_LAST_ACTIVE_TIME:
                tid, t = struct.unpack_from("<iq", pl, 0) if len(pl) == 12 \
                    else (struct.unpack_from("<i", pl)[0], struct.unpack_from("<q", pl, 8)[0])
                tab(tid)["last_active"] = t
            elif cid == CMD_NAV_PATH_PRUNED:
                tid, idx, count = struct.unpack_from("<iii", pl)
                t = tab(tid)
                old = t["nav"]
                new = {}
                for k, v in old.items():
                    if k < idx:
                        new[k] = v
                    elif k >= idx + count:
                        new[k - count] = v
                t["nav"] = new
                if t["selected"] >= idx + count:
                    t["selected"] -= count
            elif cid == CMD_PRUNED_FROM_BACK_OLD:
                tid, idx = struct.unpack_from("<ii", pl)
                t = tab(tid)
                t["nav"] = {k: v for k, v in t["nav"].items() if k < idx}
            elif cid == CMD_PRUNED_FROM_FRONT_OLD:
                tid, count = struct.unpack_from("<ii", pl)
                t = tab(tid)
                t["nav"] = {k - count: v for k, v in t["nav"].items() if k >= count}
                t["selected"] = max(0, t["selected"] - count)
            elif cid == CMD_SET_TAB_GROUP:
                # tab_id, padding, token (2 x uint64), has_group
                tid = struct.unpack_from("<i", pl)[0]
                hi, lo = struct.unpack_from("<QQ", pl, 8)
                has = pl[24] if len(pl) > 24 else 1
                tab(tid)["group"] = f"{hi:x}{lo:x}" if has else None
            elif cid == CMD_SET_TAB_GROUP_METADATA2:
                r = Pickle(pl)
                hi, lo = r.int64() & 0xFFFFFFFFFFFFFFFF, r.int64() & 0xFFFFFFFFFFFFFFFF
                groups[f"{hi:x}{lo:x}"] = r.string16()
            elif cid == CMD_SET_WINDOW_USER_TITLE:
                r = Pickle(pl)
                wid = r.int()
                win(wid)["title"] = r.string()
        except (struct.error, IndexError, UnicodeDecodeError):
            continue  # skip a malformed command, keep the rest

    out = []
    for wid, w in windows.items():
        wtabs = sorted((t for t in tabs.values() if t["window"] == wid and t["nav"]),
                       key=lambda t: t["index"])
        if not wtabs:
            continue
        tlist = []
        for t in wtabs:
            hist = [t["nav"][k] for k in sorted(t["nav"])]
            sel_keys = sorted(t["nav"])
            cur = sel_keys.index(t["selected"]) if t["selected"] in t["nav"] else len(hist) - 1
            tlist.append({
                "id": t["id"],  # same id the Chrome extensions API uses (this browser run only)
                "url": hist[cur]["url"],
                "title": hist[cur]["title"],
                "pinned": t["pinned"],
                "group": groups.get(t["group"], t["group"]) if t["group"] else None,
                "current_index": cur,
                "history": hist,
            })
        out.append({"id": wid, "title": w["title"], "tabs": tlist})
    return out


def profile_names(chrome_dir):
    try:
        with open(os.path.join(chrome_dir, "Local State")) as f:
            cache = json.load(f)["profile"]["info_cache"]
        return {k: (v.get("name", k), v.get("user_name", "")) for k, v in cache.items()}
    except Exception:
        return {}


def newest_session_file(profile_dir):
    files = glob.glob(os.path.join(profile_dir, "Sessions", "Session_*"))
    files = [f for f in files if os.path.getsize(f) > 8]
    return max(files, key=os.path.getmtime) if files else None


def collect():
    result = []
    for cdir in CHROME_DIRS:
        if not os.path.isdir(cdir):
            continue
        names = profile_names(cdir)
        browser = BROWSER_LABEL.get(cdir, os.path.basename(cdir))
        for pdir in sorted(glob.glob(os.path.join(cdir, "*"))):
            sf = newest_session_file(pdir)
            if not sf:
                continue
            pid = os.path.basename(pdir)
            try:
                wins = parse_session(sf)
            except Exception as e:
                print(f"warn: {sf}: {e}", file=sys.stderr)
                continue
            if wins:
                result.append({
                    "browser": browser,
                    "profile_dir": pid,
                    "profile_name": names.get(pid, (pid, ""))[0],
                    "profile_email": names.get(pid, (pid, ""))[1],
                    "source_file": sf,
                    "source_mtime": dt.datetime.fromtimestamp(os.path.getmtime(sf)).isoformat(timespec="seconds"),
                    "windows": wins,
                })
    return result


def render_html(profiles, stamp):
    e = html.escape
    n_win = sum(len(p["windows"]) for p in profiles)
    n_tab = sum(len(w["tabs"]) for p in profiles for w in p["windows"])
    parts = [f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tab Keeper · sessions {e(stamp)}</title>
<style>
:root{{--deep:#123B37;--tab-light:#99E2D8;--amber:#F59E0B;--bg:#F4FAF9;--surface:#FFFFFF;--surface-2:#E8F5F3;
--border:#CFE6E2;--text:#123B37;--muted:#4E6B67;--primary:#0F766E;--on-primary:#FFFFFF;color-scheme:light}}
@media (prefers-color-scheme:dark){{:root{{--bg:#0C1A18;--surface:#13272A;--surface-2:#183330;--border:#24443F;
--text:#E3F2EF;--muted:#9DBBB6;--primary:#2DD4BF;--on-primary:#062B27;color-scheme:dark}}}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,Ubuntu,sans-serif}}
a{{color:var(--primary);text-decoration:none}} a:hover{{text-decoration:underline}}
header{{background:var(--deep);color:#fff}}
header .inner{{max-width:1100px;margin:0 auto;padding:18px 20px;display:flex;gap:14px;align-items:center}}
header h1{{margin:0;font-size:20px}} header p{{margin:2px 0 0;color:var(--tab-light);font-size:13px}}
.wrap{{max-width:1100px;margin:0 auto;padding:12px 20px 40px}}
.search{{position:sticky;top:0;z-index:2;background:var(--bg);padding:12px 0}}
input#q{{width:100%;padding:9px 12px;font:inherit;color:var(--text);background:var(--surface);border:1px solid var(--border);border-radius:10px}}
input#q:focus-visible,button:focus-visible{{outline:2px solid var(--amber);outline-offset:2px}}
h2{{font-size:16px;margin:28px 0 8px;display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}}
h2 small{{color:var(--muted);font-weight:400;font-size:12px}}
details.win{{margin:8px 0;background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:8px 14px}}
summary{{cursor:pointer;font-weight:600;display:flex;align-items:center;gap:10px;flex-wrap:wrap}}
ol{{margin:6px 0 8px;padding-left:22px}} li.tab{{margin:6px 0}}
.url{{color:var(--muted);font-size:12px;word-break:break-all}}
.hist{{font-size:12px;margin:4px 0 0 4px}}
.hist div{{padding:1px 0 1px 10px;border-left:2px solid var(--border)}}
.hist div a{{color:var(--muted)}}
.hist .cur{{border-left-color:var(--amber)}} .hist .cur a{{color:var(--text);font-weight:700}}
.tag{{display:inline-block;font-size:11px;font-weight:600;padding:0 7px;border-radius:999px;background:var(--surface-2);color:var(--muted);margin-left:6px}}
button{{font:inherit;font-size:12px;font-weight:600;padding:4px 12px;border-radius:8px;cursor:pointer;
background:var(--primary);color:var(--on-primary);border:1px solid var(--primary)}}
</style></head><body>
<header><div class="inner">
<svg width="40" height="40" viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="14" fill="#0D9488"/><rect x="16" y="11" width="40" height="31" rx="5" fill="#99E2D8"/><rect x="8" y="16" width="19" height="10" rx="3" fill="#fff"/><rect x="8" y="22" width="44" height="32" rx="5" fill="#fff"/><path d="M18 38 H42" stroke="#123B37" stroke-width="4" stroke-linecap="round"/><circle cx="18" cy="38" r="4.8" fill="#123B37"/><circle cx="29.5" cy="38" r="4.8" fill="#123B37"/><circle cx="42" cy="38" r="6.2" fill="#F59E0B"/></svg>
<div><h1>Tab Keeper · {e(stamp.replace("_", " "))}</h1>
<p>{len(profiles)} profiles · {n_win} windows · {n_tab} tabs. The lines under a tab are its back/forward history; the amber one is the page it was showing.</p></div>
</div></header>
<div class="wrap">
<div class="search"><input id="q" placeholder="Filter by title or URL…" aria-label="Filter by title or URL"></div>
"""]
    for p in profiles:
        email = f" &lt;{e(p['profile_email'])}&gt;" if p.get("profile_email") else ""
        parts.append(f"<h2>{e(p['profile_name'])}{email} <small>({e(p['browser'])}/{e(p['profile_dir'])}, "
                     f"{len(p['windows'])} windows)</small></h2>")
        for wi, w in enumerate(p["windows"], 1):
            urls = json.dumps([t["url"] for t in w["tabs"]])
            label = w["title"] or (w["tabs"][0]["title"] if w["tabs"] else "")
            parts.append(f"<details class='win'><summary>Window {wi} — {len(w['tabs'])} tabs — {e(label[:80])}"
                         f"<button onclick='openAll({e(urls)})'>Open all tabs</button></summary><ol>")
            for t in w["tabs"]:
                parts.append(f"<li class='tab'><a href='{e(t['url'])}' target='_blank'>{e(t['title'] or t['url'])}</a>"
                             f"{'<span class=tag>pinned</span>' if t['pinned'] else ''}{'<span class=tag>'+e(t['group'])+'</span>' if t['group'] else ''}"
                             f"<div class='url'>{e(t['url'])}</div>")
                if len(t["history"]) > 1:
                    parts.append("<div class='hist'>")
                    for hi, h in enumerate(t["history"]):
                        cls = " class='cur'" if hi == t["current_index"] else ""
                        parts.append(f"<div{cls}>{hi + 1}. <a href='{e(h['url'])}' target='_blank'>"
                                     f"{e(h['title'] or h['url'])}</a></div>")
                    parts.append("</div>")
                parts.append("</li>")
            parts.append("</ol></details>")
    parts.append("""</div><script>
function openAll(u){ if(u.length>15&&!confirm('Open '+u.length+' tabs?'))return; u.forEach(x=>window.open(x,'_blank')); }
document.getElementById('q').addEventListener('input',ev=>{
  const q=ev.target.value.toLowerCase();
  document.querySelectorAll('li.tab').forEach(li=>{li.style.display=!q||li.textContent.toLowerCase().includes(q)?'':'none'});
  document.querySelectorAll('details.win').forEach(d=>{ if(q) d.open=true; });
});
</script></body></html>""")
    return "".join(parts)


def fingerprint(profiles):
    slim = [[p["profile_dir"], [[[h["url"] for h in t["history"]] for t in w["tabs"]] for w in p["windows"]]]
            for p in profiles]
    return hashlib.sha256(json.dumps(slim, sort_keys=True).encode()).hexdigest()


def snapshot(keep_days):
    profiles = collect()
    if not profiles:
        print("No open Chrome sessions found.")
        return
    os.makedirs(BACKUP_ROOT, exist_ok=True)
    os.chmod(BACKUP_ROOT, 0o700)  # browsing history: readable by you only
    os.umask(0o077)
    fp = fingerprint(profiles)
    fp_file = os.path.join(BACKUP_ROOT, ".last_fingerprint")
    tmp = os.path.join(BACKUP_ROOT, ".latest.html.tmp")
    with open(tmp, "w") as f:
        f.write(render_html(profiles, dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")))
    os.replace(tmp, os.path.join(BACKUP_ROOT, "latest.html"))
    if os.path.exists(fp_file) and open(fp_file).read().strip() == fp:
        print("No changes since last snapshot.")
    else:
        stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        snap = os.path.join(BACKUP_ROOT, "snapshots", stamp + ".json.gz")
        os.makedirs(os.path.dirname(snap), exist_ok=True)
        with gzip.open(snap, "wt", encoding="utf-8") as f:
            json.dump({"taken": stamp, "profiles": profiles}, f, ensure_ascii=False)
        with open(fp_file, "w") as f:
            f.write(fp)
        n_tab = sum(len(w["tabs"]) for p in profiles for w in p["windows"])
        print(f"Snapshot saved: {snap} ({n_tab} tabs)")
    prune(keep_days)


def prune(keep_days, keep_all_days=3):
    """Keep every snapshot from the last few days, then one per day, then delete."""
    sdir = os.path.join(BACKUP_ROOT, "snapshots")
    if not os.path.isdir(sdir):
        return
    now = dt.datetime.now()
    seen_days = set()
    for name in sorted(os.listdir(sdir), reverse=True):  # newest first
        try:
            t = dt.datetime.strptime(name[:19], "%Y-%m-%d_%H-%M-%S")
        except ValueError:
            continue
        age = now - t
        day = name[:10]
        if age <= dt.timedelta(days=keep_all_days):
            seen_days.add(day)
            continue
        if (keep_days and age > dt.timedelta(days=keep_days)) or day in seen_days:
            os.remove(os.path.join(sdir, name))
        else:
            seen_days.add(day)  # newest snapshot of that day survives


def to_html(snapshot_path, out_path):
    with gzip.open(snapshot_path, "rt", encoding="utf-8") as f:
        d = json.load(f)
    with open(out_path, "w") as f:
        f.write(render_html(d["profiles"], d["taken"]))
    print(f"Wrote {out_path}")


# ---------- lost pages: in a snapshot, but in no open tab's history now ----------

MINOR_HINTS = ("accounts.google.com", "/signin", "/sign-in", "/login", "login.", "/oauth",
               "callback", "challenge_redirect", "google.com/search", "/sso", "auth.")


def is_minor(url, title=""):
    """Logins, redirects and searches: usually not worth getting back."""
    u = url.lower()
    t = (title or "").lower()
    return (any(h in u for h in MINOR_HINTS) or t == "just a moment..."
            or any(w in t for w in ("login", "log in", "sign in", "sign-in", "otp for")))


def _skip(url):
    return url.startswith(("chrome://", "chrome-extension://", "about:", "devtools://"))


def live_profile_dir(chrome_dir, profile):
    """profile may be a folder name ('Profile 1') or an account email."""
    if os.path.isdir(os.path.join(chrome_dir, profile)):
        return profile
    for pid, (_, email) in profile_names(chrome_dir).items():
        if email and email.lower() == profile.lower():
            return pid
    return None


def find_profile(profile):
    """Search every supported browser: returns (user-data folder, profile folder) or (None, None)."""
    for cdir in CHROME_DIRS:
        if os.path.isdir(cdir):
            pid = live_profile_dir(cdir, profile)
            if pid:
                return cdir, pid
    return None, None


def lost_pages(profile, since_days=None, chrome_dir=None):
    """Compare every saved snapshot of `profile` with what is open now.

    Returns {"profile", "now": {...}, "snapshots": n, "pages": [...]}, where each page is
    {url, title, last_seen, first_seen, minor, tab: {title, history, current_index}}
    and `tab` is the last saved state of a tab that had the page."""
    if chrome_dir:
        pid = live_profile_dir(chrome_dir, profile)
    else:
        chrome_dir, pid = find_profile(profile)
    if not pid:
        raise ValueError(f"no browser profile '{profile}'")
    label = BROWSER_LABEL.get(chrome_dir, os.path.basename(chrome_dir))
    sf = newest_session_file(os.path.join(chrome_dir, pid))
    cur = parse_session(sf) if sf else []
    now_pages = {h["url"] for w in cur for t in w["tabs"] for h in t["history"]}
    cutoff = (dt.datetime.now() - dt.timedelta(days=since_days)) if since_days else None

    pages = {}
    snaps = sorted(glob.glob(os.path.join(BACKUP_ROOT, "snapshots", "*.json.gz")))
    used = 0
    for f in snaps:
        name = os.path.basename(f)[:19]
        try:
            if cutoff and dt.datetime.strptime(name, "%Y-%m-%d_%H-%M-%S") < cutoff:
                continue
            with gzip.open(f, "rt", encoding="utf-8") as fh:
                d = json.load(fh)
        except Exception:
            continue
        for p in d["profiles"]:
            if p["profile_dir"] != pid or p.get("browser", label) != label:
                continue
            used += 1
            for w in p["windows"]:
                for t in w["tabs"]:
                    for h in t["history"]:
                        u = h["url"]
                        if u in now_pages or _skip(u):
                            continue
                        e = pages.setdefault(u, {"url": u, "title": h["title"], "first_seen": d["taken"]})
                        e["last_seen"] = d["taken"]
                        if h["title"]:
                            e["title"] = h["title"]
                        e["tab"] = {"title": t["title"], "current_index": t["current_index"],
                                    "history": [{"url": x["url"], "title": x["title"]} for x in t["history"]]}
    out = sorted(pages.values(), key=lambda e: e["last_seen"], reverse=True)
    for e in out:
        e["minor"] = is_minor(e["url"], e["title"])
    names = profile_names(chrome_dir).get(pid, (pid, ""))
    return {"profile": pid, "browser": label, "profile_name": names[0], "profile_email": names[1],
            "now": {"windows": len(cur), "tabs": sum(len(w["tabs"]) for w in cur)},
            "snapshots": used, "pages": out}


def print_lost(profile, since_days, show_minor):
    r = lost_pages(profile, since_days)
    print(f"{r['profile_name']} <{r['profile_email']}> ({r['profile']}): open now {r['now']['windows']} windows, "
          f"{r['now']['tabs']} tabs; compared with {r['snapshots']} snapshots")
    shown = [e for e in r["pages"] if show_minor or not e["minor"]]
    for e in shown:
        print(f"- last seen {e['last_seen']}  {(e['title'] or '')[:70]}\n    {e['url']}")
    hidden = len(r["pages"]) - len(shown)
    print(f"\n{len(shown)} lost pages" + (f" ({hidden} logins/searches hidden, use --all)" if hidden else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", help="parse one session file and print JSON")
    ap.add_argument("--html", nargs=2, metavar=("SNAPSHOT", "OUT"),
                    help="render an old snapshots/*.json.gz to a browsable HTML file")
    ap.add_argument("--list", action="store_true", help="list saved snapshots")
    ap.add_argument("--lost", metavar="PROFILE",
                    help="list pages saved in snapshots but no longer in any open tab's history; "
                         "PROFILE is a folder name like 'Profile 1' or an account email")
    ap.add_argument("--days", type=float, help="with --lost: only look at the last N days of snapshots")
    ap.add_argument("--all", action="store_true", help="with --lost: include logins and searches")
    ap.add_argument("--keep-days", type=int, default=60, help="delete snapshots older than N days (0 = never)")
    a = ap.parse_args()
    if a.lost:
        print_lost(a.lost, a.days, a.all)
    elif a.html:
        to_html(*a.html)
    elif a.list:
        sdir = os.path.join(BACKUP_ROOT, "snapshots")
        for n in sorted(os.listdir(sdir)) if os.path.isdir(sdir) else []:
            print(os.path.join(sdir, n))
    elif a.file:
        json.dump(parse_session(a.file), sys.stdout, ensure_ascii=False, indent=1)
    else:
        snapshot(a.keep_days)


if __name__ == "__main__":
    main()
