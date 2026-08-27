"""Narrow, write-only machine protocol for the installed Activity probe."""

from __future__ import annotations

import json
from typing import Any

from contexture import bound
from contexture.web import WebRequest

from oc_app.modules.activity.api import ActivityAPI
from oc_app.platform.http import BearerAuthenticator


ROUTES = {
    ("POST", "/v1/activity/beat"): "beat",
    ("POST", "/v1/activity/scan"): "scan",
}


def _headers(scope: dict) -> dict[str, str]:
    return {
        bytes(key).decode("latin-1").lower(): bytes(value).decode("latin-1")
        for key, value in scope.get("headers") or ()
    }


async def _body(receive: Any) -> dict:
    raw = bytearray()
    while True:
        message = await receive()
        if message.get("type") != "http.request":
            continue
        raw.extend(message.get("body") or b"")
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("body_too_large")
        if not message.get("more_body"):
            break
    value = json.loads(raw or b"{}")
    if not isinstance(value, dict):
        raise ValueError("body_must_be_object")
    return value


async def _json(send: Any, status: int, value: object) -> None:
    body = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str).encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"cache-control", b"no-store"),
            (b"content-length", str(len(body)).encode()),
        ],
    })
    await send({"type": "http.response.body", "body": body})


def _machine_label(principal: Any) -> str:
    label = str(principal.claims.get("hand") or "").strip()
    return label.removesuffix("-activity")


def _bind_identity(principal: Any, operation: str, arguments: dict) -> None:
    machine = _machine_label(principal)
    if not machine:
        raise PermissionError("activity credential has no machine identity")
    supplied_machine = str(arguments.get("machine") or "").strip()
    if operation == "scan" and supplied_machine != machine:
        raise PermissionError("activity machine does not match credential")
    machine_ref = str(arguments.get("machine_ref") or "").strip()
    if machine_ref and machine_ref != f"machine://{machine}":
        raise PermissionError("activity machine_ref does not match credential")
    if operation == "beat":
        node_id = str(arguments.get("node_id") or "").strip()
        if not node_id.startswith(machine + ":"):
            raise PermissionError("activity node does not match credential")


class ActivityHttpApplication:
    def __init__(self, authenticate: BearerAuthenticator, activity_api: ActivityAPI) -> None:
        self.authenticate = authenticate
        self.activity_api = activity_api

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        operation = ROUTES.get((method, path))
        if operation is None:
            await _json(send, 404, {"error": "not_found"})
            return
        principal = await self.authenticate(WebRequest(method, path, _headers(scope), {}))
        if principal is None:
            await _json(send, 401, {"error": "unauthorized"})
            return
        if (principal.claims.get("credential_kind") != "activity"
                or "activity:write" not in principal.scopes):
            await _json(send, 403, {"error": "activity_credential_required"})
            return
        try:
            arguments = await _body(receive)
            _bind_identity(principal, operation, arguments)
            with bound(principal):
                if operation == "beat":
                    values = dict(arguments)
                    node_id = str(values.pop("node_id"))
                    result = self.activity_api.beat(node_id, **values)
                else:
                    result = self.activity_api.scan(
                        str(arguments.get("machine") or ""),
                        list(arguments.get("sightings") or ()),
                        str(arguments.get("machine_ref") or "") or None,
                    )
            await _json(send, 200, result)
        except json.JSONDecodeError:
            await _json(send, 400, {"error": "invalid_json"})
        except PermissionError as error:
            await _json(send, 403, {"error": str(error) or "forbidden"})
        except (TypeError, ValueError) as error:
            await _json(send, 422, {"error": str(error)})


__all__ = ["ActivityHttpApplication", "ROUTES"]
