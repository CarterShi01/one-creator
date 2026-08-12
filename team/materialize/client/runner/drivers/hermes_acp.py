#!/usr/bin/env python3
"""Hermes ACP/Gateway driver for `oc run`."""
from __future__ import annotations

import os
import time

import gateway_client as GW
import hitl
from runlog import RunLog


TERMINAL_DONE = {"run.completed", "done"}
TERMINAL_FAILED = {"run.failed", "error"}
TERMINAL_CANCELLED = {"run.cancelled", "run.canceled"}
HITL_TYPES = {"approval.requested", "clarify.requested"}


class DriverUnavailable(RuntimeError):
    pass


def configured(cfg):
    return GW.configured(cfg)


def _cfg_get(cfg, *path, default=None):
    cur = cfg
    for key in path:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(key)
    return default if cur is None else cur


def _event_payload(event):
    payload = event.get("payload") if isinstance(event, dict) else None
    return payload if isinstance(payload, dict) else {}


def _event_text(event):
    payload = _event_payload(event)
    for key in ("output", "result", "summary", "text", "message", "delta", "error", "reason"):
        value = payload.get(key) if key in payload else event.get(key)
        if value:
            return str(value)
    return ""


def _build_prompt(card, context):
    ctx_text = context.get("context") if isinstance(context, dict) else ""
    title = card.get("title") or (context.get("title") if isinstance(context, dict) else "") or card.get("id")
    return f"""你是 OC runner 通过 Hermes ACP 执行的一次 card run。

规则:
- 只做本卡 scope 内的事。
- 不要改 Kanban 控制态;完成/失败由 oc runner 通过 work_signal 回写。
- 运行中需要批准、澄清或设计选择时,使用 Hermes/ACP 原生 approval/clarify 机制,不要在普通正文里等待用户。
- 输出最终结果时给一行 result 和一段可交接给下游卡的 summary。

Card:
- id: {card.get('id')}
- board: {card.get('board')}
- run_id: {card.get('run_id')}
- assignee: {card.get('assignee')}
- title: {title}

Context:
{ctx_text}
"""


def _run_id(started):
    if not isinstance(started, dict):
        return ""
    if started.get("run_id"):
        return str(started["run_id"])
    run = started.get("run")
    if isinstance(run, dict) and run.get("run_id"):
        return str(run["run_id"])
    return ""


def _events(observed):
    if isinstance(observed, dict) and isinstance(observed.get("events"), list):
        return [event for event in observed["events"] if isinstance(event, dict)]
    return []


def _cursor(observed, old):
    if isinstance(observed, dict) and observed.get("cursor") not in (None, ""):
        return observed.get("cursor")
    events = _events(observed)
    if events:
        seqs = []
        for event in events:
            try:
                seqs.append(int(event.get("seq") or 0))
            except (TypeError, ValueError):
                pass
        if seqs:
            return str(max(seqs))
    return old


def _terminal_from(observed, events):
    status = str((observed or {}).get("status") or "").lower() if isinstance(observed, dict) else ""
    if status in {"completed", "failed", "cancelled", "canceled"}:
        return status
    for event in events:
        kind = str(event.get("type") or "")
        if kind in TERMINAL_DONE:
            return "completed"
        if kind in TERMINAL_FAILED:
            return "failed"
        if kind in TERMINAL_CANCELLED:
            return "cancelled"
    return ""


def _synthetic_hitl_event(observed, gateway_run_id):
    if not isinstance(observed, dict):
        return None
    status = str(observed.get("status") or "").lower()
    if status not in {"awaiting_approval", "awaiting_clarify", "awaiting_clarification"}:
        return None
    if status == "awaiting_approval":
        request_id = observed.get("pending_approval_id") or observed.get("approval_id")
        typ = "approval.requested"
    else:
        request_id = observed.get("pending_clarify_id") or observed.get("pending_clarification_id") or observed.get("clarify_id")
        typ = "clarify.requested"
    payload = {
        "request_id": request_id,
        "question": observed.get("question") or observed.get("summary") or "Hermes Gateway is awaiting human input",
    }
    if typ == "approval.requested" and request_id:
        payload["approval_id"] = request_id
    if typ == "clarify.requested" and request_id:
        payload["clarify_id"] = request_id
    return {"type": typ, "seq": observed.get("cursor") or "status", "run_id": gateway_run_id, "payload": payload}


