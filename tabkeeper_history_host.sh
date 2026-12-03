#!/bin/sh
# Started by the browser (native messaging), often with a minimal PATH:
# look for python3 in the usual places.
for PY in /usr/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  [ -x "$PY" ] && break
done
[ -x "$PY" ] || PY=python3
exec "$PY" -I "$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")/tabkeeper_history_host.py" "$@"
