#!/usr/bin/env python3
"""oc_runner/gateway_client.py — Hermes Gateway `/v1` client for `oc run`.

Runner bundles must stay standalone, so this owns its small stdlib-only HTTP
contract instead of importing another component's private files.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request


class GatewayError(RuntimeError):
    code = "gateway-error"


class GatewayNotConfigured(GatewayError):
    code = "gateway-not-configured"


class GatewayUnauthorized(GatewayError):
    code = "gateway-unauthorized"


class GatewayUnreachable(GatewayError):
    code = "gateway-unreachable"


class GatewayInvalid(GatewayError):
    code = "gateway-invalid"


class GatewayNotFound(GatewayError):
    code = "gateway-not-found"


_ID = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}$")
APPROVAL_CHOICES = frozenset({"once", "session", "deny"})
MESSAGE_MODES = frozenset({"steer", "queue"})


def _cfg_get(cfg, *path):
    cur = cfg
    for key in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def configured(cfg=None):
    return bool(str(_cfg_get(cfg or {}, "gateway", "url")
                    or os.environ.get("OC_HERMES_GATEWAY_URL") or "").strip())


def base_url(cfg=None):
    raw = str(_cfg_get(cfg or {}, "gateway", "url")
              or os.environ.get("OC_HERMES_GATEWAY_URL") or "").strip()
    if not raw:
        raise GatewayNotConfigured("Hermes Gateway 未配置(OC_HERMES_GATEWAY_URL 或 runner.gateway.url)")
    url = raw.rstrip("/")
    scheme = urllib.parse.urlsplit(url).scheme.lower()
    if scheme not in ("http", "https"):
        raise GatewayNotConfigured("Gateway URL 必须是 http(s),实得 '%s'" % (scheme or "(无)"))
    return url


def _key(cfg=None):
    return str(_cfg_get(cfg or {}, "gateway", "key")
               or os.environ.get("OC_RUNNER_GATEWAY_KEY")
               or os.environ.get("OC_HERMES_GATEWAY_KEY")
               or os.environ.get("API_SERVER_KEY") or "").strip()


def check_id(value, field="run_id"):
    text = str(value or "").strip()
    if not text or not _ID.match(text):
        raise GatewayInvalid("%s 形状非法" % field)
    return text


def _headers(cfg=None):
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "oc-runner-hermes-acp",
    }
    key = _key(cfg)
    if key:
        headers["Authorization"] = "Bearer %s" % key
    return headers


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _request_raw(method, path, payload=None, timeout=60, cfg=None):
    url = base_url(cfg) + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, headers=_headers(cfg), method=method)
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise GatewayUnauthorized("Gateway 拒绝鉴权(HTTP %d)" % exc.code) from exc
        if exc.code == 404:
            raise GatewayNotFound("Gateway 未找到该资源(HTTP 404)") from exc
        detail = exc.read(2048).decode("utf-8", errors="replace").strip()
        try:
            problem = json.loads(detail or "{}")
            detail = str(problem.get("detail") or problem.get("error") or "").strip()
        except (json.JSONDecodeError, AttributeError):
            detail = ""
        suffix = ":%s" % detail[:300] if detail else ""
        raise GatewayUnreachable("Gateway 返回 HTTP %d%s" % (exc.code, suffix)) from exc
    except urllib.error.URLError as exc:
        raise GatewayUnreachable("够不到 Gateway:%s" % type(exc.reason).__name__) from exc
    except Exception as exc:  # noqa: BLE001
        raise GatewayUnreachable("Gateway 请求失败:%s" % type(exc).__name__) from exc


def _request(method, path, payload=None, timeout=60, cfg=None):
    raw = _request_raw(method, path, payload, timeout=timeout, cfg=cfg)
    try:
        body = json.loads(raw or "{}")
    except json.JSONDecodeError as exc:
        raise GatewayUnreachable("Gateway 返回的不是 JSON") from exc
    if not isinstance(body, dict):
        raise GatewayUnreachable("Gateway 返回的不是 JSON object")
    return body


def _events_from_sse(raw, run_id=None):
    events = []
    status = None
    for block in str(raw or "").replace("\r\n", "\n").split("\n\n"):
        data = "\n".join(line[5:].lstrip() for line in block.split("\n") if line.startswith("data:"))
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
                if key not in {"event", "type", "seq", "run_id", "session_id",
                               "timestamp", "created_at", "terminal"}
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


def health(cfg=None):
    """Probe the configured Gateway before Runner acquires any lease."""
    return _request("GET", "/health", timeout=5, cfg=cfg)


def start_run(message, *, session_id=None, workspace=None, profile=None, model=None,
              provider=None, toolsets=None, metadata=None, attachments=None,
              source="oc-runner", cfg=None):
    if not str(message or "").strip():
        raise GatewayInvalid("message 不能为空")
    payload = {
        "session_id": session_id,
        "input": message,
        "source": source,
        "metadata": dict(metadata or {}),
    }
    # Omitted is semantically distinct from an explicit empty list: the
    # fixed provider profile supplies its native defaults, whereas
    # ``toolsets: []`` asks Hermes for a tool-free run.
    optional = {
        "attachments": list(attachments) if attachments is not None else None,
        "workspace": workspace, "profile": profile, "provider": provider,
        "model": model, "toolsets": list(toolsets) if toolsets is not None else None,
    }
    payload.update({key: value for key, value in optional.items() if value is not None})
    return _request("POST", "/v1/runs", payload, cfg=cfg)


def observe_run(run_id, cursor=None, cfg=None):
    """Poll durable run status without consuming the one-shot SSE queue.

    The upstream ``/events`` endpoint is a single-consumer stream: disconnecting
    removes its queue while the agent keeps running.  A stateless Runner poller
    therefore must use the dedicated ``GET /v1/runs/{id}`` status endpoint.
    ``cursor`` stays in the signature for rolling bundle compatibility.
    """
    rid = check_id(run_id)
    return _request("GET", "/v1/runs/%s" % urllib.parse.quote(rid, safe=""),
                    timeout=15, cfg=cfg)


def get_run(run_id, cfg=None):
    rid = check_id(run_id)
    return _request("GET", "/v1/runs/%s" % urllib.parse.quote(rid, safe=""), timeout=15, cfg=cfg)


def cancel_run(run_id, cfg=None):
    rid = check_id(run_id)
    return _request("POST", "/v1/runs/%s/stop" % urllib.parse.quote(rid, safe=""), {}, timeout=15, cfg=cfg)


def respond_approval(run_id, approval_id, choice, cfg=None):
    rid = check_id(run_id)
    aid = check_id(approval_id, "approval_id")
    value = str(choice or "").strip().lower()
    if value not in APPROVAL_CHOICES:
        raise GatewayInvalid("choice 必须是 %s 之一" % "/".join(sorted(APPROVAL_CHOICES)))
    # api_server scopes its approval registry by run/session, so the public
    # endpoint needs only the run id.  ``approval_id`` remains shape-checked
    # because it is the durable WorkExecution request identity used for fencing/replay.
    return _request("POST", "/v1/runs/%s/approval" %
                    urllib.parse.quote(rid, safe=""),
                    {"choice": value}, timeout=15, cfg=cfg)


def respond_clarify(run_id, clarify_id, response, cfg=None):
    rid = check_id(run_id)
    cid = check_id(clarify_id, "clarify_id")
    text = str(response or "")
    if not text.strip():
        raise GatewayInvalid("response 不能为空")
    return _request("POST", "/v1/runs/%s/clarifications/%s/respond" % (
        urllib.parse.quote(rid, safe=""), urllib.parse.quote(cid, safe="")),
        {"response": text.strip()}, timeout=15, cfg=cfg)


def queue_message(run_id, message, mode="steer", cfg=None):
    """Inject an operator message into a live Gateway run.

    This is a Runner/provider concern, not a business-domain operation.  The
    relay owns the only use of this transport contract so a Gateway change has
    one adaptation point.
    """
    rid = check_id(run_id)
    value = str(mode or "").strip().lower()
    if value not in MESSAGE_MODES:
        raise GatewayInvalid("mode 必须是 %s 之一" % "/".join(sorted(MESSAGE_MODES)))
    text = str(message or "")
    if not text.strip():
        raise GatewayInvalid("message 不能为空")
    return _request("POST", "/v1/runs/%s/messages" % urllib.parse.quote(rid, safe=""),
                    {"message": text, "mode": value}, timeout=15, cfg=cfg)
