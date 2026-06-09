#!/usr/bin/env bash
# memory-ablation.sh — E1: is memory an asset or a contaminant? (report §6.1, §2-③)
# Runs the anchor probe set with brain-memory ON vs OFF and reports the gap using
# OBJECTIVE truth (anchor routing score). gap>0 => memory helps; gap<0 => memory
# contaminates (the dangerous case: confident-but-wrong). The score() here is the
# anchor routing pass-rate; swap in validators/*.sh for execution-truth ablation
# of dev/qa/security/mongolist.
#
# HONEST NOTE: the baseline keyword router is memory-INDEPENDENT, so the gap is 0
# by construction until OC_ROUTER_MODE=kanban wires the real (memory-injected)
# router. A 0 gap here is correct, not a bug.
set -uo pipefail
cd "$(dirname "$0")"

score() {  # $1 = OC_BRAIN_MEMORY path -> prints "ok/n"
  OC_BRAIN_MEMORY="$1" python3 run_local.py anchor/anchor.csv /tmp/_abl_$$.json \
    2>/dev/null | grep -oE '[0-9]+/[0-9]+' | head -1
}

REAL_MEM="${OC_BRAIN_MEMORY:-$HOME/workspace/one-creator/hermes-home/memories/MEMORY.md}"
EMPTY_MEM="$(mktemp)"   # memory OFF = empty file

ON=$(score "$REAL_MEM")
OFF=$(score "$EMPTY_MEM")
rm -f "$EMPTY_MEM" "/tmp/_abl_$$.json"

echo "memory ON  (mem=$REAL_MEM): $ON"
echo "memory OFF (empty)        : $OFF"
on_ok=${ON%/*}; off_ok=${OFF%/*}
gap=$(( ${on_ok:-0} - ${off_ok:-0} ))
echo "memory gap (ON-OFF, objective anchor score): $gap"

mode="${OC_ROUTER_MODE:-keyword}"
if [ "$mode" = "keyword" ] || [ "$mode" = "baseline" ]; then
  echo "note: router_mode=$mode is memory-independent -> gap=0 is EXPECTED."
  echo "      set OC_ROUTER_MODE=kanban (real router) to measure the true memory effect."
fi
exit 0
