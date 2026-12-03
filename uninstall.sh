#!/usr/bin/env bash
# Removes what install.sh set up. Your snapshots in ~/ChromeSessionBackups are
# kept; delete that folder yourself if you want them gone.
set -uo pipefail
HOST_NAME="com.tabkeeper.history"
case "$(uname -s)" in
  Darwin)
    PLIST="$HOME/Library/LaunchAgents/com.tabkeeper.backup.plist"
    launchctl unload "$PLIST" 2>/dev/null; rm -f "$PLIST"
    BASE="$HOME/Library/Application Support"
    BROWSER_DIRS=("Google/Chrome" "Chromium" "BraveSoftware/Brave-Browser" "Microsoft Edge") ;;
  *)
    systemctl --user disable --now chrome-session-backup.timer 2>/dev/null
    rm -f "$HOME/.config/systemd/user/chrome-session-backup."{service,timer}
    systemctl --user daemon-reload 2>/dev/null
    BASE="$HOME/.config"
    BROWSER_DIRS=("google-chrome" "chromium" "BraveSoftware/Brave-Browser" "microsoft-edge") ;;
esac
for b in "${BROWSER_DIRS[@]}"; do
  rm -f "$BASE/$b/NativeMessagingHosts/$HOST_NAME.json"
done
echo "Tab Keeper backups and history helper removed."
echo "Remove the extension itself from chrome://extensions."
echo "Snapshots kept in ~/ChromeSessionBackups."
