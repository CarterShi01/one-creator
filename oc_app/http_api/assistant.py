"""Authenticated HTTP/SSE adapter for the Resident Hermes assistant."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
import json
import re
from typing import Any
from urllib.parse import parse_qs

from contexture.core.principal import bound

from hermes.instances.conversation.client import (
    AssistantConflict,
    AssistantInvalid,
    AssistantNotConfigured,
    AssistantNotFound,
    AssistantRateLimited,
    AssistantUnauthorized,
    AssistantUnreachable,
)
from oc_app.modules.assistant.api import AssistantAPI
from oc_app.platform.http import BearerAuthenticator, send_json, web_request


_ID = r"[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}"
_MAX_BODY_BYTES = 64 * 1024


async def _json_body(receive: Any) -> dict[str, Any]:
    raw = bytearray()
    while True:
        message = await receive()
        if message.get("type") == "http.disconnect":
            raise asyncio.CancelledError
        if message.get("type") != "http.request":
            continue
        raw.extend(message.get("body") or b"")
        if len(raw) > _MAX_BODY_BYTES:
            raise OverflowError("body_too_large")
        if not message.get("more_body"):
            break
    try:
        value = json.loads(raw or b"{}")
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("invalid_body") from error
    if not isinstance(value, dict):
        raise ValueError("invalid_body")
    return value


def _next(iterator: Iterator[dict]) -> tuple[bool, dict | None]:
    try:
        return True, next(iterator)
    except StopIteration:
        return False, None


async def _sse(send: Any, iterator: Iterator[dict]) -> None:
    await send({
        "type": "http.response.start",
        "status": 200,
        "headers": [
            (b"content-type", b"text/event-stream; charset=utf-8"),
            (b"cache-control", b"no-store"),
            (b"x-accel-buffering", b"no"),
            (b"x-content-type-options", b"nosniff"),
        ],
    })
    try:
        while True:
            try:
                available, event = await asyncio.to_thread(_next, iterator)
            except PermissionError:
                # A live Authorization lookup inside the guarded iterator can
                # terminate a stream immediately after suspension/revocation.
                break
            if not available:
                break
            payload = json.dumps(
                event if isinstance(event, dict) else {"event": "message.raw"},
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode()
            await send({
                "type": "http.response.body",
                "body": b"data: " + payload + b"\n\n",
                "more_body": True,
            })
    finally:
        close = getattr(iterator, "close", None)
        if callable(close):
            close()
    await send({"type": "http.response.body", "body": b"", "more_body": False})


class AssistantHttpApplication:
    def __init__(self, authenticate: BearerAuthenticator, api: AssistantAPI, *,
                 route_prefix: str = "/v1/assistant",
                 display_name: str = "Resident Hermes") -> None:
        self.authenticate = authenticate
        self.api = api
        self.route_prefix = route_prefix.rstrip("/")
        self.display_name = display_name
        prefix = re.escape(self.route_prefix)
        self._session = re.compile(rf"^{prefix}/sessions(?:/({_ID}))?$")
        self._run = re.compile(
            rf"^{prefix}/runs/({_ID})(?:/(events|stop|approval|clarification|messages))?$"
        )

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "/")
        if path != self.route_prefix and not path.startswith(self.route_prefix + "/"):
            return False
        principal = await self.authenticate(web_request(scope))
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        method = str(scope.get("method") or "GET").upper()
        session_match = self._session.fullmatch(path)
        run_match = self._run.fullmatch(path)
        try:
            with bound(principal):
                if method == "GET" and path == self.route_prefix + "/capabilities":
                    value = await self.api.capabilities()
                elif method == "GET" and session_match:
                    session_id = session_match.group(1)
                    value = (
                        await self.api.get_session(session_id)
                        if session_id else await self.api.list_sessions()
                    )
                elif method == "GET" and run_match:
                    run_id, operation = run_match.groups()
                    if operation == "events":
                        values = parse_qs(
                            bytes(scope.get("query_string") or b"").decode("utf-8"),
                            keep_blank_values=False,
                        )
                        cursor = (values.get("cursor") or [None])[0]
                        iterator = iter(await self.api.events(run_id, cursor))
                        await _sse(send, iterator)
                        return True
                    if operation is not None:
                        await send_json(send, 405, {"error": "method_not_allowed"})
                        return True
                    value = await self.api.get_run(run_id)
                elif method == "POST" and path == self.route_prefix + "/turns":
                    body = await _json_body(receive)
                    allowed = {"message", "session_id", "context_ref"}
                    unknown = sorted(set(body) - allowed)
                    if unknown:
                        raise AssistantInvalid(
                            "unsupported assistant fields: " + ", ".join(unknown)
                        )
                    value = await self.api.start_turn(
                        message=body.get("message", ""),
                        session_id=body.get("session_id"),
                        context_ref=body.get("context_ref"),
                    )
                elif method == "POST" and run_match:
                    run_id, operation = run_match.groups()
                    body = await _json_body(receive)
                    if operation == "stop":
                        value = await self.api.stop(run_id)
                    elif operation == "approval":
                        value = await self.api.approve(
                            run_id, body.get("approval_id", ""), body.get("choice", ""),
                        )
                    elif operation == "clarification":
                        value = await self.api.clarify(
                            run_id,
                            body.get("clarification_id", ""),
                            body.get("response", ""),
                        )
                    elif operation == "messages":
                        value = await self.api.message(
                            run_id, body.get("message", ""), body.get("mode", "steer"),
                            body.get("context_ref"),
                        )
                    else:
                        await send_json(send, 405, {"error": "method_not_allowed"})
                        return True
                else:
                    await send_json(send, 404, {"error": "not_found"})
                    return True
        except OverflowError as error:
            await send_json(send, 413, {"error": str(error)})
        except PermissionError as error:
            await send_json(send, 403, {"error": "forbidden", "detail": str(error)})
        except AssistantNotFound:
            await send_json(send, 404, {"error": "assistant_not_found"})
        except AssistantConflict:
            await send_json(send, 409, {"error": "assistant_conflict"})
        except AssistantRateLimited:
            await send_json(send, 429, {"error": "assistant_rate_limited"})
        except (AssistantInvalid, TypeError, ValueError) as error:
            await send_json(send, 422, {
                "error": getattr(error, "code", "assistant_invalid"),
                "detail": str(error),
            })
        except (AssistantNotConfigured, AssistantUnauthorized, AssistantUnreachable) as error:
            await send_json(send, 503, {
                "error": getattr(error, "code", "assistant_unavailable"),
                "detail": f"{self.display_name} is unavailable",
            })
        except Exception as error:
            if getattr(error, "code", None) == "assistant-conflict":
                await send_json(send, 409, {"error": "assistant_conflict"})
            else:
                await send_json(send, 503, {
                    "error": "assistant_unavailable", "detail": type(error).__name__,
                })
        else:
            await send_json(send, 201 if method == "POST" and path.endswith("/turns") else 200, value)
        return True


__all__ = ["AssistantHttpApplication"]
