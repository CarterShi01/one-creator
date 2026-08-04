"""brain-mcp · native/gateway/gateway_events — 事件封套校验与整形(纯函数)。

原则:**原样透传,不发明第二套词汇。** 上游 RFC 已经定了封套与家族表
(`docs/rfcs/hermes-run-adapter-contract.md`),座舱再造一套映射只会多一处漂移点。

这一层只做三件事:
  ① **封套校验** —— `seq` / `type` 缺了就是坏事件,丢掉比让下游猜好;
  ② **未知 type 标记而非丢弃** —— 上游加事件时座舱不该静默变瞎,但也不能假装认识;
  ③ **体积封顶** —— 单事件 payload 有上限。tool 输出可以是一整个文件,不封顶
     会让一次 observe 拖垮整条 SSE。

★ **不做**内容过滤。payload 里是 agent 的真实输出(token/工具结果),
它就是用户要看的东西;在这里裁它等于替用户决定他能看多少。
浏览器侧当**不可信数据**渲染(React 默认转义),那是那一层的职责。
"""

# 上游 RFC 的事件家族闭集(`hermes-run-adapter-contract.md` §Event Families)。
KNOWN_TYPES = frozenset({
    "run.started", "status",
    "token.delta",
    "reasoning.delta", "reasoning.done",
    "progress",
    "tool.started", "tool.updated", "tool.done",
    "approval.requested", "approval.resolved",
    "clarify.requested", "clarify.resolved",
    "title.updated",
    "usage.updated", "usage.final",
    "error", "done",
    # Deployed Hermes Gateway SSE names observed on core 2026-08-03.
    "message.delta", "reasoning.available", "run.completed",
    "run.failed", "run.cancelled", "run.canceled", "message.raw",
    # Core live probe 2026-08-04 observed Gateway emits this spelling for
    # completed tool calls. Keep it visible and non-unknown end to end.
    "tool.completed",
})

# 同 RFC §Reconnect Metadata。
RUN_STATUS = frozenset({
    "queued", "running", "awaiting_approval", "awaiting_clarify", "paused",
    "cancelling", "cancelled", "failed", "completed", "expired",
    # 实际部署的 Gateway 起 run 时回 `{"run_id": …, "status": "started"}`
    # (核心机 2026-08-03 实测,见 `2026-08-03-agent-relay-deploy/002-core-report.md` §A4)。
    # 漏了它 → `shape_run` 把每次 start 的状态都判成 `unknown`。不致命(不会误判终态),
    # 但闭集少一个**已经观测到**的值,等于闭集在说谎。
    "started",
})

# 单事件 payload 上限(序列化后字节)。tool.done 可能带一整个文件。
MAX_PAYLOAD_BYTES = 64 * 1024
# 单次 observe 返回的事件条数上限 —— 重放一个长 run 时别一次吐十万条。
MAX_EVENTS = 500


def run_status(raw):
    """run 状态 → 闭集。认不出就是 `unknown`(**不猜**,也不填 running)。"""
    value = str(raw or "").strip().lower()
    return value if value in RUN_STATUS else "unknown"


def _payload(raw):
    """payload 原样透传,只封顶。非 dict 一律包成 `{"value": …}`,保持下游形状稳定。"""
    import json
    body = raw if isinstance(raw, dict) else ({} if raw is None else {"value": raw})
    try:
        encoded = json.dumps(body, ensure_ascii=False)
    except (TypeError, ValueError):
        return {"_unserializable": True}
    if len(encoded.encode("utf-8")) <= MAX_PAYLOAD_BYTES:
        return body
    # 截断要**看得见** —— 悄悄截断会让人以为工具就输出了这么多。
    return {"_truncated": True, "_bytes": len(encoded.encode("utf-8")),
            "preview": encoded[:4096]}


def shape_event(raw):
    """一条事件 → 出境封套。坏事件返回 `None`(调用方丢弃)。"""
    item = raw if isinstance(raw, dict) else None
    if item is None:
        return None
    kind = str(item.get("type") or "").strip()
    seq = item.get("seq")
    if not kind or not isinstance(seq, (int, float)) or isinstance(seq, bool):
        # 没有 type 或没有单调序号 = 无法去重、无法排序,留着只会污染下游。
        return None
    shaped = {
        "event_id": str(item.get("event_id") or "")[:128] or None,
        "seq": int(seq),
        "run_id": str(item.get("run_id") or "")[:128] or None,
        "session_id": str(item.get("session_id") or "")[:128] or None,
        "type": kind[:64],
        "created_at": item.get("created_at") if isinstance(item.get("created_at"), (int, float)) else None,
        "terminal": bool(item.get("terminal")),
        "payload": _payload(item.get("payload")),
    }
    if kind not in KNOWN_TYPES:
        # ★ 标记而非丢弃:上游加了新事件,座舱要能看见"有我不认识的东西",
        #   而不是安静地少显示一块。
        shaped["unknown"] = True
    return shaped


def shape_observe(raw):
    """`GET /v1/runs/{id}/events` 的响应 → 出境形状。

    cursor 原样透传 —— 它是上游的不透明句柄,座舱**不解析、不构造**。
    """
    body = raw if isinstance(raw, dict) else {}
    items = body.get("events")
    events = []
    if isinstance(items, list):
        for item in items[:MAX_EVENTS]:
            shaped = shape_event(item)
            if shaped is not None:
                events.append(shaped)
    cursor = body.get("cursor")
    return {
        "events": events,
        "cursor": str(cursor)[:256] if cursor not in (None, "") else None,
        # 上游可能把 status 一并带回;带了就透传,没带就是 None(**不猜**)。
        "status": run_status(body.get("status")) if body.get("status") else None,
        "truncated": isinstance(items, list) and len(items) > MAX_EVENTS,
    }


def shape_run(raw):
    """`GET /v1/runs/{id}` 的响应 → 重连元数据(RFC §Reconnect Metadata)。"""
    body = raw if isinstance(raw, dict) else {}
    controls = body.get("active_controls")
    return {
        "run_id": str(body.get("run_id") or "")[:128] or None,
        "session_id": str(body.get("session_id") or "")[:128] or None,
        "status": run_status(body.get("status")),
        "last_event_id": str(body.get("last_event_id") or "")[:128] or None,
        "terminal_state": str(body.get("terminal_state") or "")[:64] or None,
        "active_controls": [str(c)[:64] for c in controls][:16] if isinstance(controls, list) else [],
        "pending_approval_id": str(body.get("pending_approval_id") or "")[:128] or None,
        "pending_clarify_id": str(body.get("pending_clarify_id") or "")[:128] or None,
    }
