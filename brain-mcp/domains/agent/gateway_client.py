"""brain-mcp - native/gateway/gateway_client: the single HTTP exit point for Hermes Gateway's `/v1`
API.

Source of truth: the upstream's own client, `oc-ref-hermes-webui/api/runner_client.py` (157 lines,
which is the contract), plus `docs/rfcs/hermes-run-adapter-contract.md` for the event envelope and
family table.

## Why this file is allowed to open an HTTP client

The anti-corruption rule elsewhere is that Hermes's `kanban_db` transaction surface must be called
in-process, directly -- but that rule is about transaction and run-id semantics, which a CLI or HTTP
call can't provide. Gateway `/v1` is a genuinely remote HTTP API to begin with (the upstream itself
calls it over HTTP), so forcing it into an in-process call would be both pointless and impossible.

The anti-corruption discipline still applies here: this is the only file in all of OC that knows the
shape of `/v1` URLs, so if the upstream changes its routes, this is the only place that needs fixing.
This file never touches any `hermes_cli` symbol -- it's a coupling line entirely separate from
`hermes_native.py`.

## Hardening (copied line-for-line from the upstream runner_client)

- Never follow redirects -- a 3xx Location header could trick the client into sending its Bearer
  token to a different host;
- scheme allowlist (http/https only) -- guards against configuration accidents like
  `file:///etc/passwd`;
- timeouts; anything that isn't JSON, or isn't a JSON object, is always an error, never guessed at.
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

# The single source of truth for the port is `OC_HERMES_GATEWAY_URL` (injected by compose), and
# deliberately has no default here -- there used to be a `DEFAULT_URL` constant hardcoded to 8642
# that nobody actually referenced but that got read as fact anyway, and it directly caused two
# separate investigation briefs to probe the wrong port and waste a full pass.
#
# Topology, as measured on the core machine: Gateway is on 8643; 8642 is occupied by the
# info-interaction-officer gateway. That port is explicitly not published in compose, so only
# containers on the same hermes-net can reach it -- the panel (on the public-facing machine) has no
# physical path to it. That's exactly why this needs to relay through here.

# run_id / approval_id / clarify_id always pass a shape check before being spliced into a URL.
# They end up in the path, and any slack there is an SSRF / path-injection surface.
_ID = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}$")

# Approval options: the upstream supports once|session|always|deny, and the cockpit deliberately never allows `always` --
# it means a persistent cross-session allowlist -- one click would permanently widen access for an agent that has shell.
# The restriction is enforced twice, once in the panel and once here, for defense in depth.
APPROVAL_CHOICES = frozenset({"once", "session", "deny"})
# Interjection modes: steer doesn't interrupt, it injects at the next tool boundary; queue waits until after the current turn.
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
    # Named the same as the hermes-agent side in compose, so one .env file can serve both. Empty means every /v1/* call gets 401.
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
    """Always treats a 3xx response as an error -- never sends the Bearer token to whatever host the Location header points at."""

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
        # Only the status code and type are surfaced; the response body is never echoed back, since it could contain private-domain paths or credential fragments.
        raise GatewayUnreachable("Gateway 返回 HTTP %d" % exc.code) from exc
    except urllib.error.URLError as exc:
        raise GatewayUnreachable("够不到 Gateway:%s" % type(exc.reason).__name__) from exc
    except Exception as exc:  # noqa: BLE001 -- timeouts, socket errors, etc. are all treated as unreachable, without leaking details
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


# -- /v1 endpoints (path shapes match the upstream runner_client verbatim) --------------------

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
    """Pulls events. Handles both the JSON envelope shape and the SSE frame shape the current Hermes
    Gateway uses.

    The timeout is deliberately short (15s): the panel hits this path every 250ms, so hanging is
    worse than failing.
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
        # `always` lands here -- it's a legal upstream value, but the cockpit never allows it.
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
