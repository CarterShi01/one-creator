"""Private stdlib HTTP client for Hermes Gateway's interactive run API."""

from __future__ import annotations

import json
import os
import posixpath
import re
import urllib.error
import urllib.parse
import urllib.request

from ..domain import AgentRunInvalid, AgentRunProviderError


class GatewayError(AgentRunProviderError):
    code = "gateway-error"


class GatewayNotConfigured(GatewayError):
    code = "gateway-not-configured"


class GatewayUnauthorized(GatewayError):
    code = "gateway-unauthorized"


class GatewayUnreachable(GatewayError):
    code = "gateway-unreachable"


class GatewayInvalid(AgentRunInvalid):
    code = "gateway-invalid"


class GatewayNotFound(GatewayError):
    code = "gateway-not-found"


_ID = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}$")
_PROJECT_TARGET = re.compile(
    r"^project://(?P<slug>[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?)$"
)
APPROVAL_CHOICES = frozenset({"once", "session", "deny"})
MESSAGE_MODES = frozenset({"steer", "queue"})


def _resident_context(metadata: dict) -> tuple[str, str | None]:
    """Compile OC-authorized routing metadata into Hermes-native run context.

    The browser cannot supply instructions, workspace, profile or toolsets.  OC App
    first authorizes ``action_target_ref`` and only this adapter translates it into
    the resident provider's context.  That keeps Cockpit an ingress, not a second
    agent identity or a capability selector.
    """
    target = str(metadata.get("action_target_ref") or "").strip()
    instructions = (
        "You are the resident One-Creator Hermes agent. This run entered through "
        "Cockpit Action and must use the same Provider Home, SOUL, memories, "
        "sessions and full configured tool plane as Hermes WebUI. Fulfil all three "
        "resident responsibilities when relevant: external interaction, scheduled "
        "trigger/cron management, and resident agent runs. Use OC App as the "
        "business/global truth source; use shell and files to inspect execution "
        "reality before making claims."
    )
    if target:
        instructions += f" The authenticated Cockpit target is {target}."

    match = _PROJECT_TARGET.fullmatch(target)
    if match is None:
        return instructions, None
    root = os.environ.get("OC_HERMES_WORKSPACE_ROOT", "/workspace").strip()
    if not root.startswith("/"):
        raise GatewayNotConfigured("OC_HERMES_WORKSPACE_ROOT 必须是绝对路径")
    workspace = posixpath.join(posixpath.normpath(root), match.group("slug"))
    instructions += (
        f" Inspect the selected project's materialized workspace at {workspace} "
        "before proposing or applying project changes."
    )
    return instructions, workspace


def base_url() -> str:
    raw = os.environ.get("OC_HERMES_GATEWAY_URL", "").strip()
    if not raw:
        raise GatewayNotConfigured("Hermes Gateway 未配置(OC_HERMES_GATEWAY_URL)")
    url = raw.rstrip("/")
    scheme = urllib.parse.urlsplit(url).scheme.lower()
    if scheme not in {"http", "https"}:
        raise GatewayNotConfigured("Hermes Gateway URL 必须是 http(s)")
    return url


def _key() -> str:
    return str(
        os.environ.get("OC_HERMES_GATEWAY_KEY")
        or os.environ.get("API_SERVER_KEY")
        or ""
    ).strip()


def check_id(value: object, field: str = "run_id") -> str:
    text = str(value or "").strip()
    if not text or not _ID.match(text):
        raise GatewayInvalid(f"{field} 形状非法")
    return text


def _headers() -> dict[str, str]:
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "oc-app-hermes-integration",
    }
    key = _key()
    if key:
        headers["Authorization"] = "Bearer " + key
    return headers


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _request_raw(method: str, path: str, payload=None, *, timeout: int = 60) -> str:
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        base_url() + path, data=data, headers=_headers(), method=method
    )
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        if error.code in {401, 403}:
            raise GatewayUnauthorized(f"Gateway 拒绝鉴权(HTTP {error.code})") from error
        if error.code == 404:
            raise GatewayNotFound("Gateway 未找到该资源(HTTP 404)") from error
        raise GatewayUnreachable(f"Gateway 返回 HTTP {error.code}") from error
    except urllib.error.URLError as error:
        raise GatewayUnreachable(f"够不到 Gateway:{type(error.reason).__name__}") from error
    except Exception as error:
        raise GatewayUnreachable(f"Gateway 请求失败:{type(error).__name__}") from error


def _request(method: str, path: str, payload=None, *, timeout: int = 60) -> dict:
    raw = _request_raw(method, path, payload, timeout=timeout)
    try:
        body = json.loads(raw or "{}")
    except json.JSONDecodeError as error:
        raise GatewayUnreachable("Gateway 返回的不是 JSON") from error
    if not isinstance(body, dict):
        raise GatewayUnreachable("Gateway 返回的不是 JSON object")
    return body


