"""HTTP adapter for durable Operations, exact versions and authorized diffs."""

from __future__ import annotations

import asyncio
import json
from typing import Any
from urllib.parse import parse_qs

from contexture.core.principal import Principal, bound
from storage import FileConflict

from oc_app.kernel.failures import RevisionConflict
from oc_app.platform.change_operations import (
    ChangeOperations, OperationConflict, OperationEvidenceError, OperationLimit,
)
from oc_app.platform.http import send_json, web_request
from oc_app.platform.http.operations import execute_operation

_BODY_BYTES = 12 * 1024 * 1024 + 64 * 1024


async def _body(receive: Any, allowed: set[str], required: set[str]) -> dict:
    data = bytearray()
    while True:
        message = await receive()
        if message.get("type") == "http.disconnect":
            raise asyncio.CancelledError
        if message.get("type") != "http.request":
            continue
        data.extend(message.get("body") or b"")
        if len(data) > _BODY_BYTES:
            raise OperationLimit("request body exceeds 12 MiB plus envelope")
        if not message.get("more_body"):
            break
    try:
        value = json.loads(data or b"{}")
    except (ValueError, UnicodeDecodeError) as error:
        raise ValueError("invalid JSON body") from error
    if not isinstance(value, dict) or set(value) - allowed or required - set(value):
        raise ValueError("unknown or missing request fields")
    return value


class ChangeHistoryHttpApplication:
    route_prefix = "/v1/change-history"

    def __init__(self, authenticate: Any, api: ChangeOperations):
        self.authenticate, self.api = authenticate, api

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "")
        if not path.startswith(self.route_prefix + "/") and path != self.route_prefix:
            return False
        principal = await self.authenticate(web_request(scope))
        if principal is None or not principal.subject:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        method = str(scope.get("method") or "GET").upper()
        route = path[len(self.route_prefix):]
        try:
            parsed = parse_qs(scope.get("query_string", b"").decode("utf-8"),
                              keep_blank_values=True, max_num_fields=20)
            if any(len(values) != 1 for values in parsed.values()):
                raise ValueError("duplicate query parameter")
            query = {key: values[0] for key, values in parsed.items()}
            with bound(principal):
                if method == "GET" and route == "/download":
                    self._query(query, {"operation_id", "delta_id", "side", "segment"},
                                {"operation_id", "delta_id", "side"})
                    data, info = await execute_operation(
                        principal, lambda: self.api.version_content(
                            query["operation_id"], query["delta_id"],
                            side=query["side"], segment=int(query.get("segment", "0")),
                        ),
                    )
                    await send({"type": "http.response.start", "status": 200, "headers": [
                        (b"content-type", b"application/octet-stream"),
                        (b"content-disposition", b'attachment; filename="change-version.bin"'),
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"content-length", str(info["size"]).encode("ascii")),
                    ]})
                    await send({"type": "http.response.body", "body": data})
                    return True
                result = await self._dispatch(method, route, query, receive, principal)
        except PermissionError:
            await send_json(send, 403, {"error": "forbidden"})
        except FileNotFoundError:
            await send_json(send, 404, {"error": "not_found"})
        except (OperationConflict, FileConflict, FileExistsError, RevisionConflict) as error:
            await send_json(send, 409, {"error": "conflict", "detail": str(error)[:300]})
        except OperationLimit as error:
            await send_json(send, 413, {"error": "budget_exceeded", "detail": str(error)[:300]})
        except (TypeError, ValueError, KeyError) as error:
            await send_json(send, 422, {"error": "invalid_request", "detail": str(error)[:300]})
        except Exception as error:
            if isinstance(error, OperationEvidenceError) or getattr(error, "committed", False):
                await send_json(send, 503, {"error": "operation_evidence_incomplete",
                                            "committed": True, "retry_safe": False})
            else:
                raise
        else:
            await send_json(send, 200 if result is not None else 404,
                            result if result is not None else {"error": "not_found"})
        return True

    @staticmethod
    def _query(query: dict, allowed: set[str], required: set[str] = frozenset()) -> None:
        if set(query) - allowed or required - set(query):
            raise ValueError("unknown or missing query fields")

    async def _dispatch(self, method: str, route: str, query: dict, receive: Any, principal: Principal):
        api = self.api
        if method == "GET" and route == "/operations":
            self._query(query, {"path", "limit", "cursor"})
            return await execute_operation(
                principal, lambda: api.operations(
                    query.get("path", ""), limit=int(query.get("limit", "50")), cursor=query.get("cursor") or None,
                ),
            )
        if method == "GET" and route == "/operation":
            self._query(query, {"id"}, {"id"})
            return {"operation": await execute_operation(principal, lambda: api.operation(query["id"]))}
        if method == "GET" and route in {"/diff", "/version"}:
            self._query(query, {"operation_id", "delta_id", "segment"} | (
                {"side"} if route == "/version" else set()),
                {"operation_id", "delta_id"} | ({"side"} if route == "/version" else set()))
            kwargs = {"segment": int(query.get("segment", "0"))}
            if route == "/version":
                kwargs["side"] = query["side"]
            operation = api.diff if route == "/diff" else api.version
            return await execute_operation(
                principal, lambda: operation(query["operation_id"], query["delta_id"], **kwargs),
            )
        if method != "POST":
            return None
        self._query(query, set())
        if route == "/begin":
            body = await _body(receive, {"intent", "scope", "source", "parent_ref"}, {"intent", "scope"})
            return {"operation": await execute_operation(principal, lambda: api.begin(**body))}
        if route == "/finish":
            body = await _body(receive, {"operation_id", "outcome", "error"}, {"operation_id"})
            return {"operation": await execute_operation(principal, lambda: api.finish(**body))}
        if route == "/resume":
            body = await _body(receive, {"operation_id"}, {"operation_id"})
            return {"operation": await execute_operation(principal, lambda: api.resume(**body))}
        if route == "/apply":
            allowed = {"operation_id", "mutation_key", "action", "project", "path",
                       "body", "expected_etag", "target", "encoding", "title"}
            body = await _body(receive, allowed,
                               {"operation_id", "mutation_key", "action", "project", "path"})
            return await execute_operation(principal, lambda: api.apply(**body))
        return None


__all__ = ["ChangeHistoryHttpApplication"]
