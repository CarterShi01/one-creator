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

# 审批选项:上游支持 once|session|always|deny,**座舱刻意不放行 `always`** ——
# 它写的是跨会话持久 allowlist,一次点击永久放宽一台有 shell 的 agent。
# 收窄在 panel 与这里各做一次(纵深),见设计文档 §4.2。
APPROVAL_CHOICES = frozenset({"once", "session", "deny"})
# 插话模式:steer = 不打断,下一个工具边界注入;queue = 排到本轮之后。
MESSAGE_MODES = frozenset({"steer", "queue"})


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
        item = dict(item)
        item.setdefault("seq", len(events) + 1)
        if item.get("event") and not item.get("type"):
            item["type"] = item["event"]
        if item.get("timestamp") is not None and item.get("created_at") is None:
            item["created_at"] = item["timestamp"]
        if run_id and not item.get("run_id"):
            item["run_id"] = run_id
        if "payload" not in item:
            item["payload"] = {
                key: value for key, value in item.items()
                if key not in {
                    "event", "type", "seq", "run_id", "session_id",
                    "timestamp", "created_at", "terminal",
                }
            }
        kind = str(item.get("type") or "")
        if kind in {"run.completed", "done"}:
            status = "completed"
            item["terminal"] = True
        elif kind in {"run.failed", "error"}:
            status = "failed"
            item["terminal"] = True
        elif kind in {"run.cancelled", "run.canceled"}:
            status = "cancelled"
            item["terminal"] = True
        events.append(item)
    return {"events": events, "cursor": None, "status": status}


# ── /v1 端点(路径形状与上游 runner_client 逐字一致)────────────────────────────

def start_run(message, session_id=None, workspace=None, profile=None,
              model=None, provider=None, toolsets=None, metadata=None,
              attachments=None, source="oc-cockpit"):
    if not str(message or "").strip():
        raise GatewayInvalid("message 不能为空")
    return _request("POST", "/v1/runs", {
        "session_id": session_id,
        # Hermes Gateway's /v1/runs contract calls this field `input`.
        # Keep the MCP-facing argument named `message` because that is the UI intent.
        "input": message,
        "attachments": list(attachments or []),
        "workspace": workspace,
        "profile": profile,
        "provider": provider,
        "model": model,
        "toolsets": list(toolsets or []),
        "source": source,
        "metadata": dict(metadata or {}),
    })


def observe_run(run_id, cursor=None):
    """拉事件。兼容 JSON envelope 与当前 Hermes Gateway 的 SSE 帧。

    超时刻意短(15s):这是被 panel 每 250ms 打一次的热路径,挂住比失败更糟。
    """
    rid = check_id(run_id)
    query = ""
    if cursor not in (None, ""):
        query = "?cursor=" + urllib.parse.quote(str(cursor), safe="")
    raw = _request_raw("GET", "/v1/runs/%s/events%s" % (
        urllib.parse.quote(rid, safe=""), query), timeout=15)
    try:
        body = json.loads(raw or "{}")
        if isinstance(body, dict):
            return body
    except json.JSONDecodeError:
        pass
    return _events_from_sse(raw, run_id=rid)


def get_run(run_id):
    rid = check_id(run_id)
    return _request("GET", "/v1/runs/%s" % urllib.parse.quote(rid, safe=""), timeout=15)


def cancel_run(run_id):
    rid = check_id(run_id)
    return _request("POST", "/v1/runs/%s/stop" % urllib.parse.quote(rid, safe=""), {}, timeout=15)


def respond_approval(run_id, approval_id, choice):
    rid = check_id(run_id)
    aid = check_id(approval_id, "approval_id")
    value = str(choice or "").strip().lower()
    if value not in APPROVAL_CHOICES:
        # `always` 落在这里 —— 它是上游的合法值,但**座舱不放行**。
        raise GatewayInvalid("choice 必须是 %s 之一" % "/".join(sorted(APPROVAL_CHOICES)))
    return _request("POST", "/v1/runs/%s/approvals/%s/respond" % (
        urllib.parse.quote(rid, safe=""), urllib.parse.quote(aid, safe="")),
        {"choice": value}, timeout=15)


def respond_clarify(run_id, clarify_id, response):
    rid = check_id(run_id)
    cid = check_id(clarify_id, "clarify_id")
    text = str(response or "")
    if not text.strip():
        raise GatewayInvalid("response 不能为空")
    return _request("POST", "/v1/runs/%s/clarifications/%s/respond" % (
        urllib.parse.quote(rid, safe=""), urllib.parse.quote(cid, safe="")),
        {"response": text}, timeout=15)


def queue_message(run_id, message, mode="steer"):
    rid = check_id(run_id)
    value = str(mode or "").strip().lower()
    if value not in MESSAGE_MODES:
        raise GatewayInvalid("mode 必须是 %s 之一" % "/".join(sorted(MESSAGE_MODES)))
    if not str(message or "").strip():
        raise GatewayInvalid("message 不能为空")
    return _request("POST", "/v1/runs/%s/messages" % urllib.parse.quote(rid, safe=""),
                    {"message": message, "mode": value}, timeout=15)