def run(card, context, cfg, mcp):
    if not configured(cfg):
        raise DriverUnavailable("Hermes Gateway 未配置")

    # the project comes from the card itself; if unavailable, say so plainly rather
    # than inventing one from configuration
    project = card.get("project") or "(unknown)"
    log = RunLog(_cfg_get(cfg, "runlog", "dir", default="~/.oc/runlogs"),
                 project=project, board=card.get("board"), card_id=card.get("id"),
                 run_id=card.get("run_id"))
    prompt = _build_prompt(card, context)
    metadata = {
        "oc": "runner",
        "project": project,
        "board": card.get("board"),
        "card": card.get("id"),
        "kanban_run_id": card.get("run_id"),
    }
    started = GW.start_run(
        prompt,
        profile=card.get("assignee"),
        # The workspace comes from this card's project, not a global configured one
        #   — otherwise a runner serving multiple projects would run cards from two
        #   different projects in the same directory. The global config value is
        #   kept only as a fallback for single-project deployments.
        workspace=card.get("workdir") or _cfg_get(cfg, "gateway", "workspace"),
        model=_cfg_get(cfg, "gateway", "model"),
        provider=_cfg_get(cfg, "gateway", "provider"),
        toolsets=_cfg_get(cfg, "gateway", "toolsets", default=[]),
        metadata=metadata,
        cfg=cfg,
    )
    gateway_run_id = _run_id(started)
    if not gateway_run_id:
        raise DriverUnavailable("Gateway start_run 未返回 run_id")
    log.append("run.started", {"gateway_run_id": gateway_run_id, "card": card})

    cursor = None
    seen = set()
    final_text = []
    started_at = time.time()
    observe_seconds = float(_cfg_get(cfg, "gateway", "observe_seconds", default=2) or 2)
    max_run_seconds = float(_cfg_get(cfg, "gateway", "max_run_seconds", default=3600) or 3600)

    while True:
        alive = mcp.call("work_alive", {
            "task_id": card.get("id"),
            "run_id": card.get("run_id"),
            "board": card.get("board"),
        })
        if isinstance(alive, dict) and alive.get("alive") is False:
            try:
                GW.cancel_run(gateway_run_id, cfg=cfg)
            except GW.GatewayError as error:
                log.append("gateway.cancel_failed", {"code": error.code, "message": str(error)})
            log.append("kanban.cancelled", alive)
            return {"sig": "cancelled", "gateway_run_id": gateway_run_id, "runlog": log.path}

        if time.time() - started_at > max_run_seconds:
            try:
                GW.cancel_run(gateway_run_id, cfg=cfg)
            except GW.GatewayError as error:
                log.append("gateway.cancel_failed", {"code": error.code, "message": str(error)})
            reason = "runner.timeout: Hermes ACP run exceeded %ss" % int(max_run_seconds)
            mcp.call("work_signal", {
                "task_id": card.get("id"), "run_id": card.get("run_id"),
                "sig": "blocked", "reason": reason, "board": card.get("board"),
            })
            log.append("run.timeout", {"reason": reason})
            return {"sig": "blocked", "reason": reason, "gateway_run_id": gateway_run_id, "runlog": log.path}

        observed = GW.observe_run(gateway_run_id, cursor, cfg=cfg)
        events = _events(observed)
        if not any(str(event.get("type") or "") in HITL_TYPES for event in events):
            synthetic = _synthetic_hitl_event(observed, gateway_run_id)
            if synthetic:
                events.append(synthetic)
        cursor = _cursor(observed, cursor)
        fresh = []
        for event in events:
            key = (event.get("run_id") or gateway_run_id, event.get("seq"), event.get("type"))
            if key in seen:
                continue
            seen.add(key)
            fresh.append(event)
            log.append("event", event)
            text = _event_text(event)
            if text:
                final_text.append(text)

        for event in fresh:
            if str(event.get("type") or "") in HITL_TYPES:
                request = hitl.request_from_event(event, gateway_run_id=gateway_run_id, card=card)
                result = hitl.project(mcp, card, request)
                log.append("hitl.projected", {"request": request, "signal": result})
                return {
                    "sig": "blocked",
                    "reason": "hitl:%s:%s" % (request["kind"], request.get("question") or request["request_id"]),
                    "gateway_run_id": gateway_run_id,
                    "runlog": log.path,
                }

        terminal = _terminal_from(observed, fresh)
        if terminal == "completed":
            text = "\n".join(t for t in final_text if t).strip()
            result = text.splitlines()[-1][:500] if text else "Hermes ACP run completed"
            summary = text[-4000:] if text else result
            signal = mcp.call("work_signal", {
                "task_id": card.get("id"), "run_id": card.get("run_id"),
                "sig": "done", "result": result, "summary": summary, "board": card.get("board"),
            })
            log.append("work_signal.done", signal)
            return {"sig": "done", "result": result, "gateway_run_id": gateway_run_id, "runlog": log.path}
        if terminal in {"failed", "cancelled", "canceled"}:
            reason = "Hermes ACP run %s" % terminal
            for event in reversed(fresh):
                text = _event_text(event)
                if text:
                    reason = text[:500]
                    break
            signal = mcp.call("work_signal", {
                "task_id": card.get("id"), "run_id": card.get("run_id"),
                "sig": "failed", "reason": reason, "board": card.get("board"),
            })
            log.append("work_signal.failed", signal)
            return {"sig": "failed", "reason": reason, "gateway_run_id": gateway_run_id, "runlog": log.path}

        time.sleep(observe_seconds)
