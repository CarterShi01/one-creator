#!/usr/bin/env python3
"""The single ACP execution driver, using the Gateway bridge transport."""
from __future__ import annotations

import copy
import os
import time

from .. import gateway_client as GW
from ..driver import DriverUnavailable, worker_context_text
from ..models import DriverDescriptor, DriverHealth
from ..runlog import RunLog


TERMINAL_DONE = {"run.completed", "done"}
TERMINAL_FAILED = {"run.failed", "error"}
TERMINAL_CANCELLED = {"run.cancelled", "run.canceled"}
HITL_TYPES = {"approval.request", "approval.requested", "clarify.requested"}


def _hitl_request(event, gateway_run_id, card):
    payload = _event_payload(event)
    event_type = str(event.get("type") or payload.get("type") or "")
    permission = (event_type in {"approval.request", "approval.requested", "session/request_permission"}
                  or bool(payload.get("approval_id")) or bool(payload.get("options")))
    request_id = (payload.get("approval_id") or payload.get("clarify_id")
                  or payload.get("request_id") or event.get("event_id") or event.get("seq"))
    options = []
    for raw in payload.get("options") or []:
        if isinstance(raw, dict) and (raw.get("optionId") or raw.get("option_id") or raw.get("kind")):
            option_id = raw.get("optionId") or raw.get("option_id") or raw.get("kind")
            options.append({"optionId": str(option_id), "name": str(raw.get("name") or option_id),
                            "kind": str(raw.get("kind") or "")})
    question = (payload.get("question") or payload.get("summary") or payload.get("command")
                or payload.get("message") or payload.get("reason") or "")
    return {"request_id": str(request_id or ""), "kind": "permission" if permission else "input",
            "question": str(question)[:2000], "options": options,
            "tool_call": payload.get("toolCall") or payload.get("tool_call") or {}, "source": "acp",
            "resume": {"gateway_run_id": str(gateway_run_id), "request_id": str(request_id or "")},
            "card": card.get("id")}


def configured(cfg):
    return GW.configured(cfg)


def health(cfg):
    if not configured(cfg):
        return DriverHealth(False, "ACP endpoint 未配置")
    try:
        observed = GW.health(cfg=cfg)
    except GW.GatewayError as error:
        return DriverHealth(False, "%s:%s" % (error.code, error))
    status = str((observed or {}).get("status") or "").lower()
    if isinstance(observed, dict) and (observed.get("ok") is False
                                      or status in {"error", "failed", "unhealthy", "down"}):
        return DriverHealth(False, "Gateway health 报告 %s" % (status or "ok=false"),
                            detail=observed)
    return DriverHealth(True, detail=observed if isinstance(observed, dict) else {})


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


