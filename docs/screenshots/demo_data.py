#!/usr/bin/env python3
"""Made-up demo data for the README screenshots (no real browsing data).

Writes, into the folder given as the first argument:
  demo-snapshot.json   a snapshot in chrome_session_backup.py's format
  demo.js              window.DEMO = {...} used by mock.js
"""
import json
import os
import sys

out = sys.argv[1]
NT = {"url": "chrome://newtab/", "title": "New Tab"}


def page(url, title):
    return {"url": url, "title": title}


def tab(tid, history, cur=None, pinned=False, group=None):
    cur = len(history) - 1 if cur is None else cur
    return {"id": tid, "url": history[cur]["url"], "title": history[cur]["title"], "pinned": pinned,
            "group": group, "current_index": cur, "history": history}


asyncio_search = page("https://duckduckgo.com/?q=python+asyncio+gather", "python asyncio gather at DuckDuckGo")
asyncio_doc = page("https://docs.python.org/3/library/asyncio-task.html", "Coroutines and Tasks — Python 3 documentation")
asyncio_timeout = page("https://docs.python.org/3/library/asyncio-task.html#timeouts", "Coroutines and Tasks — Python 3 documentation")
fetch = page("https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API", "Fetch API - Web APIs | MDN")
using_fetch = page("https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API/Using_Fetch", "Using the Fetch API - Web APIs | MDN")
streams = page("https://developer.mozilla.org/en-US/docs/Web/API/Streams_API", "Streams API - Web APIs | MDN")
session_wiki = page("https://en.wikipedia.org/wiki/Session_(computer_science)", "Session (computer science) - Wikipedia")
tab_wiki = page("https://en.wikipedia.org/wiki/Tab_(interface)", "Tab (interface) - Wikipedia")
browser_wiki = page("https://en.wikipedia.org/wiki/Web_browser", "Web browser - Wikipedia")
hyperlink_wiki = page("https://en.wikipedia.org/wiki/Hyperlink", "Hyperlink - Wikipedia")
osm = page("https://www.openstreetmap.org/#map=12/48.8566/2.3522", "OpenStreetMap")
bread = page("https://en.wikipedia.org/wiki/Sourdough", "Sourdough - Wikipedia")
gh_docs = page("https://docs.github.com/en/get-started", "Getting started with GitHub documentation")

snapshot = {
    "taken": "2026-12-03_09-00-00",
    "profiles": [
        {"browser": "google-chrome", "profile_dir": "Profile 1", "profile_name": "Work",
         "profile_email": "you@example.com", "windows": [
             {"id": 1, "title": "", "tabs": [
                 tab(101, [NT, asyncio_search, asyncio_doc]),
                 tab(102, [fetch, using_fetch, streams]),
                 tab(103, [gh_docs], pinned=True),
                 tab(104, [NT, session_wiki]),
             ]},
             {"id": 2, "title": "Reading list", "tabs": [
                 tab(201, [tab_wiki, browser_wiki]),
                 tab(202, [hyperlink_wiki]),
             ]},
         ]},
        {"browser": "google-chrome", "profile_dir": "Profile 2", "profile_name": "Personal",
         "profile_email": "me@example.org", "windows": [
             {"id": 3, "title": "", "tabs": [tab(301, [NT, bread]), tab(302, [osm])]},
         ]},
    ],
}

# What is "open right now" for the restore page: window 2 is already open.
open_tabs = [{"id": 900 + i, "url": u} for i, u in enumerate([tab_wiki["url"], hyperlink_wiki["url"], gh_docs["url"]])]

# Popup: two "Coroutines and Tasks" tabs; one has its own history, one doesn't.
dups = {
    "helper": True,
    "closable": [
        {"id": 11, "title": using_fetch["title"], "url": using_fetch["url"], "keep": 12},
        {"id": 13, "title": session_wiki["title"], "url": session_wiki["url"], "keep": 14},
    ],
    "kept": [
        {"id": 15, "title": asyncio_doc["title"], "url": asyncio_doc["url"], "keep": 16,
         "reason": "has its own history", "own": [asyncio_search["url"], asyncio_timeout["url"]]},
    ],
}

lost_tab_1 = {"title": streams["title"], "current_index": 2, "history": [fetch, using_fetch, streams]}
lost_tab_2 = {"title": asyncio_doc["title"], "current_index": 2, "history": [NT, asyncio_search, asyncio_doc]}
lost = {
    "profile": "Profile 1", "browser": "google-chrome", "profile_name": "Work", "profile_email": "you@example.com",
    "now": {"windows": 2, "tabs": 9}, "snapshots": 412,
    "pages": [
        dict(page("https://developer.mozilla.org/en-US/docs/Web/API/ReadableStream", "ReadableStream - Web APIs | MDN"),
             first_seen="2026-12-02_16-10-04", last_seen="2026-12-03_08-45-12", minor=False,
             tab={"title": "ReadableStream - Web APIs | MDN", "current_index": 3,
                  "history": [fetch, using_fetch, streams,
                              page("https://developer.mozilla.org/en-US/docs/Web/API/ReadableStream", "ReadableStream - Web APIs | MDN")]}),
        dict(page("https://en.wikipedia.org/wiki/HTTP_cookie", "HTTP cookie - Wikipedia"),
             first_seen="2026-12-01_10-00-00", last_seen="2026-12-02_21-03-25", minor=False,
             tab={"title": session_wiki["title"], "current_index": 2,
                  "history": [NT, page("https://en.wikipedia.org/wiki/HTTP_cookie", "HTTP cookie - Wikipedia"), session_wiki]}),
        dict(asyncio_timeout, first_seen="2026-12-02_09-30-00", last_seen="2026-12-02_18-20-41", minor=False, tab=lost_tab_2),
        dict(page("https://github.com/login", "Sign in to GitHub"), first_seen="2026-12-02_09-00-00",
             last_seen="2026-12-02_09-05-00", minor=True, tab={"title": gh_docs["title"], "current_index": 1,
                                                                   "history": [page("https://github.com/login", "Sign in to GitHub"), gh_docs]}),
    ],
}

os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "demo-snapshot.json"), "w") as f:
    json.dump(snapshot, f, indent=1, ensure_ascii=False)
with open(os.path.join(out, "demo.js"), "w") as f:
    f.write("window.DEMO = " + json.dumps({"snapshot": snapshot, "openTabs": open_tabs, "dups": dups, "lost": lost},
                                          ensure_ascii=False) + ";\n")
_ = lost_tab_1
