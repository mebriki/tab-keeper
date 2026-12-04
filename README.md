<p align="center">
  <img src="docs/logo.svg" width="112" alt="Tab Keeper logo">
</p>

<h1 align="center">Tab Keeper</h1>

<p align="center">
  <b>Keep every tab's back/forward history safe in Chrome, Brave, Edge and Chromium,<br>
  even after crashes, reboots and messy restores.</b>
</p>

---

If you keep dozens of tabs open because they're worth coming back to, and bookmarks are
better for reference sites than for "read this later", you've probably run into these:

- **Bookmarks only save the page a tab is showing.** The pages that led there, everything
  under the Back button, aren't saved.
- **The browser only keeps your last few sessions.** After a crash, a reboot or a bad
  restore, older windows are gone for good.
- **Ctrl+Shift+T restores the same window twice.** Then you have to hunt down the
  duplicates yourself, and it only goes back about 25 closed items.
- **Duplicate closers only compare URLs.** Two "New chat" tabs can look the same, but one
  might have an important history behind its Back button. Close the wrong one and that
  history is gone.

Tab Keeper is a small extension plus a local Python helper. Your browser already records
every tab's full navigation history in its own session files. Tab Keeper keeps copies of
those files that the browser never overwrites, and uses them to make duplicate closing and
restoring safe.

<p align="center">
  <img src="docs/screenshots/latest.png" width="820"
       alt="The latest.html backup page: a window's tabs, each with its back/forward history listed underneath and the page it was showing marked in amber">
  <br><sub>Every saved tab with the pages behind it. The amber line is the page the tab was showing.</sub>
</p>

<p align="center">
  <img src="docs/screenshots/popup.png" width="300" alt="The Tab Keeper popup listing which duplicate tabs will close and which are kept because they have their own history">
</p>

<sub>All screenshots use made-up demo data. Regenerate them with `docs/screenshots/make.sh`.</sub>

## How it compares

Chrome keeps each tab's back/forward history when it restores your last session, but only
for that one session. Extensions can't read that history, so extension-based session
managers save only the page each tab is showing. Tab Keeper reads it from the browser's own
session files instead.

