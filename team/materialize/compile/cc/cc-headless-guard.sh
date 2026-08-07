#!/usr/bin/env bash
# cc-headless-guard.sh — manual gate for headless Claude Code (`claude -p`).
#
# ⚠️ BILLING PREMISE CORRECTED 2026-08-07 (see cc.sh's own 2026-08-05 correction note,
# which this file used to contradict): the "separate capped credit pool" story below is
# DEAD — Anthropic reversed that change on 2026-06-15 and `claude -p` still draws from the
# interactive subscription. **This is NOT why the gate stays default-OFF.**
#
# The reason it stays default-OFF is a DIFFERENT, UNRESOLVED question that cc.sh's header
# flags explicitly: subscription OAuth may only be used inside Claude Code / Claude.ai, and
# a dispatcher spawning headless `claude -p` may or may not count as the "third-party agent
# driving the model with your subscription credentials" that got cut off in 2026-03/04.
# cc.sh's own header says "do not treat this comment as a compliance conclusion" — so this
# guard is left as a manual, founder-flipped switch until that's actually resolved, not
# flipped to default-permissive as part of context-tax cleanup (docs/design/
# hand-oc-contact-surface.md P0#7 scoped this down for exactly this reason).
#
# Wiring: team/hands.yaml invoke.local calls this instead of raw `claude`, and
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
⛔ headless Claude Code (`claude -p`) is DISABLED by default.
   Not a cost gate (that premise was reversed 2026-06-15 — see cc.sh header) but an
   unresolved compliance question: does a dispatcher-spawned `claude -p` count as the
   "third-party agent driving the model with your subscription credentials" restricted
   to inside Claude Code / Claude.ai? cc.sh's own header says this isn't settled — so
   this stays a manual, founder-flipped switch until it is.

   To allow headless CC for one batch (the manual one-creator↔cc switch):
       team/materialize/compile/cc/cc.sh on        # enable
       team/materialize/compile/cc/cc.sh off       # disable again when done
       team/materialize/compile/cc/cc.sh status    # check state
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
