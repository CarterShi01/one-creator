#!/usr/bin/env bash
# leak-check.sh — enforce anchor isolation (report §7-5).
# The anchor probe set is a frozen "standard exam"; if its text leaks into the
# brain memory or runlogs, the system has "seen the exam" and before/after diffs
# are meaningless. This greps the anchor task texts against MEMORY.md + runlogs
# and fails loudly on any hit. (Isolation isn't enforced by editing runlog-export
# — it doesn't read the eval dir — so we reverse-check instead.)
set -uo pipefail
cd "$(dirname "$0")"

ANCHOR_CSV="anchor/anchor.csv"
MEM="${OC_BRAIN_MEMORY:-$HOME/workspace/one-creator/hermes-home/memories/MEMORY.md}"
RUNLOGS="${OC_RUNLOGS_DIR:-$HOME/workspace/one-creator/hermes-home/memories/runlogs}"

leaked=0
checked=0

# Skip header; field 1 is the (quoted) task. Use python to robustly parse CSV.
while IFS= read -r task; do
  [ -z "$task" ] && continue
  checked=$((checked + 1))
  hit=""
  # Search both targets; -F fixed string, -q quiet, -r recursive (for runlogs dir)
  if [ -f "$MEM" ] && grep -Fq "$task" "$MEM" 2>/dev/null; then
    hit="MEMORY.md"
  elif [ -d "$RUNLOGS" ] && grep -Frq "$task" "$RUNLOGS" 2>/dev/null; then
    hit="runlogs"
  fi
  if [ -n "$hit" ]; then
    echo "LEAK: anchor probe found in $hit -> ${task:0:40}..."
    leaked=$((leaked + 1))
  fi
done < <(python3 -c "
import csv,sys
with open('$ANCHOR_CSV',encoding='utf-8') as f:
    for row in csv.DictReader(f):
        t=(row.get('task') or '').strip()
        if t: print(t)
")

if [ "$leaked" -gt 0 ]; then
  echo "FAIL: $leaked/$checked anchor probe(s) leaked into memory/runlogs."
  exit 1
fi
echo "OK: anchor isolation clean ($checked probes, 0 leaks). mem=$MEM"
exit 0
