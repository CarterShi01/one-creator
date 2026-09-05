"""Fail-closed OC MCP boundary for the Team Hermes instance."""

from __future__ import annotations

import json
import sys


_PREFIXES = ("mcp__oc_app__", "mcp_oc_app_")
_CONTEXTURE = {
    "contexture_open", "contexture_invoke", "contexture_invoke_read_only",
}


def decision(payload: dict) -> dict | None:
    """Allow Team Role refs and reject every other OC MCP operation."""
    tool_name = str(payload.get("tool_name") or "")
    prefix = next((value for value in _PREFIXES if tool_name.startswith(value)), "")
    if not prefix:
        return None
    operation = tool_name[len(prefix):]
    if operation not in _CONTEXTURE:
        return {"action": "block", "message": (
            "Team Hermes can use only the complete Contexture subtree rooted "
            "at team, including roster Roles and team/ops. Open a fixed team "
            "ref instead of discovering other OC resources.")}
    tool_input = payload.get("tool_input")
    ref = str(tool_input.get("ref") or "") if isinstance(tool_input, dict) else ""
    if ref == "team" or ref.startswith("team/"):
        return None
    return {"action": "block", "message": (
        "This Team Hermes instance accepts only Contexture refs at team or "
        "below team; use a fixed Team or TeamOps ref.")}


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        result = decision(payload)
    except Exception as error:
        print(json.dumps({"action": "block", "message":
            "Team Role scope guard failed: " + str(error)[:160]}))
        return 2
    if result is not None:
        print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["decision"]