def _build_prompt(card, context, engine="agent"):
    ctx_text = worker_context_text(context)
    title = card.get("title") or (context.get("title") if isinstance(context, dict) else "") or card.get("id")
    policy = card.get("_tool_policy") if isinstance(card.get("_tool_policy"), dict) else {}
    policy_line = str(policy.get("effective_digest") or "legacy-uncompiled")
    workdir = str(card.get("workdir") or "(missing)")
    return f"""你是 OC runner 通过 {engine} ACP 执行的一次 card run。

规则:
- 只做本卡 scope 内的事。
- 本卡唯一允许访问和修改的仓库根目录是 `{workdir}`。所有文件路径必须相对该目录，或使用该目录内的绝对路径；即使 profile/记忆提到 `/workspace` 或其他旧路径，也不得访问。
- 不要直改 Backlog Card 控制态;完成/失败由 oc runner 通过 OC App REST 回写。
- 运行中需要批准、澄清或设计选择时,使用 Hermes/ACP 原生 approval/clarify 机制,不要在普通正文里等待用户。
- 输出最终结果时给一行 result 和一段可交接给下游卡的 summary。

Card:
- id: {card.get('id')}
- board: {card.get('board')}
- run_id: {card.get('run_id')}
- assignee: {card.get('assignee')}
- title: {title}
- tool_policy: {policy_line}
- workspace: {workdir}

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
    if status not in {"awaiting_approval", "waiting_for_approval",
                      "awaiting_clarify", "awaiting_clarification"}:
        return None
    if status in {"awaiting_approval", "waiting_for_approval"}:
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


def _checkpoint(card, state, *, gateway_run_id="", cursor=None, pending_request_id=None):
    writer = card.get("_checkpoint_fn")
    if callable(writer):
        handle = {}
        if gateway_run_id:
            handle["gateway_run_id"] = gateway_run_id
        if card.get("_workspace"):
            handle["workspace"] = card.get("_workspace")
        return writer(state, external_handle=handle,
                      cursor=cursor, pending_request_id=pending_request_id)
    return {}


def _resume_gateway(card, cfg, log):
    """Return an attachable Gateway run id, or empty when cold start is safe."""
    checkpoint = card.get("_checkpoint")
    if not isinstance(checkpoint, dict):
        return "", None
    handle = checkpoint.get("external_handle")
    handle = handle if isinstance(handle, dict) else {}
    gateway_run_id = str(handle.get("gateway_run_id") or "")
    if not gateway_run_id:
        return "", None
    try:
        current = GW.get_run(gateway_run_id, cfg=cfg)
    except GW.GatewayNotFound:
        log.append("recovery.gone", {"gateway_run_id": gateway_run_id})
        return "", None

    answer = checkpoint.get("pending_answer")
    status = str((current or {}).get("status") or "").lower()
    awaiting = status in {"awaiting_approval", "awaiting_clarify", "awaiting_clarification"}
    if awaiting and isinstance(answer, dict) and not ((answer.get("relay") or {}).get("ok")):
        request_id = str(answer.get("request_id") or checkpoint.get("pending_request_id") or "")
        if answer.get("kind") == "permission":
            choice = {"allow_once": "once", "reject_once": "deny",
                      "reject_always": "deny"}.get(str(answer.get("option_kind") or ""))
            if choice and request_id:
                GW.respond_approval(gateway_run_id, request_id, choice, cfg=cfg)
        elif request_id and str(answer.get("text") or "").strip():
            GW.respond_clarify(gateway_run_id, request_id, answer.get("text"), cfg=cfg)
    log.append("recovery.attached", {"gateway_run_id": gateway_run_id,
                                     "status": (current or {}).get("status")})
    return gateway_run_id, checkpoint.get("cursor")


def run(card, context, cfg, app):
    del app  # Control writes are performed by the enclosing Prefect flow.
    if not configured(cfg):
        raise DriverUnavailable("Hermes Gateway 未配置")

    # 卡自带项目(OC App 侧接的链);拿不到就明说"未知",**不从配置里编一个**。
    project = card.get("project") or "(unknown)"
    log = RunLog(_cfg_get(cfg, "runlog", "dir", default="~/.oc/runlogs"),
                 project=project, board=card.get("board"), card_id=card.get("id"),
                 run_id=card.get("run_id"))
    prompt = _build_prompt(card, context, _cfg_get(cfg, "engine", default="hermes"))
    metadata = {
        "oc": "runner",
        "project": project,
        "board": card.get("board"),
        "card": card.get("id"),
        "kanban_run_id": card.get("run_id"),
        "execution_id": card.get("execution_id"),
    }
    gateway_run_id, cursor = _resume_gateway(card, cfg, log)
    if not gateway_run_id:
        policy = card.get("_tool_policy") if isinstance(card.get("_tool_policy"), dict) else {}
        effective = policy.get("effective") if isinstance(policy, dict) else {}
        effective = effective if isinstance(effective, dict) else {}
        started = GW.start_run(
            prompt,
            profile=card.get("assignee"),
            # ★ 工作区来自**这张卡**(`oc_runner.workdir_for` 按卡的项目查出来的),
            #   而不是配置里的全局一个。改造前是 `gateway.workspace` —— 于是一个
            #   服务多项目的 runner 会把 A 和 B 的卡跑在**同一个目录**里。
            workspace=card.get("workdir") or _cfg_get(cfg, "gateway", "workspace"),
            model=_cfg_get(cfg, "gateway", "model"),
            provider=_cfg_get(cfg, "gateway", "provider"),
            toolsets=effective.get(
                "toolsets", _cfg_get(cfg, "gateway", "toolsets", default=[])),
            metadata=metadata,
            cfg=cfg,
        )
        gateway_run_id = _run_id(started)
        if not gateway_run_id:
            raise DriverUnavailable("Gateway start_run 未返回 run_id")
        cursor = None
        # ``card`` also carries Core-private callables/events (`_checkpoint_fn`,
        # `_cancel_event`).  Never serialize the control object itself into a
        # JSONL log; keep only the stable, non-secret execution identity.
        log.append("run.started", {
            "gateway_run_id": gateway_run_id,
            "card": {key: card.get(key) for key in (
                "id", "title", "board", "run_id", "project", "assignee",
                "execution_id", "workdir") if card.get(key) is not None},
        })
    _checkpoint(card, "running", gateway_run_id=gateway_run_id, cursor=cursor)

    seen = set()
    final_text = []
    started_at = time.time()
    observe_seconds = float(_cfg_get(cfg, "gateway", "observe_seconds", default=2) or 2)
    max_run_seconds = float(_cfg_get(cfg, "gateway", "max_run_seconds", default=3600) or 3600)

    while True:
        cancel_event = card.get("_cancel_event")
        if cancel_event is not None and cancel_event.is_set():
            try:
                GW.cancel_run(gateway_run_id, cfg=cfg)
            except GW.GatewayError as error:
                log.append("gateway.cancel_failed", {"code": error.code, "message": str(error)})
            try:
                _checkpoint(card, "cancelled", gateway_run_id=gateway_run_id, cursor=cursor)
            except DriverUnavailable:
                pass
            log.append("supervisor.cancelled", {"reason": "shutdown-or-lease-renew-failed"})
            return {"sig": "cancelled", "reason": "supervisor cancelled execution",
                    "gateway_run_id": gateway_run_id, "runlog": log.path}
        if time.time() - started_at > max_run_seconds:
            try:
                GW.cancel_run(gateway_run_id, cfg=cfg)
            except GW.GatewayError as error:
                log.append("gateway.cancel_failed", {"code": error.code, "message": str(error)})
            reason = "runner.timeout: ACP run exceeded %ss" % int(max_run_seconds)
            _checkpoint(card, "terminal", gateway_run_id=gateway_run_id, cursor=cursor)
            log.append("run.timeout", {"reason": reason})
            return {"sig": "blocked", "reason": reason, "gateway_run_id": gateway_run_id, "runlog": log.path}

        observed = GW.observe_run(gateway_run_id, cursor, cfg=cfg)
        events = _events(observed)
        if not any(str(event.get("type") or "") in HITL_TYPES for event in events):
            synthetic = _synthetic_hitl_event(observed, gateway_run_id)
            if synthetic:
                events.append(synthetic)
        cursor = _cursor(observed, cursor)
        _checkpoint(card, "running", gateway_run_id=gateway_run_id, cursor=cursor)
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
                request = _hitl_request(event, gateway_run_id, card)
                _checkpoint(card, "waiting_human", gateway_run_id=gateway_run_id,
                            cursor=cursor, pending_request_id=request.get("request_id"))
                log.append("hitl.requested", {"request": request})
                return {
                    "sig": "blocked",
                    "reason": "hitl:%s:%s" % (request["kind"], request.get("question") or request["request_id"]),
                    "hitl_request": request,
                    "gateway_run_id": gateway_run_id,
                    "runlog": log.path,
                }

        terminal = _terminal_from(observed, fresh)
        if terminal == "completed":
            text = "\n".join(t for t in final_text if t).strip()
            if not text:
                text = _event_text(observed).strip()
            result = text.splitlines()[-1][:500] if text else "ACP run completed"
            summary = text[-4000:] if text else result
            _checkpoint(card, "terminal", gateway_run_id=gateway_run_id, cursor=cursor)
            return {"sig": "done", "result": result, "summary": summary,
                    "gateway_run_id": gateway_run_id, "runlog": log.path}
        if terminal in {"failed", "cancelled", "canceled"}:
            reason = "ACP run %s" % terminal
            for event in reversed(fresh):
                text = _event_text(event)
                if text:
                    reason = text[:500]
                    break
            if reason == "ACP run %s" % terminal:
                text = _event_text(observed)
                if text:
                    reason = text[:500]
            _checkpoint(card, "terminal", gateway_run_id=gateway_run_id, cursor=cursor)
            return {"sig": "failed", "reason": reason, "gateway_run_id": gateway_run_id, "runlog": log.path}

        time.sleep(observe_seconds)


class AcpDriver:
    """One configurable ACP lane; adding an executor is configuration only."""

    def __init__(self, name, executor, *, legacy_root=False):
        self.legacy_root = legacy_root
        self.descriptor = DriverDescriptor(
            name=name,
            executor=executor,
            protocol="acp",
            capabilities=frozenset({"observe", "cancel", "permission", "input", "resume"}),
            runnable=True,
        )

    def _lane(self, cfg):
        drivers = cfg.get("drivers") if isinstance(cfg, dict) else None
        lane = drivers.get(self.descriptor.name) if isinstance(drivers, dict) else None
        if isinstance(lane, dict):
            if not self.legacy_root:
                return lane
            merged = copy.deepcopy(lane)
            root_gateway = cfg.get("gateway") if isinstance(cfg, dict) else {}
            gateway = copy.deepcopy(root_gateway if isinstance(root_gateway, dict) else {})
            gateway.update({key: value for key, value in (lane.get("gateway") or {}).items() if value})
            merged["gateway"] = gateway
            return merged
        if self.legacy_root:
            return {
                "enabled": True,
                "transport": "acp",
                "gateway": cfg.get("gateway") if isinstance(cfg, dict) else {},
            }
        return {}

    def configured(self, cfg):
        lane = self._lane(cfg)
        gateway = lane.get("gateway") if isinstance(lane.get("gateway"), dict) else {}
        return (
            lane.get("enabled") is True
            and str(lane.get("transport") or "") == "acp"
            and bool(str(gateway.get("url") or "").strip())
        )

    def _compiled(self, cfg):
        lane = self._lane(cfg)
        out = copy.deepcopy(dict(cfg))
        out["gateway"] = copy.deepcopy(lane.get("gateway") or {})
        out["engine"] = self.descriptor.executor
        out["driver"] = self.descriptor.name
        return out

    def health(self, cfg):
        if not self.configured(cfg):
            return DriverHealth(
                False,
                "%s 默认关闭；需 enabled=true + transport=acp + gateway.url"
                % self.descriptor.name,
            )
        result = health(self._compiled(cfg))
        detail = dict(result.detail or {})
        detail["transport"] = "acp"
        return DriverHealth(result.ready, result.reason, detail=detail)

    def run(self, card, context, cfg, app):
        if not self.configured(cfg):
            raise DriverUnavailable(self.health(cfg).reason)
        return run(card, context, self._compiled(cfg), app)


__all__ = ["AcpDriver"]
