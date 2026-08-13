"""brain-mcp · native/gateway/gateway_client — Hermes Gateway `/v1` 的**唯一** HTTP 出口。

真相源:上游自己的客户端 `oc-ref-hermes-webui/api/runner_client.py`(157 行,它就是契约)
+ `docs/rfcs/hermes-run-adapter-contract.md`(事件封套与家族表)。

## 为什么这里可以开 HTTP client(ADR 0033 没被破)

ADR 0033 的纪律是「Hermes 的 **`kanban_db` 事务面**必须进程内直调」—— 那条讲的是
**事务与 run-id 语义**,CLI/HTTP 给不了。Gateway `/v1` 本来就是个**远程 HTTP API**
(上游自己也是 HTTP 调它),硬做成进程内没有意义也做不到。

反腐层纪律照旧:**全 OC 只有本文件认识 `/v1` 的 URL 形状**,上游改路由只修这一处。
本文件**不碰任何 `hermes_cli` 符号** —— 与 `hermes_native.py` 是两条独立的耦合线。

## 加固(逐条照抄上游 runner_client)

· **禁跟随重定向** —— 3xx Location 能把 Bearer token 骗到别的 host 去;
· scheme 白名单(只 http/https)—— 防 `file:///etc/passwd` 这类配置事故;
· 超时;非 JSON / 非 object 一律报错,不猜。
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from gateway_errors import (
    GatewayInvalid,
    GatewayNotConfigured,
    GatewayNotFound,
    GatewayUnauthorized,
    GatewayUnreachable,
)

# 端口的唯一真相是 `OC_HERMES_GATEWAY_URL`(compose 注入),这里**不留默认值** ——
# 曾有一个写死 8642 的 `DEFAULT_URL` 常量,没人引用却被当成事实读,
# 直接害得两份探测 brief 都探错端口、白跑一轮(见 2026-08-03-agent-relay-deploy/002 §A2)。
#
# 拓扑事实(核心机 2026-08-03 实测):Gateway 在 **8643**,8642 被
# info-interaction-officer gateway 占用。该端口 compose 明写**不发布** →
# 只有同在 hermes-net 的容器够得到,panel(公网机)物理够不到。这正是要中继的原因。

# run_id / approval_id / clarify_id 一律先过形状闸再拼进 URL。
# 它们要进路径,松一格就是一个 SSRF/路径注入面。
_ID = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}$")

# 审批选项的**语义**属于持有 pending approval 的 Gateway。这里只校验安全 token 形状，
# 不复制一份会随 runtime 演进而漂移的 Cockpit 闭集；当前 WebUI 的已知值是
# once|session|always|deny，但事件明确提供什么，客户端就只能回什么。
_APPROVAL_CHOICE = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")
# 插话模式:steer = 不打断,下一个工具边界注入;queue = 排到本轮之后。
MESSAGE_MODES = frozenset({"steer", "queue"})

# Gateway 的 /events 是一次性消费的 SSE queue，并不支持 cursor。Brain 必须成为
# 唯一消费者，把事件落入一个有界、可重放的进程内 journal；否则 Panel 每次轮询
# 都会重新抢占同一个 queue，而且 urllib.response.read() 要等整轮结束才返回。
_JOURNAL_LIMIT = 4000
_JOURNAL_TTL_SECONDS = 3600
_JOURNAL_LOCK = threading.RLock()
_JOURNAL_CONDITION = threading.Condition(_JOURNAL_LOCK)
_JOURNALS = {}

_EVENT_ALIASES = {
    "approval.request": "approval.requested",
    "approval.responded": "approval.resolved",
}
_STATUS_ALIASES = {
    "waiting_for_approval": "awaiting_approval",
    "stopping": "cancelling",
    "started": "running",
}
_TERMINAL_EVENT_STATUS = {
    "run.completed": "completed",
    "done": "completed",
    "run.failed": "failed",
    "error": "failed",
    "run.cancelled": "cancelled",
    "run.canceled": "cancelled",
}


def configured():
    return bool(str(os.environ.get("OC_HERMES_GATEWAY_URL") or "").strip())


def base_url():
    raw = str(os.environ.get("OC_HERMES_GATEWAY_URL") or "").strip()
    if not raw:
        raise GatewayNotConfigured("Hermes Gateway 未配置(OC_HERMES_GATEWAY_URL)")
    url = raw.rstrip("/")
    scheme = urllib.parse.urlsplit(url).scheme.lower()
    if scheme not in ("http", "https"):
        raise GatewayNotConfigured("Gateway URL 必须是 http(s),实得 '%s'" % (scheme or "(无)"))
    return url


def _key():
    # 与 compose 里 hermes-agent 侧同名,便于一份 .env 供两边。空 → /v1/* 全 401。
    return str(os.environ.get("OC_HERMES_GATEWAY_KEY")
               or os.environ.get("API_SERVER_KEY") or "").strip()


def check_id(value, field="run_id"):
    text = str(value or "").strip()
    if not text or not _ID.match(text):
        raise GatewayInvalid("%s 形状非法" % field)
    return text


def _headers():
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "oc-brain-mcp-gateway-relay",
    }
    key = _key()
    if key:
        headers["Authorization"] = "Bearer %s" % key
    return headers


def _status(value):
    text = str(value or "").strip()
    return _STATUS_ALIASES.get(text, text or None)


def _new_journal():
    return {
        "events": [],
        "next_seq": 1,
        "status": "running",
        "terminal": False,
        "started": False,
        "submitted_approvals": set(),
        "error": None,
        "updated_at": time.time(),
    }


def _journal(run_id):
    with _JOURNAL_LOCK:
        return _JOURNALS.setdefault(run_id, _new_journal())


def _sweep_journals(now=None):
    cutoff = (time.time() if now is None else now) - _JOURNAL_TTL_SECONDS
    with _JOURNAL_LOCK:
        stale = [rid for rid, journal in _JOURNALS.items()
                 if journal["terminal"] and journal["updated_at"] < cutoff]
        for rid in stale:
            _JOURNALS.pop(rid, None)


def _normalize_event(item, run_id, seq):
    if not isinstance(item, dict):
        item = {"event": "message.raw", "raw": item}
    event = dict(item)
    kind = str(event.get("type") or event.get("event") or "message.raw")
    kind = _EVENT_ALIASES.get(kind, kind)
    event["type"] = kind
    event["event"] = kind
    event["seq"] = seq
    event.setdefault("run_id", run_id)
    # Gateway 的一次性 SSE 没有可重放事件 ID。Brain journal 既然拥有下游
    # cursor，就同时给每条事件一个稳定、可审计的 ID；重放时不会随连接变化。
    event["event_id"] = "%s:%s" % (run_id, seq)
    if event.get("timestamp") is not None and event.get("created_at") is None:
        event["created_at"] = event["timestamp"]
    if "payload" not in event:
        event["payload"] = {
            key: value for key, value in event.items()
            if key not in {
                "event", "type", "seq", "event_id", "run_id", "session_id",
                "timestamp", "created_at", "terminal",
            }
        }
    payload = event["payload"] if isinstance(event["payload"], dict) else {}
    if kind == "approval.requested":
        # Gateway 本身按 run/session FIFO 解审批，不提供 approval_id。这里生成的 ID
        # 是 Cockpit 的所有权/幂等句柄；回写时只校验形状，不把它伪装成上游路径。
        payload.setdefault("approval_id", "approval_%s" % seq)
        event["approval_id"] = payload["approval_id"]
    terminal_status = _TERMINAL_EVENT_STATUS.get(kind)
    if terminal_status:
        event["terminal"] = True
    return event, terminal_status


def _append_event(run_id, item):
    with _JOURNAL_CONDITION:
        journal = _JOURNALS.setdefault(run_id, _new_journal())
        event, terminal_status = _normalize_event(item, run_id, journal["next_seq"])
        journal["next_seq"] += 1
        journal["events"].append(event)
        if len(journal["events"]) > _JOURNAL_LIMIT:
            journal["events"] = journal["events"][-_JOURNAL_LIMIT:]
        if event["type"] == "approval.requested":
            journal["status"] = "awaiting_approval"
        elif event["type"] == "approval.resolved":
            journal["status"] = "running"
        elif event["type"] == "clarify.requested":
            journal["status"] = "awaiting_clarify"
        elif event["type"] == "clarify.resolved":
            journal["status"] = "running"
        if terminal_status:
            journal["status"] = terminal_status
            journal["terminal"] = True
        journal["error"] = None
        journal["updated_at"] = time.time()
        _JOURNAL_CONDITION.notify_all()
        return event


def _record_stream_error(run_id, exc):
    with _JOURNAL_CONDITION:
        journal = _JOURNALS.setdefault(run_id, _new_journal())
        # 不保存 URL/响应体，只保存异常类型，避免 journal 变成秘密旁路。
        journal["error"] = "Gateway SSE 中断:%s" % type(exc).__name__
        journal["updated_at"] = time.time()
        _JOURNAL_CONDITION.notify_all()


def _iter_sse(response):
    """Yield decoded JSON data frames without buffering the response body."""
    data_lines = []
    for raw_line in response:
        line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
        if not line:
            if data_lines:
                data = "\n".join(data_lines)
                try:
                    yield json.loads(data)
                except json.JSONDecodeError:
                    yield {"event": "message.raw", "raw": data}
                data_lines = []
            continue
        if line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    if data_lines:
        data = "\n".join(data_lines)
        try:
            yield json.loads(data)
        except json.JSONDecodeError:
            yield {"event": "message.raw", "raw": data}


def _pump_run_events(run_id):
    rid = check_id(run_id)
    request = urllib.request.Request(
        base_url() + "/v1/runs/%s/events" % urllib.parse.quote(rid, safe=""),
        headers={**_headers(), "Accept": "text/event-stream"},
        method="GET",
    )
    try:
        # SSE is a run-lifetime connection; a normal tool call can be quiet for minutes.
        # A short HTTP timeout would tear down the only consumer and make the journal lie.
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=3600) as response:
            for item in _iter_sse(response):
                _append_event(rid, item)
        with _JOURNAL_LOCK:
            ended_terminal = _JOURNALS.get(rid, {}).get("terminal", False)
        if not ended_terminal:
            _record_stream_error(rid, EOFError("Gateway SSE ended before terminal event"))
    except Exception as exc:  # noqa: BLE001 -- 后台线程不能把异常泄到调用线程
        _record_stream_error(rid, exc)
    finally:
        with _JOURNAL_CONDITION:
            journal = _JOURNALS.setdefault(rid, _new_journal())
            journal["updated_at"] = time.time()
            _JOURNAL_CONDITION.notify_all()


def _ensure_pump(run_id):
    rid = check_id(run_id)
    _sweep_journals()
    with _JOURNAL_LOCK:
        journal = _JOURNALS.setdefault(rid, _new_journal())
        if journal["started"] or journal["terminal"]:
            return
        journal["started"] = True
    threading.Thread(
        target=_pump_run_events,
        args=(rid,),
        name="oc-gateway-sse-%s" % rid[-12:],
        daemon=True,
    ).start()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """3xx 一律当错误 —— 别把 Bearer 送到 Location 指的那台机上去。"""

    def redirect_request(self, *args, **kwargs):
        return None


def _request_raw(method, path, payload=None, timeout=60):
    url = base_url() + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, headers=_headers(), method=method)
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise GatewayUnauthorized(
                "Gateway 拒绝鉴权(HTTP %d)—— API_SERVER_KEY 多半为空" % exc.code) from exc
        if exc.code == 404:
            raise GatewayNotFound("Gateway 未找到该资源(HTTP 404)") from exc
        # ★ 只出状态码与类型,**不回显响应体** —— 它可能带私域路径或凭证片段。
        raise GatewayUnreachable("Gateway 返回 HTTP %d" % exc.code) from exc
    except urllib.error.URLError as exc:
        raise GatewayUnreachable("够不到 Gateway:%s" % type(exc.reason).__name__) from exc
    except Exception as exc:  # noqa: BLE001 -- 超时/socket 等一律归为不可达,不泄细节
        raise GatewayUnreachable("Gateway 请求失败:%s" % type(exc).__name__) from exc
    return raw


def _request(method, path, payload=None, timeout=60):
    raw = _request_raw(method, path, payload, timeout)
    try:
        body = json.loads(raw or "{}")
    except json.JSONDecodeError as exc:
        raise GatewayUnreachable("Gateway 返回的不是 JSON") from exc
    if not isinstance(body, dict):
        raise GatewayUnreachable("Gateway 返回的不是 JSON object")
    return body


def _events_from_sse(raw, run_id=None):
    """Parse Hermes Gateway's SSE event stream into the JSON-envelope shape.

    The currently deployed Gateway returns `data: {...}` frames, not
    `{"events":[...]}`. Downstream still needs stable seq/type/payload fields.
    """
    events = []
    status = None
    for block in str(raw or "").replace("\r\n", "\n").split("\n\n"):
        data = "\n".join(line[5:].lstrip() for line in block.split("\n")
                         if line.startswith("data:"))
        if not data:
            continue
        try:
            item = json.loads(data)
        except json.JSONDecodeError:
            item = {"event": "message.raw", "raw": data}
        if not isinstance(item, dict):
            item = {"event": "message.raw", "raw": item}
        item, terminal_status = _normalize_event(item, run_id, len(events) + 1)
        status = terminal_status or status
        events.append(item)
    return {"events": events, "cursor": None, "status": status}


# ── /v1 端点(路径形状与上游 runner_client 逐字一致)────────────────────────────

def start_run(message, session_id=None, workspace=None, profile=None,
              model=None, provider=None, toolsets=None, metadata=None,
              attachments=None, source="oc-cockpit"):
    if not str(message or "").strip():
        raise GatewayInvalid("message 不能为空")
    payload = {
        "session_id": session_id,
        # Hermes Gateway's /v1/runs contract calls this field `input`.
        # Keep the MCP-facing argument named `message` because that is the UI intent.
        "input": message,
        "source": source,
        "metadata": dict(metadata or {}),
    }
    # 缺省必须是“用该固定 profile 的配置”，不是显式空值。尤其 toolsets=[] 在
    # Gateway 里意味着 tool-free run，过去 `list(None or [])` 会把默认能力静默清零。
    optional = {
        "attachments": list(attachments) if attachments is not None else None,
        "workspace": workspace,
        "profile": profile,
        "provider": provider,
        "model": model,
        "toolsets": list(toolsets) if toolsets is not None else None,
    }
    payload.update({key: value for key, value in optional.items() if value is not None})
    result = _request("POST", "/v1/runs", payload)
    run_id = result.get("run_id")
    if run_id:
        rid = check_id(run_id)
        with _JOURNAL_LOCK:
            journal = _JOURNALS.setdefault(rid, _new_journal())
            journal["status"] = _status(result.get("status")) or "running"
        _ensure_pump(rid)
    return result


def observe_run(run_id, cursor=None):
    """从 Brain journal 拉取 cursor 之后的事件。

    Browser/Panel 可以高频重连，但 Gateway SSE 永远只有后台 pump 这一个消费者。
    cursor 是最后已见 seq；journal 截断后会从当前最早保留事件继续，绝不回退。
    """
    rid = check_id(run_id)
    try:
        after = int(cursor or 0)
    except (TypeError, ValueError) as exc:
        raise GatewayInvalid("cursor 必须是非负整数") from exc
    if after < 0:
        raise GatewayInvalid("cursor 必须是非负整数")
    _ensure_pump(rid)
    with _JOURNAL_CONDITION:
        journal = _JOURNALS[rid]
        if not any(event["seq"] > after for event in journal["events"]) \
                and not journal["terminal"] and not journal["error"]:
            _JOURNAL_CONDITION.wait(timeout=0.2)
        events = [event for event in journal["events"] if event["seq"] > after]
        if not events and journal["error"] and not journal["terminal"]:
            raise GatewayUnreachable(journal["error"])
        next_cursor = str(events[-1]["seq"] if events else after)
        return {
            "events": events,
            "cursor": next_cursor,
            "status": journal["status"],
        }


def get_run(run_id):
    rid = check_id(run_id)
    body = _request("GET", "/v1/runs/%s" % urllib.parse.quote(rid, safe=""), timeout=15)
    body["status"] = _status(body.get("status"))
    with _JOURNAL_LOCK:
        journal = _JOURNALS.get(rid)
        if journal:
            if journal["events"]:
                body["last_event_id"] = journal["events"][-1]["event_id"]
            pending = next((event for event in reversed(journal["events"])
                            if event["type"] == "approval.requested"), None)
            resolved = next((event for event in reversed(journal["events"])
                             if event["type"] == "approval.resolved"), None)
            if pending and (not resolved or resolved["seq"] < pending["seq"]):
                body["pending_approval_id"] = pending.get("approval_id")
    return body


def cancel_run(run_id):
    rid = check_id(run_id)
    return _request("POST", "/v1/runs/%s/stop" % urllib.parse.quote(rid, safe=""), {}, timeout=15)


def respond_approval(run_id, approval_id, choice):
    rid = check_id(run_id)
    aid = check_id(approval_id, "approval_id")
    value = str(choice or "").strip().lower()
    if not _APPROVAL_CHOICE.match(value):
        raise GatewayInvalid("choice 形状非法")
    # Gateway upstream resolves a FIFO queue and has no approval_id path segment.
    # Brain's generated handle therefore has to be checked here, or replaying a stale
    # button could approve a later prompt in the same run.
    with _JOURNAL_LOCK:
        journal = _JOURNALS.get(rid)
        events = journal.get("events", []) if journal else []
        pending = next((event for event in reversed(events)
                        if event["type"] == "approval.requested"), None)
        resolved = next((event for event in reversed(events)
                         if event["type"] == "approval.resolved"), None)
        if not pending or (resolved and resolved["seq"] > pending["seq"]):
            raise GatewayInvalid("当前 run 没有待审批请求")
        if pending.get("approval_id") != aid:
            raise GatewayInvalid("approval_id 不是当前待审批请求")
        submitted = journal["submitted_approvals"]
        if aid in submitted:
            raise GatewayInvalid("该审批已提交")
        submitted.add(aid)
    # 上游审批是 run/session FIFO，真实端点没有 approval_id 路径段。
    try:
        return _request("POST", "/v1/runs/%s/approval" % urllib.parse.quote(rid, safe=""),
                        {"choice": value}, timeout=15)
    except Exception:
        with _JOURNAL_LOCK:
            if journal:
                journal["submitted_approvals"].discard(aid)
        raise


def respond_clarify(run_id, clarify_id, response):
    rid = check_id(run_id)
    cid = check_id(clarify_id, "clarify_id")
    text = str(response or "")
    if not text.strip():
        raise GatewayInvalid("response 不能为空")
    return _request(
        "POST",
        "/v1/runs/%s/clarifications/%s/respond" % (
            urllib.parse.quote(rid, safe=""),
            urllib.parse.quote(cid, safe=""),
        ),
        {"response": text.strip()},
        timeout=15,
    )


def queue_message(run_id, message, mode="steer"):
    rid = check_id(run_id)
    value = str(mode or "").strip().lower()
    if value not in MESSAGE_MODES:
        raise GatewayInvalid("mode 必须是 %s 之一" % "/".join(sorted(MESSAGE_MODES)))
    if not str(message or "").strip():
        raise GatewayInvalid("message 不能为空")
    return _request("POST", "/v1/runs/%s/messages" % urllib.parse.quote(rid, safe=""),
                    {"message": message, "mode": value}, timeout=15)
