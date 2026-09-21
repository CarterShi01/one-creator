"""Authenticated account-scoped Web Push subscription routes."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from contexture.core.principal import bound

from oc_app.modules.notifications.api import NotificationAPI
from oc_app.platform.http import BearerAuthenticator, send_json, web_request


_ID = re.compile(r"^/v1/notifications/subscriptions/(nsub_[a-f0-9]{32})$")


async def _body(receive: Any) -> dict:
    raw = bytearray()
    while True:
        message = await receive()
        if message.get("type") == "http.disconnect":
            raise asyncio.CancelledError
        if message.get("type") != "http.request":
            continue
        raw.extend(message.get("body") or b"")
        if len(raw) > 16 * 1024:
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


class NotificationHttpApplication:
    route_prefix = "/v1/notifications"

    def __init__(self, authenticate: BearerAuthenticator, api: NotificationAPI) -> None:
        self.authenticate = authenticate
        self.api = api

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "/")
        if path != self.route_prefix and not path.startswith(self.route_prefix + "/"):
            return False
        principal = await self.authenticate(web_request(scope))
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        method = str(scope.get("method") or "GET").upper()
        match = _ID.fullmatch(path)
        try:
            with bound(principal):
                if method == "GET" and path == self.route_prefix + "/capabilities":
                    value = await asyncio.to_thread(self.api.capabilities)
                elif method == "GET" and path == self.route_prefix + "/subscriptions":
                    value = await asyncio.to_thread(self.api.list_subscriptions)
                elif method == "POST" and path == self.route_prefix + "/subscriptions":
                    body = await _body(receive)
                    keys = body.get("keys") if isinstance(body.get("keys"), dict) else {}
                    value = await asyncio.to_thread(
                        self.api.subscribe,
                        endpoint=body.get("endpoint", ""),
                        p256dh=keys.get("p256dh", body.get("p256dh", "")),
                        auth=keys.get("auth", body.get("auth", "")),
                        minimum_severity=body.get("minimum_severity", "high"),
                        quiet_start=body.get("quiet_start", "22:00"),
                        quiet_end=body.get("quiet_end", "08:00"),
                        timezone=body.get("timezone", "UTC"),
                        target_path=body.get("target_path", "/"),
                    )
                elif method == "PATCH" and match:
                    body = await _body(receive)
                    value = await asyncio.to_thread(self.api.update, match.group(1), **body)
                elif method == "DELETE" and match:
                    value = await asyncio.to_thread(self.api.delete, match.group(1))
                elif method == "POST" and path == self.route_prefix + "/test":
                    body = await _body(receive)
                    value = await asyncio.to_thread(self.api.test, str(body.get("subscription_id") or ""))
                else:
                    await send_json(send, 404, {"error": "not_found"})
                    return True
        except OverflowError as error:
            await send_json(send, 413, {"error": str(error)})
        except PermissionError as error:
            await send_json(send, 403, {"error": "forbidden", "detail": str(error)})
        except KeyError:
            await send_json(send, 404, {"error": "notification_subscription_not_found"})
        except (TypeError, ValueError) as error:
            await send_json(send, 422, {"error": "notification_invalid", "detail": str(error)})
        else:
            status = 201 if method == "POST" and path.endswith("/subscriptions") and value.get("created") else 200
            await send_json(send, status, value)
        return True


__all__ = ["NotificationHttpApplication"]
