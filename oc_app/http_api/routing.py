"""Authenticated HTTP-to-Module-API translation for the closed REST contract."""

from __future__ import annotations

import asyncio
import base64
import binascii
import inspect
import json
from urllib.parse import parse_qsl
from dataclasses import dataclass
from typing import Any

from contexture.core.principal import bound

from oc_app.platform.http import BearerAuthenticator, send_json, web_request
from oc_app.platform.invocation.permissions import PermissionRequired

from .query import query_values
from .routes import ApiRoute


_MAX_BODY_BYTES = 12 * 1024 * 1024


async def _json_body(receive: Any) -> dict[str, Any]:
    raw = bytearray()
    while True:
        message = await receive()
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


def _coerce_query(operation: Any, values: dict[str, str]) -> dict[str, Any]:
    """Apply the scalar coercion needed by the explicit GET contract."""
    parameters = inspect.signature(operation).parameters
    result: dict[str, Any] = {}
    for name, value in values.items():
        parameter = parameters.get(name)
        annotation = parameter.annotation if parameter else inspect.Parameter.empty
        rendered = str(annotation)
        if annotation is int or rendered == "int" or "int |" in rendered:
            result[name] = int(value)
        elif annotation is bool or rendered == "bool":
            lowered = value.lower()
            if lowered not in {"true", "false", "1", "0"}:
                raise ValueError(f"{name} must be a boolean")
            result[name] = lowered in {"true", "1"}
        else:
            result[name] = value
    return result


def _desk_read(value: object) -> object:
    result = dict(value)  # type: ignore[arg-type]
    data = result.pop("data")
    mime = str(result.get("mime_type") or "")
    if mime.startswith("text/") or mime in {
        "application/json", "application/yaml", "application/x-ndjson",
    }:
        try:
            result.update(content=data.decode("utf-8"), encoding="utf-8")
            return result
        except UnicodeDecodeError:
            pass
    result.update(content=base64.b64encode(data).decode("ascii"), encoding="base64")
    return result


def _desk_write(arguments: dict[str, Any]) -> dict[str, Any]:
    values = dict(arguments)
    content = values.pop("content", "")
    encoding = values.pop("encoding", "utf-8")
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    if encoding == "utf-8":
        values["data"] = content.encode("utf-8")
    elif encoding == "base64":
        try:
            values["data"] = base64.b64decode(content, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ValueError("invalid base64 content") from error
    else:
        raise ValueError("encoding must be utf-8 or base64")
    return values


@dataclass(slots=True)
class ModuleRouteHttpApplication:
    """One protocol adapter over explicit Module API route declarations."""

    authenticate: BearerAuthenticator
    channels: Any
    routes: tuple[ApiRoute, ...]

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        route = next(
            (item for item in self.routes if item.method == method and item.path == path),
            None,
        )
        if route is None:
            return False
        principal = await self.authenticate(web_request(scope))
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        try:
            api = getattr(self.channels, route.channel)
            operation = getattr(api, route.operation)
            if route.path in {"/v1/desk/search", "/v1/memory/search"}:
                pairs = parse_qsl(bytes(scope.get("query_string") or b"").decode("utf-8"),
                                  keep_blank_values=True, max_num_fields=3)
                if len({name for name, _ in pairs}) != len(pairs):
                    raise ValueError("duplicate search parameter")
            arguments = (
                _coerce_query(operation, query_values(scope))
                if route.method == "GET"
                else await _json_body(receive)
            )
            if route.adapter == "desk_write":
                arguments = _desk_write(arguments)
            with bound(principal):
                # Module APIs are predominantly synchronous and may read
                # Kanboard, Omnigent, SQLite or the filesystem. Running them
                # on the ASGI event loop serializes unrelated Cockpit reads
                # behind the slowest source. asyncio.to_thread copies the
                # current Context, preserving the bound Principal while
                # allowing independent HTTP requests to make progress.
                value = (
                    await asyncio.to_thread(operation, arguments)
                    if route.adapter == "payload"
                    else await asyncio.to_thread(operation, **arguments)
                )
                if inspect.isawaitable(value):
                    value = await value
            if route.adapter == "desk_read":
                value = _desk_read(value)
        except OverflowError as error:
            await send_json(send, 413, {"error": str(error)})
        except PermissionRequired as error:
            await send_json(send, 403, {
                "error": "permission_required", "permission": error.permission,
            })
        except PermissionError as error:
            await send_json(send, 403, {"error": "forbidden", "detail": str(error)})
        except (KeyError, FileNotFoundError):
            await send_json(send, 404, {"error": "not_found"})
        except (TypeError, ValueError) as error:
            await send_json(send, 422, {"error": str(error)})
        except NotImplementedError:
            await send_json(send, 501, {
                "error": "unsupported", "detail": "The current backend does not support this operation",
            })
        except RuntimeError as error:
            # Object repositories use CAS and raise a stable *ConflictError on
            # stale revisions.  A conflict is a user-recoverable refresh, not
            # an unavailable authority.
            if type(error).__name__.endswith(("ConflictError", "Conflict")):
                await send_json(send, 409, {"error": "revision_conflict", "detail": str(error)})
            else:
                await send_json(send, 503, {
                    "error": "source_unavailable", "detail": type(error).__name__,
                })
        except Exception as error:
            await send_json(send, 503, {
                "error": "source_unavailable", "detail": type(error).__name__,
            })
        else:
            await send_json(send, route.status, value)
        return True


__all__ = ["ModuleRouteHttpApplication"]
