#!/usr/bin/env bash
# Fails a pull request that changes a plugin without raising that plugin's version:
# auto-update reads plugin.json, so an unbumped change never reaches anyone.
set -euo pipefail
BASE="${1:-origin/main}"
status=0
for dir in plugins/*/; do
  pj="${dir}.claude-plugin/plugin.json"
  [ -f "$pj" ] || continue
  if git diff --quiet "$BASE"...HEAD -- "$dir"; then
    echo "$(basename "$dir"): no changes."; continue
  fi
  old=$(git show "$BASE:$pj" 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["version"])' || echo 0.0.0)
  new=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["version"])' "$pj")
  python3 - "$(basename "$dir")" "$old" "$new" <<'PY' || status=1
import sys
name, o, n = sys.argv[1], *(tuple(int(x) for x in v.split(".")) for v in sys.argv[2:4])
if n <= o:
    sys.exit(f"{name}: changed, but version {sys.argv[3]} is not higher than {sys.argv[2]}. Bump its plugin.json and add a CHANGELOG entry.")
print(f"{name}: version bumped {sys.argv[2]} -> {sys.argv[3]}.")
PY
done
exit $status
