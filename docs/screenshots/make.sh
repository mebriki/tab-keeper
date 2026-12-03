#!/usr/bin/env bash
# Regenerates the README screenshots from made-up demo data (never your own
# tabs): headless Google Chrome renders the extension pages with mock.js
# standing in for the extension APIs, and latest.html from a demo snapshot.
# Usage: docs/screenshots/make.sh
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
CHROME="${CHROME:-$(command -v google-chrome || command -v chromium || command -v chromium-browser)}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

python3 -I "$HERE/demo_data.py" "$TMP"
cp -r "$ROOT/extension" "$TMP/ext"
cp "$TMP/demo.js" "$HERE/mock.js" "$TMP/ext/"
# Load the demo data and the API stand-in before each page's own script.
for p in popup restore lost; do
  sed -i "s#<script src=\"$p.js\"></script>#<script src=\"demo.js\"></script><script src=\"mock.js\"></script><script src=\"$p.js\"></script>#" "$TMP/ext/$p.html"
done
python3 -I "$ROOT/chrome_session_backup.py" --html <(gzip -c "$TMP/demo-snapshot.json") "$TMP/latest.html" >/dev/null
# Open the first window so its tabs' history shows.
sed -i "0,/<details class='win'>/s//<details class='win' open>/" "$TMP/latest.html"

shot() { # file  width,height  output
  "$CHROME" --headless=new --disable-gpu --no-first-run --user-data-dir="$TMP/profile" \
    --hide-scrollbars --force-device-scale-factor=2 --virtual-time-budget=3000 \
    --window-size="$2" --screenshot="$HERE/$3" "file://$1" >/dev/null 2>&1
  echo "wrote docs/screenshots/$3"
}
shot "$TMP/ext/popup.html" 360,600 popup.png
shot "$TMP/ext/lost.html" 1000,640 lost-pages.png
shot "$TMP/ext/restore.html" 1000,640 restore.png
shot "$TMP/latest.html" 1000,640 latest.png
