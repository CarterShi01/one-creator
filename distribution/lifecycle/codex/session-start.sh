#!/usr/bin/env bash
# Codex SessionStart adapter: disclose only the current project's small identity
# delta. Profile/entrypoint bodies stay behind native Skill discovery and load.
set -euo pipefail

SCRIPT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
command -v python3 >/dev/null 2>&1 || exit 0

CONTEXT="$(python3 - "$SCRIPT_ROOT/lib" <<'PY' 2>/dev/null || true
import json
import sys

sys.path.insert(0, sys.argv[1])
try:
    import project_context
    context = project_context.render()
except Exception:
    context = ""
if context:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": context,
    }}, ensure_ascii=False))
PY
)"

[ -n "$CONTEXT" ] && printf '%s\n' "$CONTEXT"
exit 0
