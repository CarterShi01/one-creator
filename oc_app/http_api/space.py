"""Human HTTP routes for the space folder (``/v1/space/*``, ADR 0157)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
from typing import Any
from urllib.parse import parse_qs

from contexture.core.principal import bound

from oc_app.kernel.failures import RevisionConflict
from oc_app.modules.space.api import SpaceAPI
from oc_app.platform.http import BearerAuthenticator, send_json, web_request

_BODY_LIMIT = 192 * 1024 * 1024
_CHUNK = 1024 * 1024


async def _failure(send: Any, status: int, code: str, error: Exception) -> None:
    value: dict[str, Any] = {"error": getattr(error, "error_code", code), "detail": str(error)[:300]}
    if getattr(error, "committed", False):
        value["committed"] = True
        status = 409
    for key in ("recovery_id", "recovery_ref"):
        detail = getattr(error, key, None)
        if isinstance(detail, str) and detail:
            value[key] = detail
    await send_json(send, status, value)


async def _body(receive: Any) -> dict:
    raw = bytearray()
    while True:
        message = await receive()
        if message.get("type") == "http.disconnect":
            raise asyncio.CancelledError
        if message.get("type") != "http.request":
            continue
        raw.extend(message.get("body") or b"")
        if len(raw) > _BODY_LIMIT:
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


async def _send_file(send: Any, handle: Any, name: str) -> None:
    await send({"type": "http.response.start", "status": 200, "headers": [
        (b"content-type", b"application/zip"),
        (b"cache-control", b"no-store"),
        (b"content-disposition", f'attachment; filename="{name}"'.encode("ascii")),
    ]})
    try:
        while True:
            chunk = await asyncio.to_thread(handle.read, _CHUNK)
            if not chunk:
                break
            await send({"type": "http.response.body", "body": chunk, "more_body": True})
    finally:
        handle.close()
    await send({"type": "http.response.body", "body": b""})


class SpaceHttpApplication:
    """Browse, history, restore, export and import of the space folder."""

    route_prefix = "/v1/space"

    def __init__(self, authenticate: BearerAuthenticator, api: SpaceAPI) -> None:
        self.authenticate = authenticate
        self.api = api
        # Composition sets this to release a newly committed Team head.
        self.after_team_commit: Any = None

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "/")
        if path != self.route_prefix and not path.startswith(self.route_prefix + "/"):
            return False
        principal = await self.authenticate(web_request(scope))
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        method = str(scope.get("method") or "GET").upper()
        route = path[len(self.route_prefix):]
        query = {k: v[-1] for k, v in parse_qs(scope.get("query_string", b"").decode()).items()}
        try:
            with bound(principal):
                if method == "GET" and route == "/export":
                    handle = await asyncio.to_thread(
                        self.api.export, include_history=query.get("history") == "1")
                    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
                    await _send_file(send, handle, f"oc-space-{stamp}.zip")
                    return True
                value = await self._dispatch(method, route, query, receive)
        except OverflowError as error:
            await send_json(send, 413, {"error": str(error)})
        except PermissionError as error:
            await _failure(send, 403, "forbidden", error)
        except KeyError as error:
            await send_json(send, 400, {"error": "missing_parameter", "detail": str(error)[:300]})
        except FileNotFoundError as error:
            await _failure(send, 404, "not_found", error)
        except RevisionConflict as error:
            await _failure(send, 409, "revision_conflict", error)
        except (IsADirectoryError, NotADirectoryError) as error:
            await send_json(send, 400, {"error": "wrong_kind", "detail": str(error)[:300]})
        except (TypeError, ValueError) as error:
            await _failure(send, 422, "invalid_request", error)
        except RuntimeError as error:
            if not getattr(error, "committed", False):
                raise
            await _failure(send, 409, "mutation_incomplete", error)
        else:
            if value is None:
                await send_json(send, 404, {"error": "not_found"})
            else:
                await send_json(send, 200, value)
        return True

    async def _dispatch(self, method: str, route: str, query: dict[str, str], receive: Any):
        if method == "GET" and route == "/tree":
            return await asyncio.to_thread(self.api.tree, query.get("path", ""))
        if method == "GET" and route == "/file":
            return await asyncio.to_thread(self.api.file, query["path"])
        if method == "GET" and route == "/history":
            limit = int(query.get("limit", "50"))
            return await asyncio.to_thread(self.api.history_entries, query.get("path", ""),
                                           limit=limit, cursor=query.get("cursor") or None)
        if method == "GET" and route == "/history/version":
            return await asyncio.to_thread(self.api.version, query["id"])
        if method == "POST" and route == "/restore":
            body = await _body(receive)
            return await asyncio.to_thread(self.api.restore, str(body["id"]))
        if method == "POST" and route == "/import/preview":
            body = await _body(receive)
            return await asyncio.to_thread(self.api.import_preview, str(body["archive_base64"]))
        if method == "POST" and route == "/import/commit":
            body = await _body(receive)
            value = await asyncio.to_thread(self.api.import_commit, str(body["import_id"]))
            if value.get("team", {}).get("revision") is not None and self.after_team_commit is not None:
                await self.after_team_commit()
            return value
        return None


__all__ = ["SpaceHttpApplication"]
