"""Authenticated, idempotent Runner REST facade over WorkExecution Tools."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from urllib.parse import parse_qs

from contexture.core.model.runtime import ApplicationRuntime
from contexture.web import WebRequest

from oc_app.http.auth import BearerAuthenticator
from oc_app.policies.principal import caller_from_principal

from . import idempotency


ROUTES = {
    ("POST", "/v1/runner/claims"): ("work-execution/next-work", False),
    ("GET", "/v1/runner/context"): ("work-execution/card-context", True),
    ("POST", "/v1/runner/block"): ("work-execution/block-card", False),
    ("POST", "/v1/runner/complete"): ("work-execution/complete-card", False),
}


def _headers(scope: dict) -> dict[str, str]:
    return {bytes(k).decode("latin-1").lower(): bytes(v).decode("latin-1")
            for k, v in scope.get("headers") or ()}


def _assert_project_access(principal: Any, arguments: dict[str, Any]) -> None:
    project = str(arguments.get("project") or "").strip()
    if not project:
        project = str(arguments.get("board") or "").strip().split("/", 1)[0]
    allowed = {str(item) for item in (principal.claims.get("projects") or ())}
    if project and project not in allowed:
        raise PermissionError("runner credential cannot access project")


async def _json(send: Any, status: int, value: object) -> None:
    body = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str).encode()
    await send({"type": "http.response.start", "status": status, "headers": [
        (b"content-type", b"application/json; charset=utf-8"),
        (b"cache-control", b"no-store"), (b"content-length", str(len(body)).encode()),
    ]})
    await send({"type": "http.response.body", "body": body})


async def _body(receive: Any) -> bytes:
    raw = bytearray()
    while True:
        message = await receive()
        if message.get("type") != "http.request": continue
        raw.extend(message.get("body") or b"")
        if len(raw) > 256 * 1024: raise ValueError("body_too_large")
        if not message.get("more_body"): return bytes(raw)


class RunnerHttpApplication:
    def __init__(self, authenticate: BearerAuthenticator, runtime: ApplicationRuntime) -> None:
        self.authenticate, self.runtime = authenticate, runtime

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        method, path = str(scope.get("method") or "GET").upper(), str(scope.get("path") or "/")
        route = ROUTES.get((method, path))
        if route is None:
            await _json(send, 404, {"error": "not_found"}); return
        headers = _headers(scope)
        principal = await self.authenticate(WebRequest(method, path, headers, {}))
        if principal is None:
            await _json(send, 401, {"error": "unauthorized"}); return
        if principal.claims.get("credential_kind") != "runner" or not {"runner:claim", "runner:write"}.issubset(principal.scopes):
            await _json(send, 403, {"error": "runner_credential_required"}); return
        ref, read_only = route
        owner = caller_from_principal(principal).ref
        request_id = ""
        try:
            if method == "GET":
                query = parse_qs(bytes(scope.get("query_string") or b"").decode(), keep_blank_values=True)
                arguments = {key: values[0] if len(values) == 1 else values for key, values in query.items()}
            else:
                raw = await _body(receive)
                arguments = json.loads(raw or b"{}")
                if not isinstance(arguments, dict): raise ValueError("body_must_be_object")
                _assert_project_access(principal, arguments)
                request_id = headers.get("idempotency-key", "").strip()
                if not request_id or len(request_id) > 128: raise ValueError("idempotency_key_required")
                digest = hashlib.sha256(raw).hexdigest()
                replay = idempotency.begin(owner, request_id, path, digest)
                if replay is not None:
                    await _json(send, 200, replay); return
            if method == "GET":
                _assert_project_access(principal, arguments)
            result = (await self.runtime.invoke_read_only(ref, arguments, principal=principal)
                      if read_only else await self.runtime.invoke(ref, arguments, principal=principal))
            document = result if isinstance(result, dict) else {"result": result}
            if request_id: idempotency.complete(owner, request_id, document)
            await _json(send, 200, document)
        except json.JSONDecodeError:
            if request_id: idempotency.abandon(owner, request_id)
            await _json(send, 400, {"error": "invalid_json"})
        except PermissionError as error:
            if request_id: idempotency.abandon(owner, request_id)
            await _json(send, 403, {"error": str(error) or "forbidden"})
        except RuntimeError as error:
            await _json(send, 409, {"error": str(error)})
        except ValueError as error:
            if request_id: idempotency.abandon(owner, request_id)
            await _json(send, 422, {"error": str(error)})
        except Exception as error:
            if request_id: idempotency.abandon(owner, request_id)
            failure = error.__cause__ if type(error).__name__ == "ToolError" and error.__cause__ else error
            status = 403 if isinstance(failure, PermissionError) else 422 if isinstance(failure, ValueError) else 500
            await _json(send, status, {"error": str(failure) if status != 500 else type(failure).__name__})


__all__ = ["ROUTES", "RunnerHttpApplication"]