| | Chrome built-in | [OneTab](https://chromewebstore.google.com/detail/chphlpgkkbolifaimnlloiipkdnihall) | [Session Buddy](https://chromewebstore.google.com/detail/edacconmaakjimmfgnblocblbcdcpbko) | [Tab Session Manager](https://github.com/sienori/Tab-Session-Manager) | [Tabs Outliner](https://chromewebstore.google.com/detail/eggkanocgddhmamlbiijnphhppkpkmkl) | [Duplicate Tabs Closer](https://chromewebstore.google.com/detail/gnmdbogfankgjepgglmmfmbnimcmcjle) | **Tab Keeper** |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Saves each tab's **back/forward history** | 🟡 last session only | ❌ | ❌ | ❌ | ❔ | ❌ | ✅ |
| Saves automatically | ✅ | ❌ (manual) | ✅ | ✅ | ✅ | ❌ | ✅ every 5 min |
| Keeps older snapshots | ❌ | 🟡 saved lists | ✅ | ✅ | 🟡 paid backups | ❌ | ✅ 60 days |
| Closes duplicate tabs | ❌ | ❔ | ❌ | ❔ | ❌ | ✅ by URL or title | ✅ |
| …**only when no history would be lost** | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| Handles duplicate windows from a double restore | ❌ | ❔ | ❔ | ❔ | ❔ | ❔ | ✅ |
| Finds pages no longer open **anywhere** | ❌ | ❌ | 🟡 search past tabs | ❌ | 🟡 search closed tabs | ❌ | ✅ |
| Open source | ✅ (Chromium) | ❌ | ❌ | ✅ | ❌ | ✅ | ✅ |
| Installs from the Chrome Web Store, any OS | ✅ built in | ✅ | ✅ | ✅ | ✅ | ✅ | 🟡 Linux, macOS; install script |

<sub>✅ yes · 🟡 partly · ❌ no · ❔ not documented. Based on each tool's store listing and documentation
as of December 2026. If something here is wrong or out of date, please open an issue.</sub>

The tools above are good at what they do, and Tab Keeper can run alongside them: they
organize sessions, while Tab Keeper is a safety net for history.

### 1. History snapshots every 5 minutes
`chrome_session_backup.py` reads the browser's own session files (read-only) and saves every
profile, window and tab, with each tab's full back/forward history. It runs every 5 minutes
in the background and saves a new snapshot only when something changed.
- `~/ChromeSessionBackups/latest.html` is a searchable page of everything that's open now.
  Each tab's earlier pages are listed under it as clickable links, and each window has an
  **Open all tabs** button.
- Older snapshots are kept as compressed JSON, typically 50–100 KB each, and thinned
  automatically (see [Snapshots and disk space](#snapshots-and-disk-space)):
  - every snapshot from the last 3 days, so you can go back to any 5-minute point;
  - then the last snapshot of each day, up to 60 days;
  - anything older is deleted.
- Each profile is labelled with its **account email**, so profiles that share a name, like
  "John" and "John", are easy to tell apart.

### 2. Duplicate closing that checks history
The popup's **Close duplicate tabs now** button asks the helper for each tab's history. In
each group of tabs showing the same page, it keeps the copy with the most history. It closes
another copy only if every page in that copy's history is also in the kept copy's history.
A copy with history of its own stays open, and the popup shows which pages only it has. If a
tab's history can't be read, that tab is never closed.

In the popup above, two duplicates are safe to close. The "Coroutines and Tasks" copy is kept,
because it has 2 pages behind its Back button that the other copy doesn't.

### 3. Duplicate windows closed safely
When a window has exactly the same tabs as an older window, which usually means a double
restore, the newer copy is closed. This waits until **no new window has opened for 60
seconds**, so it never interrupts you while you're pressing Ctrl+Shift+T. (Closing a window
puts it at the top of the browser's recently-closed list, so closing mid-restore would make
the next Ctrl+Shift+T reopen the duplicate instead of the next older window.) Tabs brought
back with Ctrl+Shift+T are never closed automatically.

### 4. Auto-close for new duplicate tabs
If you open a page that's already open in another tab, the new tab closes and the existing
one comes to the front. This only applies to tabs you just opened yourself (a blank new tab,
or a link opened from another tab), which have no history of their own yet. Tabs you've
browsed around in are never closed automatically.

### 5. Restore from any snapshot
The popup's **Restore…** button opens a page where you pick a snapshot file and choose
windows or tabs to bring back. It works even after the recently-closed list is gone.
- The profile is matched by account email.
- Tabs that are already open are hidden, and **Select all missing** picks everything else.
- Each window comes back as its own window.
- Restored tabs are unloaded right after they open, so they don't use memory until you click them.

<p align="center">
  <img src="docs/screenshots/restore.png" width="820" alt="The Restore page: a snapshot's windows with the tabs that aren't open now selected, ready to restore">
</p>

### 6. Lost pages finder
**Find lost pages…** compares your snapshots with what's open now and lists pages that are
no longer open **anywhere, not even behind a Back button**.
- You can choose the last 24 hours, 7 days, 30 days, or all snapshots.
- Logins, sign-ins and searches are hidden unless you ask for them.
- Each page shows the tab it was in, with that tab's full history.
- Tick pages and reopen them in one click.

<p align="center">
  <img src="docs/screenshots/lost-pages.png" width="820" alt="The Lost pages page: pages that are no longer open anywhere, each with the history of the tab it was in">
</p>

The same check from the terminal:

```sh
./chrome_session_backup.py --lost you@gmail.com --days 7
```

### Also
- **Local only.** No account, no server, no analytics. Nothing leaves your computer.
- **Multi-profile and multi-browser.** Every profile of Chrome, Chromium, Brave and Edge is
  backed up.
- **Light and dark.** All pages follow your system's light or dark theme.

## Requirements

| | Status |
|---|---|
| Linux (Ubuntu) + Google Chrome | Tested daily |
| Linux + Chromium / Brave / Edge | Should work (same file format), not yet tested |
| macOS | Supported by the installer, not yet tested |
| Windows | Not supported yet |

You need Python 3.8 or newer, with no extra packages. On Linux the backups use a systemd
user timer; on macOS they use a launchd agent.

## Install

```sh
git clone https://github.com/mebriki/tab-keeper.git ~/tab-keeper
cd ~/tab-keeper
./install.sh
```

`install.sh` does two things:
1. Turns on backups every 5 minutes.
2. Registers the history helper with every supported browser it finds.

It's safe to run again.

Then load the extension:
1. Open `chrome://extensions` (or `brave://extensions`, `edge://extensions`).
2. Turn on **Developer mode**.
3. Click **Load unpacked** and choose the `extension` folder.
4. Do this in each profile where you want it.

The extension has a fixed ID (`bjonjpmhembcldmmgcdlfnlijaocoone`), so the helper accepts it
whichever folder you cloned into.

Keep the folder where it is after installing. The background job and the helper run from it,
so if you move it, run `./install.sh` again.

## Using it

| Where | What |
|---|---|
| Extension popup | Toggle auto-closing, close duplicate tabs or windows now, open the Restore and Lost pages tools |
| `~/ChromeSessionBackups/latest.html` | Browse everything that's open now, with history |
| `./chrome_session_backup.py` | Take a snapshot now |
| `./chrome_session_backup.py --list` | List snapshots |
| `./chrome_session_backup.py --html SNAP.json.gz out.html` | Turn an old snapshot into a browsable page |
| `./chrome_session_backup.py --lost PROFILE [--days N] [--all]` | Lost pages for a profile (email or folder name like `"Profile 1"`) |
| `./chrome_session_backup.py --file PATH` | Print one session file as JSON |

Popup settings:
- **Automatic**
  - **Close duplicate windows** (on)
  - **Close a new tab if that page is already open** (on)
- **Compare URLs**
  - **Ignore `#anchor`** (off). It's off because Gmail and many web apps keep the real page
    after the `#`.
  - **Ignore `?query`** (off)

To keep snapshots somewhere else, set `TABKEEPER_BACKUP_DIR`.

### Snapshots and disk space

The folder doesn't keep growing. Recent snapshots are kept in full and older ones are thinned
to one per day:

| Age | What's kept |
|---|---|
| Last 3 days | Every snapshot (at most one per 5 minutes, and only when something changed) |
| 3 to 60 days | The last snapshot of each day |
| Over 60 days | Nothing; deleted automatically |

That's at most about 920 snapshots, and usually far fewer, because nothing is saved while
your tabs don't change. In practice the folder takes **10–50 MB** and stops growing after
60 days. Each run takes a fraction of a second.

To keep fewer days, add `--keep-days N` to the background job (`--keep-days 0` never
deletes anything):
- **Linux:** add it to the end of the `ExecStart=` line in
  `~/.config/systemd/user/chrome-session-backup.service`, then run
  `systemctl --user daemon-reload`.
- **macOS:** add `<string>--keep-days</string><string>N</string>` inside `ProgramArguments`
  in `~/Library/LaunchAgents/com.tabkeeper.backup.plist`, then run
  `launchctl unload` and `launchctl load` on that file.

Re-running `./install.sh` resets the job to the default of 60 days.

## How it works

```
 browser ──writes──▶ <profile>/Sessions/Session_*        (the browser's own files: windows, tabs, history)
                          │ read-only
        ┌─────────────────┴──────────────────┐
        ▼                                    ▼
 chrome_session_backup.py             tabkeeper_history_host.py
 every 5 min (systemd / launchd)      started by the browser on request (native messaging)
        │                                    │
        ▼                                    ▼
 ~/ChromeSessionBackups/               extension: history-aware duplicate closing,
   latest.html, snapshots/*.json.gz      lost-pages finder
        │
        └──▶ extension restore page (you pick a snapshot file)
```

- **Session files.** The browser stores sessions in an undocumented binary format called
  SNSS: a log of commands like "tab 12 moved to window 3" or "tab 12, history entry 4 is
  this URL". The parser replays that log the way the browser does when it restores a session.
- **Matching tabs.** Tab IDs in the session file are the same IDs the extensions API uses,
  so the helper can match a live tab to its history. It only answers when both the ID and
  the current URL match.
- **Restoring history.** Extensions can't put a back/forward history back into a tab. Restored
  tabs open on the page they were showing, and their earlier pages are listed as links next
  to them.

## Privacy and security

- **Everything stays on your computer.** The extension makes no network requests.
- **Snapshots contain your full browsing history, unencrypted,** including URLs that may
  hold one-time login codes or document links. They're stored in your home folder, readable
  only by your user account. Treat `~/ChromeSessionBackups` like your browser profile:
  don't sync it to a shared or public location, and delete it if that's a concern.
- **The helper only answers this extension.** Its native-messaging manifest lists only this
  extension's ID. It reads session files and never writes to them.
- **Incognito** windows aren't written to session files, so they're never backed up.
- Extension permissions:
  - `tabs`, `storage` and `alarms`: duplicate handling and settings
  - `identity` and `identity.email`: reading the current profile's email to pick the right
    profile, without signing in or sending anything
  - `nativeMessaging`: talking to the helper

## Limitations

- **The session file format is undocumented.** It has been stable for years, but a browser
  update could change it and break the parser. Please open an issue with your browser
  version if snapshots stop appearing.
- **Back/forward history can't be put back into a restored tab** (see How it works).
- **Closed items use recently-closed slots.** Windows and tabs closed by the extension take
  slots in the browser's recently-closed list, just like ones you close yourself. The
  snapshots don't have that limit.
- **New history can be briefly unknown.** The browser saves session files every few seconds,
  so a page you navigated to a moment ago may show as "history unknown". It's kept, and the
  next check sees it.
- **Bookmarks opened in a new tab aren't auto-closed.** They look the same as restored tabs,
  so to stay safe they're left to the manual button.

## Uninstall

```sh
./uninstall.sh
```

This stops the backups and removes the helper registration. Your snapshots in
`~/ChromeSessionBackups` are kept. Then remove the extension in `chrome://extensions`.

## Troubleshooting

- **Popup says "History helper not installed".** Run `./install.sh`, then reload the
  extension.
- **No new snapshots.**
  - On Linux, run `journalctl --user -u chrome-session-backup.service -n 20`.
  - On macOS, run `launchctl list | grep tabkeeper`.
  - Or run `./chrome_session_backup.py` by hand to see any error.
- **Every duplicate shows "history unknown".** Please open an issue with your browser and
  version.

## Project layout

```
chrome_session_backup.py     session file parser, snapshots, latest.html, --lost
tabkeeper_history_host.py    native-messaging helper (tab history, lost pages)
tabkeeper_history_host.sh    launcher the browser starts
install.sh / uninstall.sh
extension/                   the browser extension (Manifest V3, no dependencies)
extension/theme.css          shared look for the popup and pages (light + dark)
docs/                        logo (SVG + PNG)
docs/screenshots/            README screenshots, demo data, make.sh to regenerate them
```

## Contributing

Issues and pull requests are welcome, especially:
- testing on macOS, Brave, Edge and Chromium
- Windows support
- browser versions where the parser breaks

Please don't attach real snapshots or session files to issues. They contain your browsing
history.

## License

[MIT](LICENSE)
