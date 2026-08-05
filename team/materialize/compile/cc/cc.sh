#!/usr/bin/env bash
# cc.sh — the manual switch between "one-creator only" (brain on LKEAP, ~free) and
# "CC hands live" (headless `claude -p`). Run on the HOST by the founder.
#
# ⚠️ BILLING NOTE CORRECTED 2026-08-05. This header used to say `claude -p` "bills the
# capped Agent-SDK credit pool after 2026-06-15". That change WAS announced (2026-05-14)
# but Anthropic REVERSED it on 2026-06-15, the day it was due: Agent SDK and `claude -p`
# still draw from your subscription. `claude setup-token` is the first-party way to mint a
# long-lived OAuth token for CI/scripts and REQUIRES a subscription (not an API key).
# The real compliance line is the 2026-03/04 one: subscription OAuth may only be used
# INSIDE Claude Code and Claude.ai — a third-party agent driving the model with your
# subscription credentials is what got cut off. ADR 0092 §3 records that historical
# analysis, but runner execution was later superseded by ADR 0094. See also
# docs/design/execution-model.md §2.a. Terms have moved twice in 2026; re-verify before
# relying on this, and do not treat this comment as a compliance conclusion.
#
#   cc.sh status     show current state
#   cc.sh on         ENABLE headless CC (soft): create the guard toggle. If creds
#                    were hard-locked, also restore them.
#   cc.sh off        DISABLE headless CC (soft): remove the guard toggle. Default.
#   cc.sh lock       HARD block: off + stash every headless .credentials.json so
#                    even a raw `claude -p` (bypassing the guard) cannot auth.
#   cc.sh unlock     restore the stashed creds (does not by itself enable; run `on`).
#
# Soft (toggle) relies on the guard/skills routing through it. Hard (lock) is
# compliance-independent: no credential => no spend, period.
set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."          # repo root
TEAM_DIR="team"
TOGGLE="$TEAM_DIR/.cc-allow-headless"

# Every credential file a headless CC hand could auth with.
creds() {
  ls hermes-home/claude-code/.credentials.json \
     hermes-home/profiles/*/claude-code/.credentials.json 2>/dev/null
}
stashed() {
  ls hermes-home/claude-code/.credentials.json.disabled \
     hermes-home/profiles/*/claude-code/.credentials.json.disabled 2>/dev/null
}

cmd_status() {
  local t="OFF" l="unlocked"
  [ -f "$TOGGLE" ] && t="ON"
  local n_live n_stash
  n_live=$(creds | wc -l | tr -d ' ')
  n_stash=$(stashed | wc -l | tr -d ' ')
  [ "$n_stash" -gt 0 ] && l="LOCKED ($n_stash creds stashed)"
  echo "headless CC (claude -p):"
  echo "  guard toggle : $t   ($TOGGLE)"
  echo "  credentials  : $l   ($n_live live, $n_stash stashed)"
  if [ "$t" = "ON" ] && [ "$n_live" -gt 0 ]; then
    echo "  => CC hands CAN run and WILL bill the Agent-SDK credit pool."
  else
    echo "  => CC hands BLOCKED. System is one-creator only (brain on LKEAP)."
  fi
}

cmd_on() {
  # restore any stashed creds first
  local f
  for f in $(stashed); do mv -v "$f" "${f%.disabled}"; done
  : > "$TOGGLE"
  echo "✅ headless CC ENABLED."
  echo "⚠️  COST: every dispatcher-spawned 'claude -p' worker now bills the capped"
  echo "    Agent-SDK credit pool at API rates (no rollover, hard-stops when empty)."
  echo "    Run 'cc.sh off' (or 'lock') as soon as the batch is done."
}

cmd_off() {
  rm -f "$TOGGLE"
  echo "✅ headless CC DISABLED (soft). Guard will refuse 'claude -p'."
  echo "   For a compliance-independent hard block, run: cc.sh lock"
}

cmd_lock() {
  rm -f "$TOGGLE"
  local f n=0
  for f in $(creds); do mv -v "$f" "$f.disabled"; n=$((n+1)); done
  echo "🔒 HARD-LOCKED: $n credential file(s) stashed. Even a raw 'claude -p' cannot auth."
  echo "   Restore with: cc.sh unlock   (or 'cc.sh on' which restores + enables)"
}

cmd_unlock() {
  local f n=0
  for f in $(stashed); do mv -v "$f" "${f%.disabled}"; n=$((n+1)); done
  echo "🔓 unlocked: $n credential file(s) restored. (still soft-OFF until 'cc.sh on')"
}

case "${1:-status}" in
  status) cmd_status ;;
  on)     cmd_on ;;
  off)    cmd_off ;;
  lock)   cmd_lock ;;
  unlock) cmd_unlock ;;
  *) echo "usage: cc.sh {status|on|off|lock|unlock}"; exit 64 ;;
esac
