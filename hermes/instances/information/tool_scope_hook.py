"""Fail-closed OC MCP boundary for Information Hermes."""

from __future__ import annotations

import json
import sys


_PREFIXES = ("mcp__oc_app__", "mcp_oc_app_")
_CONTEXTURE = {"contexture_open", "contexture_invoke", "contexture_invoke_read_only"}
_ROOTS = ("information", "team", "goal", "project", "work", "notebook", "memory")


def decision(payload: dict) -> dict | None:
    tool_name = str(payload.get("tool_name") or "")
    prefix = next((value for value in _PREFIXES if tool_name.startswith(value)), "")
    if not prefix:
        return None
    if tool_name[len(prefix):] not in _CONTEXTURE:
        return {"action": "block", "message": "Information Hermes may use OC App only through Contexture."}
    tool_input = payload.get("tool_input")
    ref = str(tool_input.get("ref") or "") if isinstance(tool_input, dict) else ""
    if any(ref == root or ref.startswith(root + "/") for root in _ROOTS):
        return None
    return {"action": "block", "message": (
        "Information Hermes may open Information and the Team/Goal/Project/Work/Notebook/Memory "
        "subtrees needed by InfoInteractionOfficer; this ref is outside that scope."
    )}


def main() -> int:
    try:
        result = decision(json.load(sys.stdin))
    except Exception as error:
        print(json.dumps({"action": "block", "message": "Information scope guard failed: " + str(error)[:160]}))
        return 2
    if result is not None:
        print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["decision"]
