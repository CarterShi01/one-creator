"""Native Gateway approval gate for oc-cockpit Brain MCP mutations.

This plugin deliberately adapts Hermes' existing approval queue instead of inventing a
second HITL protocol. It is installed and enabled only in the oc-cockpit profile.
"""

from __future__ import annotations

import json
import threading
from typing import Any, Dict, Optional


MUTATIONS = frozenset({
    "cron_create", "cron_delete", "cron_pause", "cron_resume", "cron_run_now", "cron_update",
    "goal_upsert", "project_upsert",
    "kanban_block", "kanban_cancel", "kanban_complete", "kanban_reassign", "kanban_unblock",
    "work_respond",
    "workitem_abandon", "workitem_accept", "workitem_cancel", "workitem_create",
    "workitem_ledger", "workitem_update",
})
_PREFIX = "mcp_brain_mcp_"
_REDACT_KEYS = frozenset({"api_key", "authorization", "password", "secret", "token"})


def _approval_module():
    from tools import approval
    return approval


def _mutation_name(tool_name: str) -> Optional[str]:
    name = str(tool_name or "")
    if not name.startswith(_PREFIX):
        return None
    mutation = name[len(_PREFIX):]
    return mutation if mutation in MUTATIONS else None


def _redact(value: Any, depth: int = 0) -> Any:
    if depth > 5:
        return "<depth-limit>"
    if isinstance(value, dict):
        return {
            str(key): ("<redacted>" if str(key).lower() in _REDACT_KEYS
                       else _redact(item, depth + 1))
            for key, item in list(value.items())[:80]
        }
    if isinstance(value, list):
        return [_redact(item, depth + 1) for item in value[:80]]
    if isinstance(value, str) and len(value) > 1000:
        return value[:1000] + "…"
    return value


def _preview(mutation: str, args: Dict[str, Any]) -> str:
    text = json.dumps(
        {"tool": mutation, "arguments": _redact(args)},
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
    return text if len(text) <= 4000 else text[:4000] + "…"


def _block(reason: str) -> dict:
    return {
        "action": "block",
        "message": "BLOCKED: %s 未获用户原生审批；停止该写操作，不要换工具重试。" % reason,
    }


def _on_pre_tool_call(tool_name: str = "", args: Optional[Dict[str, Any]] = None,
                      **_: Any):
    mutation = _mutation_name(tool_name)
    if mutation is None:
        return None

    approval = _approval_module()
    session_key = approval.get_current_session_key(default="")
    pattern_key = "oc-business-write:%s" % mutation
    if not session_key:
        return _block("缺少 Gateway session")
    if approval.is_approved(session_key, pattern_key):
        return None

    # Pinned adapter boundary: Gateway registers this callback for every /v1/runs turn.
    # Fetch it under the same lock as upstream to avoid racing run teardown.
    lock = getattr(approval, "_lock", threading.Lock())
    callbacks = getattr(approval, "_gateway_notify_cbs", {})
    with lock:
        notify_cb = callbacks.get(session_key)
    if notify_cb is None:
        return _block("当前 run 没有审批回调")

    preview = _preview(mutation, args if isinstance(args, dict) else {})
    decision = approval._await_gateway_decision(
        session_key,
        notify_cb,
        {
            "command": preview,
            "description": "Cockpit 请求写入 OC 业务数据：%s" % mutation,
            "pattern_key": pattern_key,
            "pattern_keys": [pattern_key],
            "risk": "business-mutation",
        },
        surface="oc-cockpit-business",
    )
    choice = decision.get("choice")
    if not decision.get("resolved") or choice in (None, "deny"):
        return _block("写工具 %s" % mutation)
    if choice == "session":
        approval.approve_session(session_key, pattern_key)
    elif choice == "always":
        approval.approve_session(session_key, pattern_key)
        approval.approve_permanent(pattern_key)
        approval.save_permanent_allowlist(approval._permanent_approved)
    # once has no persistence: this exact invocation proceeds once.
    return None


def register(ctx) -> None:
    ctx.register_hook("pre_tool_call", _on_pre_tool_call)
