#!/usr/bin/env bash
# cc-headless-guard.sh — cost gate for headless Claude Code (`claude -p`).
#
# WHY: after Anthropic's 2026-06-15 billing change, *programmatic* Claude usage
# (`claude -p`, Agent SDK, CI) no longer draws from the interactive subscription
# pool — it bills against a separate, capped monthly credit at full API rates,
# and HARD-STOPS when exhausted. So every dispatcher-spawned `claude -p` worker
# now costs real money. This guard makes headless CC OFF-by-default; the founder
# flips it on manually for a batch (the manual one-creator↔cc switch).
#
# Wiring: team/engines.yaml invoke.local calls this instead of raw `claude`, and
# the brain skills (implement-with-claude-code / autonomous-ai-agents/claude-code)
# are instructed to route through it. Toggle lives under team/ (mounted into the
# agent container), so the in-container guard sees it.
#
# Behaviour:
#   ENABLED  (env OC_CC_HEADLESS=1  OR  file team/.cc-allow-headless exists)
#       -> exec the real `claude` with all args (a manual/approved run proceeds).
#   DISABLED (default)
#       -> refuse, explain, exit 3. NEVER invokes claude => zero API spend.
set -uo pipefail

SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEAM_DIR="$(cd "$SELF_DIR/.." && pwd)"           # .../team
TOGGLE="$TEAM_DIR/.cc-allow-headless"

enabled=0
[ "${OC_CC_HEADLESS:-0}" = "1" ] && enabled=1
[ -f "$TOGGLE" ] && enabled=1

if [ "$enabled" -ne 1 ]; then
  cat >&2 <<'MSG'
⛔ headless Claude Code (`claude -p`) is DISABLED for cost control.
   Since 2026-06-15, programmatic `claude -p` bills against the capped Agent-SDK
   credit pool at full API rates (Max 5x $100 / 20x $200, no rollover, hard stop).
   This run was BLOCKED — no API call was made, no credit was spent.

   To allow headless CC for one batch (the manual one-creator↔cc switch):
       team/scripts/cc.sh on        # enable
       team/scripts/cc.sh off       # disable again when done
       team/scripts/cc.sh status    # check state
   Or per-invocation:  OC_CC_HEADLESS=1 <command>
MSG
  exit 3
fi

REAL="${OC_REAL_CLAUDE:-$(command -v claude 2>/dev/null || true)}"
if [ -z "$REAL" ] || [ "$REAL" = "${BASH_SOURCE[0]}" ]; then
  echo "cc-headless-guard: real 'claude' binary not found on PATH (set OC_REAL_CLAUDE)" >&2
  exit 127
fi
exec "$REAL" "$@"
