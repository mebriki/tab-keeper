#!/usr/bin/env python3
"""
Native-messaging helper for the Tab Keeper extension.

Chrome extensions cannot see a tab's back/forward history, but Chrome writes
it to <profile>/Sessions/Session_* every few seconds, keyed by the same tab id
the extension sees. The extension sends {"tabs": [{"id": 123, "url": "..."}]};
this replies {"history": {"123": ["url1", "url2", ...]}} for every tab it can
match (same id AND same current URL). Tabs it cannot match are left out, and
the extension then treats their history as unknown.
"""
import glob
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import chrome_session_backup as csb  # noqa: E402


def read_msg():
    raw = sys.stdin.buffer.read(4)
    if len(raw) < 4:
        return None
    n = struct.unpack("@I", raw)[0]
    return json.loads(sys.stdin.buffer.read(n))


def send_msg(obj):
    data = json.dumps(obj).encode()
    sys.stdout.buffer.write(struct.pack("@I", len(data)) + data)
    sys.stdout.buffer.flush()


def histories(wanted):
    """wanted: {tab_id: current_url}. Searches every profile's live session file."""
    found = {}
    for cdir in csb.CHROME_DIRS:
        for pdir in glob.glob(os.path.join(cdir, "*")):
            sf = csb.newest_session_file(pdir)
            if not sf:
                continue
            try:
                wins = csb.parse_session(sf)
            except Exception:
                continue
            for w in wins:
                for t in w["tabs"]:
                    if t["id"] in wanted and t["url"] == wanted[t["id"]]:
                        found[str(t["id"])] = [h["url"] for h in t["history"]]
            if len(found) == len(wanted):
                return found
    return found


def profile_of_tabs(wanted):
    """Which profile's live session holds these tab ids (when the email is unknown)."""
    best, score = (None, None), 0
    for cdir in csb.CHROME_DIRS:
        for pdir in glob.glob(os.path.join(cdir, "*")):
            sf = csb.newest_session_file(pdir)
            if not sf:
                continue
            try:
                n = sum(t["id"] in wanted for w in csb.parse_session(sf) for t in w["tabs"])
            except Exception:
                continue
            if n > score:
                best, score = (cdir, os.path.basename(pdir)), n
    return best


def lost(msg):
    wanted = {int(t["id"]): t["url"] for t in msg.get("tabs", [])}
    cdir, pid = (None, None)
    if msg.get("email"):
        cdir, pid = csb.find_profile(msg["email"])
    if not pid:
        cdir, pid = profile_of_tabs(wanted)
    if not pid:
        return {"error": "could not tell which browser profile this is"}
    r = csb.lost_pages(pid, msg.get("days"), chrome_dir=cdir)
    # Chrome caps a helper's reply at 1 MB: trim each tab's history to 25 entries.
    for e in r["pages"]:
        h = e["tab"]["history"]
        if len(h) > 25:
            e["tab"]["history"] = h[-25:]
            e["tab"]["current_index"] = max(0, e["tab"]["current_index"] - (len(h) - 25))
    data = json.dumps(r)
    while len(data) > 950_000 and r["pages"]:
        r["pages"] = r["pages"][: int(len(r["pages"]) * 0.8)]
        r["truncated"] = True
        data = json.dumps(r)
    return r


def main():
    msg = read_msg()
    if msg is None:
        return
    try:
        if msg.get("action") == "lost":
            send_msg(lost(msg))
            return
        wanted = {int(t["id"]): t["url"] for t in msg.get("tabs", [])}
        send_msg({"history": histories(wanted)})
    except Exception as e:
        send_msg({"error": str(e)})


if __name__ == "__main__":
    main()
