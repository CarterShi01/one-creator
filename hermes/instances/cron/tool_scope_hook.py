"""Fail-closed OC MCP boundary for unattended Cron turns."""

from __future__ import annotations

import json
import sys


_PREFIXES = ("mcp__oc_app__", "mcp_oc_app_")
_CONTEXTURE = {
    "contexture_open", "contexture_invoke", "contexture_invoke_read_only",
}
_ROOTS = ("team", "work")


def decision(payload: dict) -> dict | None:
    """Allow Team governance and Work Tasks through Contexture only."""
    tool_name = str(payload.get("tool_name") or "")
    prefix = next((value for value in _PREFIXES if tool_name.startswith(value)), "")
    if not prefix:
        return None
    operation = tool_name[len(prefix):]
    if operation not in _CONTEXTURE:
        return {"action": "block", "message": (
            "Cron Hermes uses OC capabilities through Contexture. Open a fixed "
            "team or work Role instead of calling another OC MCP tool directly.")}
    tool_input = payload.get("tool_input")
    ref = str(tool_input.get("ref") or "") if isinstance(tool_input, dict) else ""
    if any(ref == root or ref.startswith(root + "/") for root in _ROOTS):
        return None
    return {"action": "block", "message": (
        "Cron Hermes currently accepts only Contexture refs rooted at team or "
        "work. Scheduled jobs must declare a fixed Role path.")}


def main() -> int:
    try:
        result = decision(json.load(sys.stdin))
    except Exception as error:
        print(json.dumps({"action": "block", "message":
            "Cron Role scope guard failed: " + str(error)[:160]}))
        return 2
    if result is not None:
        print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["decision"]
