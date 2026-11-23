"""Authenticated Human HTTP adapter for the Message application contract."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any
from urllib.parse import parse_qs

from contexture.core.principal import bound

from oc_app.modules.automation.inbox.api import InboxAPI, MessageConflict
from oc_app.platform.http import BearerAuthenticator, send_json, web_request


_MESSAGE_PATH = re.compile(
    r"^/v1/messages(?:/(msg_[0-9a-f]{24})(?:/(read|snooze|acknowledge))?)?$"
)
_MAX_BODY_BYTES = 16 * 1024


async def _json_body(receive: Any) -> dict[str, Any]:
    raw = bytearray()
    while True:
        event = await receive()
        if event.get("type") != "http.request":
            continue
        raw.extend(event.get("body") or b"")
        if len(raw) > _MAX_BODY_BYTES:
            raise OverflowError("body_too_large")
        if not event.get("more_body"):
            break
    try:
        value = json.loads(raw or b"{}")
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("invalid_body") from error
    if not isinstance(value, dict):
        raise ValueError("invalid_body")
    return value


class MessageHttpApplication:
    def __init__(self, authenticate: BearerAuthenticator, api: InboxAPI) -> None:
        self.authenticate = authenticate
        self.api = api

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "/")
        if path != "/v1/messages" and not path.startswith("/v1/messages/"):
            return False
        matched = _MESSAGE_PATH.fullmatch(path)
        if matched is None:
            await send_json(send, 404, {"error": "not_found"})
            return True
        principal = await self.authenticate(web_request(scope))
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        method = str(scope.get("method") or "GET").upper()
        identity, operation = matched.groups()
        try:
            with bound(principal):
                if method == "GET" and identity is None:
                    query = parse_qs(
                        bytes(scope.get("query_string") or b"").decode(),
                        keep_blank_values=False, max_num_fields=6,
                    )
                    allowed = {"state", "kind", "priority", "cursor", "limit", "include_snoozed"}
                    if set(query) - allowed or any(len(values) != 1 for values in query.values()):
                        raise ValueError("invalid Message query")
                    raw_include = (query.get("include_snoozed") or ["false"])[0].lower()
                    if raw_include not in {"true", "false", "1", "0"}:
                        raise ValueError("include_snoozed must be a boolean")
                    value = await asyncio.to_thread(
                        self.api.list_messages,
                        (query.get("state") or ["open"])[0],
                        (query.get("kind") or [""])[0],
                        (query.get("priority") or [""])[0],
                        (query.get("cursor") or [""])[0],
                        int((query.get("limit") or ["100"])[0]),
                        raw_include in {"true", "1"},
                    )
                elif method == "GET" and identity is not None and operation is None:
                    value = await asyncio.to_thread(
                        self.api.get_message, "message://" + identity,
                    )
                elif method == "POST" and identity is not None and operation is not None:
                    body = await _json_body(receive)
                    allowed = {"expected_revision", "idempotency_key"}
                    if operation == "snooze":
                        allowed.add("until")
                    required = {"expected_revision", "idempotency_key"}
                    if set(body) - allowed or not required <= set(body):
                        raise ValueError("invalid Message command body")
                    ref = "message://" + identity
                    if operation == "read":
                        value = await asyncio.to_thread(
                            self.api.mark_read, ref, body["expected_revision"],
                            body["idempotency_key"],
                        )
                    elif operation == "snooze":
                        if "until" not in body:
                            raise ValueError("until is required")
                        value = await asyncio.to_thread(
                            self.api.snooze, ref, body["until"], body["expected_revision"],
                            body["idempotency_key"],
                        )
                    else:
                        value = await asyncio.to_thread(
                            self.api.acknowledge, ref, body["expected_revision"],
                            body["idempotency_key"],
                        )
                else:
                    await send_json(send, 405, {"error": "method_not_allowed"})
                    return True
        except OverflowError as error:
            await send_json(send, 413, {"error": str(error)})
        except PermissionError:
            await send_json(send, 403, {"error": "forbidden"})
        except KeyError:
            await send_json(send, 404, {"error": "not_found"})
        except MessageConflict as error:
            await send_json(send, 409, {"error": "revision_conflict", "detail": str(error)})
        except (TypeError, ValueError) as error:
            await send_json(send, 422, {"error": str(error)})
        except Exception as error:
            await send_json(send, 503, {
                "error": "source_unavailable", "detail": type(error).__name__,
            })
        else:
            await send_json(send, 200, value)
        return True


__all__ = ["MessageHttpApplication"]
