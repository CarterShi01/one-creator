#!/usr/bin/env bash
# anchor-diff.sh — event-triggered anchor regression diff (report §7-8).
# Called by a git hook AFTER a MEMORY.md commit or a model/provider change.
# It re-runs the frozen anchor probes, compares the score to the last run, and
# warns (does NOT block — see §8-8: a hard regression gate on a memory-drifting
# system is flaky and gets disabled) on any drift. Score is stored in
# eval-anchor-last.json for the next comparison.
set -uo pipefail
cd "$(dirname "$0")"

PREV="eval-anchor-last.json"
RESULTS="anchor-results.json"

# 0) isolation first — a leaked anchor invalidates the whole comparison.
if ! ./leak-check.sh >/dev/null 2>&1; then
  echo "⚠️  ANCHOR LEAK detected — diff aborted, run ./leak-check.sh"
  exit 1
fi

# 1) run the anchor set. Prefer canonical promptfoo; fall back to offline runner.
if command -v npx >/dev/null 2>&1 && npx --no-install promptfoo --version >/dev/null 2>&1; then
  npx --no-install promptfoo eval -c promptfooconfig.anchor.yaml -o "$RESULTS" >/dev/null 2>&1
  CUR=$(python3 -c "
import json
d=json.load(open('$RESULTS'))
res=(d.get('results',{}) or {}).get('results') or d.get('results') or []
ok=sum(1 for r in res if r.get('success'))
print(f'{ok}/{len(res)}')
")
else
  CUR=$(python3 run_local.py anchor/anchor.csv "$RESULTS" | grep -oE '[0-9]+/[0-9]+' | head -1)
fi

NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || echo unknown)"

# 2) compare with last stored score.
if [ -f "$PREV" ]; then
  OLD=$(python3 -c "import json;print(json.load(open('$PREV')).get('score',''))" 2>/dev/null || echo "")
  if [ -n "$OLD" ] && [ "$CUR" != "$OLD" ]; then
    echo "⚠️  ANCHOR DRIFT: $OLD -> $CUR  (MEMORY/model change regressed routing? human review)"
  else
    echo "anchor stable: $CUR (was $OLD)"
  fi
else
  echo "anchor baseline set: $CUR"
fi

# 3) store current score for next time.
python3 -c "
import json
json.dump({'score':'$CUR','at':'$NOW'}, open('$PREV','w'))
"
echo "anchor score $CUR stored in $PREV"
exit 0
