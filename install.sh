#!/usr/bin/env bash
# Tab Keeper installer (Linux and macOS). Safe to run again.
#   1. Backs up your browser sessions every 5 minutes (systemd user timer on
#      Linux, launchd agent on macOS) to ~/ChromeSessionBackups.
#   2. Registers the history helper the extension talks to (native messaging)
#      for Google Chrome, Chromium, Brave and Microsoft Edge.
# Undo everything with ./uninstall.sh
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
PY="$(command -v python3 || true)"
[ -n "$PY" ] || { echo "python3 is required" >&2; exit 1; }
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 8))' || { echo "python3 >= 3.8 is required" >&2; exit 1; }

# Fixed id from the "key" in extension/manifest.json.
EXT_ID="bjonjpmhembcldmmgcdlfnlijaocoone"
HOST_NAME="com.tabkeeper.history"
chmod +x "$DIR/chrome_session_backup.py" "$DIR/tabkeeper_history_host.py" "$DIR/tabkeeper_history_host.sh"

case "$(uname -s)" in
  Darwin) OS=mac; BASE="$HOME/Library/Application Support"
          BROWSER_DIRS=("Google/Chrome" "Chromium" "BraveSoftware/Brave-Browser" "Microsoft Edge") ;;
  Linux)  OS=linux; BASE="$HOME/.config"
          BROWSER_DIRS=("google-chrome" "chromium" "BraveSoftware/Brave-Browser" "microsoft-edge") ;;
  *) echo "Unsupported system: $(uname -s) (Linux and macOS only)" >&2; exit 1 ;;
esac

# --- 1. scheduled backups ---------------------------------------------------
if [ "$OS" = linux ]; then
  UNIT_DIR="$HOME/.config/systemd/user"
  mkdir -p "$UNIT_DIR"
  cat > "$UNIT_DIR/chrome-session-backup.service" <<UNIT
[Unit]
Description=Tab Keeper: snapshot browser windows, tabs and tab history

[Service]
Type=oneshot
ExecStart=$PY -I $DIR/chrome_session_backup.py
Nice=10
UNIT
  cat > "$UNIT_DIR/chrome-session-backup.timer" <<UNIT
[Unit]
Description=Tab Keeper: back up browser sessions every 5 minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min
Persistent=true

[Install]
WantedBy=timers.target
UNIT
  systemctl --user daemon-reload
  systemctl --user enable --now chrome-session-backup.timer
  systemctl --user start chrome-session-backup.service
  echo "Backups: systemd user timer installed (every 5 minutes)."
else
  PLIST="$HOME/Library/LaunchAgents/com.tabkeeper.backup.plist"
  mkdir -p "$(dirname "$PLIST")"
  cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.tabkeeper.backup</string>
  <key>ProgramArguments</key><array>
    <string>$PY</string><string>-I</string><string>$DIR/chrome_session_backup.py</string>
  </array>
  <key>StartInterval</key><integer>300</integer>
  <key>RunAtLoad</key><true/>
  <key>Nice</key><integer>10</integer>
</dict></plist>
PL
  launchctl unload "$PLIST" 2>/dev/null || true
  launchctl load "$PLIST"
  echo "Backups: launchd agent installed (every 5 minutes)."
fi

# --- 2. history helper for the extension ------------------------------------
ORIGINS="\"chrome-extension://$EXT_ID/\""
registered=()
for b in "${BROWSER_DIRS[@]}"; do
  [ -d "$BASE/$b" ] || continue
  mkdir -p "$BASE/$b/NativeMessagingHosts"
  cat > "$BASE/$b/NativeMessagingHosts/$HOST_NAME.json" <<JSON
{
  "name": "$HOST_NAME",
  "description": "Tab Keeper: reads tab back/forward history from the browser's session files",
  "path": "$DIR/tabkeeper_history_host.sh",
  "type": "stdio",
  "allowed_origins": [$ORIGINS]
}
JSON
  registered+=("$b")
done
echo "History helper registered for: ${registered[*]:-no supported browser found}"

echo
echo "Next: load the extension (chrome://extensions > Developer mode > Load unpacked > $DIR/extension)."
echo "Your saved sessions: ~/ChromeSessionBackups/latest.html"
