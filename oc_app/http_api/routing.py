"""Authenticated HTTP-to-Module-API translation for the closed REST contract."""

from __future__ import annotations

import inspect
import json
import logging
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl

from contexture.core.graph.errors import GraphError

from oc_app.platform.http import BearerAuthenticator, send_json, web_request
from oc_app.platform.http.operations import execute_operation
from oc_app.platform.invocation.permissions import PermissionRequired
from oc_app.kernel.failures import RevisionConflict

from .query import query_values
from .routes import ApiRoute

_MAX_BODY_BYTES = 12 * 1024 * 1024
_LOG = logging.getLogger(__name__)


def authoring_error_status(code: str) -> int:
    if code == "permission_denied":
        return 403
    if code in {"approval_stale", "revision_conflict", "idempotency_conflict",
                "source_changed", "source_version_unavailable",
                "identity_conflict", "profile_identity_migration_required"}:
        return 409
    if code in {"schema_invalid", "contract_mismatch", "binding_contract_invalid"}:
        return 422
    if code in {"unsupported_contract", "semantic_unsupported"}:
        return 501
    return 503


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


def _require_public_fields(route: ApiRoute, arguments: dict[str, Any]) -> None:
    """Refuse internal parameters: ``_``-prefixed ones and any outside ``accepts``."""

    refused = sorted(
        name for name in arguments
        if name.startswith("_") or (route.accepts is not None and name not in route.accepts)
    )
    if refused:
        raise ValueError("unknown parameter: " + ", ".join(refused))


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
            if route.path == "/v1/project-resources/search":
                pairs = parse_qsl(bytes(scope.get("query_string") or b"").decode("utf-8"),
                                  keep_blank_values=True, max_num_fields=3)
                if len({name for name, _ in pairs}) != len(pairs):
                    raise ValueError("duplicate search parameter")
            arguments = (
                _coerce_query(operation, query_values(scope))
                if route.method == "GET"
                else await _json_body(receive)
            )
            if route.method != "GET" and route.adapter == "kwargs":
                _require_public_fields(route, arguments)
            value = await execute_operation(
                principal,
                lambda: (operation(arguments) if route.adapter == "payload"
                         else operation(**arguments)),
            )
        except OverflowError as error:
            await send_json(send, 413, {"error": str(error)})
        except PermissionRequired as error:
            await send_json(send, 403, {
                "error": "permission_required", "permission": error.permission,
            })
        except PermissionError as error:
            await send_json(send, 403, {"error": "forbidden", "detail": str(error)})
        except GraphError as error:
            status = authoring_error_status(error.code)
            await send_json(send, status, {"error": error.code})
        except (KeyError, FileNotFoundError):
            await send_json(send, 404, {"error": "not_found"})
        except RevisionConflict as error:
            await send_json(send, 409, {"error": error.error_code, "detail": str(error)})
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
            if getattr(error, "committed", False) is True:
                _LOG.exception("module route evidence incomplete after commit: %s %s", method, path)
                await send_json(send, 503, {
                    "error": "operation_evidence_incomplete", "committed": True, "retry_safe": False,
                })
            elif type(error).__name__.endswith(("ConflictError", "Conflict")):
                await send_json(send, 409, {"error": "revision_conflict", "detail": str(error)})
            else:
                _LOG.exception("module route source unavailable: %s %s", method, path)
                await send_json(send, 503, {
                    "error": "source_unavailable", "detail": type(error).__name__,
                })
        except Exception as error:
            _LOG.exception("module route failed: %s %s", method, path)
            await send_json(send, 503, {
                "error": "source_unavailable", "detail": type(error).__name__,
            })
        else:
            await send_json(send, route.status, value)
            _record_use(scope, route, arguments, value, principal)
        return True


__all__ = ["ModuleRouteHttpApplication"]


def _record_use(scope: dict, route: ApiRoute, arguments: Any, value: Any, principal: Any) -> None:
    """Report the objects a successful human write touched (Contexture ADR 026)."""
    from .routes import ROUTE_SUBJECTS
    subjects = ROUTE_SUBJECTS.get((route.method, route.path))
    if subjects is None or not isinstance(arguments, dict):
        return
    from oc_app.platform.usage import record_use
    record_use(subjects=subjects(arguments, value), action="read" if route.read_only else "write",
               node=f"{route.method} {route.path}", principal=principal)
