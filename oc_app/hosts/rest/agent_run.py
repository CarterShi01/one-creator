"""Authenticated OC App REST surface for interactive Hermes Agent Runs."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs

from contexture.web import WebRequest

from oc_app.hosts.authentication import BearerAuthenticator
from oc_app.modules.agent_run.api import AgentRunAPI, AgentRunActor



_RUN = r"[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}"
_PATH = re.compile(rf"^/v1/agent-runs/({_RUN})(?:/(events|cancel|approval|clarify|message))?$")
_MAX_BODY = 64 * 1024


async def _json(send: Any, status: int, value: object) -> None:
    body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
    await send({
        "type": "http.response.start", "status": status,
        "headers": [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"cache-control", b"no-store"),
            (b"content-length", str(len(body)).encode()),
        ],
    })
    await send({"type": "http.response.body", "body": body})


def _headers(scope: dict) -> dict[str, str]:
    return {
        bytes(key).decode("latin-1").lower(): bytes(value).decode("latin-1")
        for key, value in scope.get("headers") or ()
    }


def _request(scope: dict) -> WebRequest:
    return WebRequest(
        method=str(scope.get("method") or "GET").upper(),
        path=str(scope.get("path") or "/"),
        headers=_headers(scope),
        query={
            key: tuple(values) for key, values in parse_qs(
                bytes(scope.get("query_string") or b"").decode("utf-8"),
                keep_blank_values=True,
            ).items()
        },
    )


async def _body(receive: Any) -> dict:
    raw = bytearray()
    while True:
        message = await receive()
        if message.get("type") != "http.request":
            continue
        raw.extend(message.get("body") or b"")
        if len(raw) > _MAX_BODY:
            raise ValueError("body_too_large")
        if not message.get("more_body"):
            break
    try:
        value = json.loads(raw or b"{}")
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("invalid_body") from error
    if not isinstance(value, dict):
        raise ValueError("invalid_body")
    return value


@dataclass(slots=True)
class HermesRunHttpApplication:
    authenticate: BearerAuthenticator
    api: AgentRunAPI

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            raise RuntimeError("HermesRunHttpApplication supports ASGI http scopes")
        principal = await self.authenticate(_request(scope))
        if principal is None:
            await _json(send, 401, {"error": "unauthorized"})
            return
        actor = AgentRunActor(
            subject=principal.subject,
            founder="oc:founder" in principal.scopes or bool(principal.claims.get("founder")),
            allowed_projects=tuple(principal.claims.get("projects") or ()),
        )
        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        match = _PATH.fullmatch(path)
        try:
            if method == "GET":
                if match is None:
                    await _json(send, 404, {"error": "not_found"})
                    return
                run_id, operation = match.groups()
                if operation == "events":
                    query = parse_qs(bytes(scope.get("query_string") or b"").decode("utf-8"))
                    cursor = (query.get("cursor") or [None])[0]
                    await _json(send, 200, self.api.observe(run_id, cursor, actor=actor))
                    return
                if operation is None:
                    await _json(send, 200, self.api.status(run_id, actor=actor))
                    return
                await _json(send, 405, {"error": "method_not_allowed"})
                return

            if method != "POST":
                await _json(send, 405, {"error": "method_not_allowed"})
                return
            try:
                body = await _body(receive)
            except ValueError as error:
                await _json(send, 413 if str(error) == "body_too_large" else 400,
                            {"error": str(error)})
                return
            if path == "/v1/agent-runs":
                message = body.get("message")
                if not isinstance(message, str) or not message.strip():
                    await _json(send, 400, {"error": "invalid_message"})
                    return
                result = self.api.start(
                    message,
                    session_id=body.get("session_id") if isinstance(body.get("session_id"), str) else None,
                    action_target_ref=body.get("action_target_ref")
                    if isinstance(body.get("action_target_ref"), str) else None,
                    actor=actor,
                )
                await _json(send, 201, result)
                return
            if match is None:
                await _json(send, 404, {"error": "not_found"})
                return
            run_id, operation = match.groups()
            if operation == "cancel":
                result = self.api.cancel(run_id, actor=actor)
            elif operation == "approval":
                result = self.api.approve(
                    run_id, body.get("approval_id", ""), body.get("choice", ""),
                    actor=actor,
                )
            elif operation == "clarify":
                result = self.api.clarify(
                    run_id, body.get("clarify_id", ""), body.get("response", ""),
                    actor=actor,
                )
            elif operation == "message":
                result = self.api.message(
                    run_id, body.get("message", ""), body.get("mode", "steer"),
                    actor=actor,
                )
            else:
                await _json(send, 405, {"error": "method_not_allowed"})
                return
            await _json(send, 200, {"ok": True, "result": result})
        except PermissionError as error:
            await _json(send, 403, {"error": "forbidden", "detail": str(error)})
        except ValueError as error:
            await _json(send, 400, {"error": getattr(error, "code", "gateway-invalid"),
                                    "detail": str(error)})
        except RuntimeError as error:
            await _json(send, 502, {"error": getattr(error, "code", "gateway-error"),
                                    "detail": str(error)})
        except Exception as error:
            await _json(send, 502, {
                "error": "gateway-runtime-unavailable", "detail": type(error).__name__,
            })


__all__ = ["HermesRunHttpApplication"]