def start_run(message: str, *, session_id=None, metadata=None) -> dict:
    if not str(message or "").strip():
        raise GatewayInvalid("message 不能为空")
    stable_metadata = dict(metadata or {})
    instructions, workspace = _resident_context(stable_metadata)
    payload = {
        "session_id": session_id,
        "input": message,
        "source": "oc-cockpit",
        "metadata": stable_metadata,
        "instructions": instructions,
    }
    if workspace is not None:
        payload["workspace"] = workspace
    return _request("POST", "/v1/runs", payload)


def get_run(run_id: str) -> dict:
    run_id = check_id(run_id)
    return _request("GET", f"/v1/runs/{urllib.parse.quote(run_id, safe='')}", timeout=15)


def events_request(run_id: str) -> urllib.request.Request:
    run_id = check_id(run_id)
    return urllib.request.Request(
        base_url() + f"/v1/runs/{urllib.parse.quote(run_id, safe='')}/events",
        headers={**_headers(), "Accept": "text/event-stream"},
        method="GET",
    )


def open_events(request: urllib.request.Request):
    return urllib.request.build_opener(_NoRedirect).open(request, timeout=3600)


def cancel_run(run_id: str) -> dict:
    run_id = check_id(run_id)
    return _request("POST", f"/v1/runs/{urllib.parse.quote(run_id, safe='')}/stop", {}, timeout=15)


def respond_approval(run_id: str, approval_id: str, choice: str) -> dict:
    run_id, _ = check_id(run_id), check_id(approval_id, "approval_id")
    choice = str(choice or "").strip().lower()
    if choice not in APPROVAL_CHOICES:
        raise GatewayInvalid("choice 必须是 %s 之一" % "/".join(sorted(APPROVAL_CHOICES)))
    return _request(
        "POST", f"/v1/runs/{urllib.parse.quote(run_id, safe='')}/approval",
        {"choice": choice}, timeout=15,
    )


def respond_clarify(run_id: str, clarify_id: str, response: str) -> dict:
    run_id, clarify_id = check_id(run_id), check_id(clarify_id, "clarify_id")
    text = str(response or "").strip()
    if not text:
        raise GatewayInvalid("response 不能为空")
    return _request(
        "POST",
        f"/v1/runs/{urllib.parse.quote(run_id, safe='')}/clarifications/"
        f"{urllib.parse.quote(clarify_id, safe='')}/respond",
        {"response": text}, timeout=15,
    )


def queue_message(run_id: str, message: str, mode: str = "steer") -> dict:
    run_id = check_id(run_id)
    mode = str(mode or "").strip().lower()
    if mode not in MESSAGE_MODES:
        raise GatewayInvalid("mode 必须是 %s 之一" % "/".join(sorted(MESSAGE_MODES)))
    text = str(message or "").strip()
    if not text:
        raise GatewayInvalid("message 不能为空")
    return _request(
        "POST", f"/v1/runs/{urllib.parse.quote(run_id, safe='')}/messages",
        {"message": text, "mode": mode}, timeout=15,
    )


class HermesAgentRuntime:
    """AgentRuntime adapter over the Hermes Gateway wire protocol."""

    def start(self, message: str, *, session_id: str | None, metadata: dict) -> dict:
        return start_run(message, session_id=session_id, metadata=metadata)

    def get(self, run_id: str) -> dict:
        return get_run(run_id)

    def events(self, run_id: str):
        request = events_request(run_id)
        with open_events(request) as response:
            lines: list[str] = []
            for raw in response:
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if not line:
                    if lines:
                        text = "\n".join(lines)
                        try:
                            yield json.loads(text)
                        except json.JSONDecodeError:
                            yield {"event": "message.raw", "raw": text}
                        lines = []
                elif line.startswith("data:"):
                    lines.append(line[5:].lstrip())
            if lines:
                text = "\n".join(lines)
                try:
                    yield json.loads(text)
                except json.JSONDecodeError:
                    yield {"event": "message.raw", "raw": text}

    def cancel(self, run_id: str) -> dict:
        return cancel_run(run_id)

    def approve(self, run_id: str, approval_id: str, choice: str) -> dict:
        return respond_approval(run_id, approval_id, choice)

    def clarify(self, run_id: str, clarify_id: str, response: str) -> dict:
        return respond_clarify(run_id, clarify_id, response)

    def message(self, run_id: str, text: str, mode: str) -> dict:
        return queue_message(run_id, text, mode)

    def dispatch_schedule(self, job_id: str) -> dict:
        from oc_app.platform.connectors import hermes_schedule
        return hermes_schedule.run_now(job_id)

    def schedule_status(self, job_id: str | None = None) -> dict:
        from oc_app.platform.connectors import hermes_schedule
        return hermes_schedule.status(job_id)


__all__ = [
    "GatewayError", "GatewayInvalid", "GatewayNotConfigured", "GatewayNotFound",
    "GatewayUnauthorized", "GatewayUnreachable", "cancel_run", "check_id",
    "events_request", "get_run", "open_events", "queue_message",
    "respond_approval", "respond_clarify", "start_run", "HermesAgentRuntime",
]
