#!/usr/bin/env python3
"""oc_runner/hitl.py — 把 ACP 的待人请求**交给大脑**投影,不在这里拼格式。

## 为什么这个文件比改造前薄得多

改造前它自己拼 `OC_HITL_REQUEST` marker + JSON、自己 `kanban_comment` + 状态写入。
后果是**格式住在 runner 私有模块里**:座舱侧没有任何东西认识它,
而 `pending → resolved` 的状态判定压根没实现(只写在 `/next` 的提示词里)。
那破了创始人 2026-08-06 定的不变式:

> **真相源只有一个(Storage Work Unit 的 Backlog Card NOTES);交互触发点有两个 —— 各种手,以及 oc-cockpit。**

现在:runner 只**描述**这条请求(问题、选项、续跑句柄),
`block-card(question=…)` 一次调用，格式与状态机全在 WorkExecution。
**一份实现，两个面读同一份。**

## 形状照抄 ACP

`session/request_permission` 的 `options: [{optionId, name, kind}]` 原样带走,
`kind ∈ allow_once|allow_always|reject_once|reject_always`。
runner **不翻译**它 —— 翻成 Hermes Gateway 的 `once/deny` 是大脑侧 relay 那一层的事,
在这里翻会变成第二个翻译点。
"""
from __future__ import annotations


def _payload(event):
    if isinstance(event, dict):
        payload = event.get("payload")
        return payload if isinstance(payload, dict) else event
    return {}


def _options(payload):
    """取 ACP 的 options;拿不到就交空,由大脑侧套默认闭集(默认只有一处)。"""
    out = []
    for raw in (payload.get("options") or []):
        if not isinstance(raw, dict):
            continue
        opt_id = raw.get("optionId") or raw.get("option_id") or raw.get("kind")
        if not opt_id:
            continue
        out.append({"optionId": str(opt_id),
                    "name": str(raw.get("name") or opt_id),
                    "kind": str(raw.get("kind") or "")})
    return out


def request_from_event(event, *, gateway_run_id, card):
    """ACP 事件 → ``block-card`` 的结构化待人项入参。

    `kind` 只有两类(与大脑侧一致,也与 ACP 一致 —— ACP 没有独立的 clarify RPC):
    `permission` = `session/request_permission`;`input` = 一轮结束等用户说话。
    """
    payload = _payload(event)
    etype = str(event.get("type") or payload.get("type") or "")
    is_permission = (etype in ("approval.request", "approval.requested",
                               "session/request_permission")
                     or bool(payload.get("approval_id")) or bool(payload.get("options")))
    kind = "permission" if is_permission else "input"
    request_id = (payload.get("approval_id") or payload.get("clarify_id")
                  or payload.get("request_id") or event.get("event_id") or event.get("seq"))
    question = (payload.get("question") or payload.get("summary") or payload.get("command")
                or payload.get("message") or payload.get("reason") or "")
    tool_call = payload.get("toolCall") or payload.get("tool_call") or {}
    return {
        "request_id": str(request_id or ""),
        "kind": kind,
        "question": str(question or "")[:2000],
        "options": _options(payload),
        "tool_call": tool_call if isinstance(tool_call, dict) else {},
        "source": "acp",
        # 不透明续跑句柄:大脑侧 relay 用它判断 live run 还在不在、往哪 respond。
        "resume": {"gateway_run_id": str(gateway_run_id or ""),
                   "request_id": str(request_id or "")},
    }


def project(mcp, card, request):
    """一次 ``block-card`` 落地。**不再自己写 comment** —— 见模块 docstring。"""
    return mcp.call("work-execution/block-card", {
        "card_id": card.get("id"),
        "run_id": card.get("run_id"),
        "board": card.get("board"),
        "reason": "runner.hitl:%s" % request.get("kind", "input"),
        "question": request.get("question"),
        "options": request.get("options"),
        "tool_call": request.get("tool_call"),
        "kind": request.get("kind"),
        "source": request.get("source"),
        "request_id": request.get("request_id"),
        "resume": request.get("resume"),
        "runner_id": card.get("_runner_id"),
    })
