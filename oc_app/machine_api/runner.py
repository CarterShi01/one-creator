"""Authenticated, idempotent Runner machine protocol over Module APIs."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from urllib.parse import parse_qs

from contexture import bound
from contexture.web import WebRequest

from oc_app.modules.activity.api import ActivityAPI
from oc_app.modules.execution.api import ExecutionAPI
from oc_app.modules.work_plan.api import WorkPlanAPI
from hands.control.api import HandsAPI, RuntimeProviderFailure
from oc_app.platform.http import BearerAuthenticator
from oc_app.platform.invocation.principal import caller_from_principal

from . import idempotency


ROUTES = {
    # Activity is last-writer-wins telemetry. Replaying a cached heartbeat
    # response would leave ``last_seen`` stale, so it deliberately bypasses the
    # business-mutation idempotency ledger.
    ("POST", "/v1/runner/heartbeat"): ("activity_api", "beat", False),
    ("POST", "/v1/runner/claims"): ("execution_api", "next_work", True),
    ("GET", "/v1/runner/context"): ("work_plan_api", "card_context", False),
    ("POST", "/v1/runner/block"): ("execution_api", "block_card", True),
    ("POST", "/v1/runner/complete"): ("execution_api", "complete_card", True),
    ("POST", "/v1/runner/hands/sessions"): ("hands_api", "create_managed_session", True),
    ("GET", "/v1/runner/hands/session"): ("hands_api", "managed_session", False),
    ("POST", "/v1/runner/hands/interrupt"): ("hands_api", "interrupt_managed_session", True),
    ("POST", "/v1/runner/hands/archive"): ("hands_api", "archive_managed_session", True),
    ("POST", "/v1/runner/hands/release"): ("hands_api", "release_binding", True),
    ("POST", "/v1/runner/execution/orchestrations"): ("execution_api", "create_orchestration", True),
    ("GET", "/v1/runner/execution/orchestration"): ("execution_api", "orchestration", False),
    ("POST", "/v1/runner/execution/orchestration/steps"): ("execution_api", "append_orchestration_step", True),
    ("POST", "/v1/runner/execution/orchestration/close"): ("execution_api", "close_orchestration", True),
}


def _headers(scope: dict) -> dict[str, str]:
    return {bytes(k).decode("latin-1").lower(): bytes(v).decode("latin-1")
            for k, v in scope.get("headers") or ()}


def _assert_project_access(principal: Any, arguments: dict[str, Any]) -> None:
    project = str(arguments.get("project") or "").strip()
    if not project:
        project = str(arguments.get("project_ref") or "").strip().removeprefix("project://")
    if not project:
        project = str(arguments.get("board") or "").strip().split("/", 1)[0]
    allowed = {str(item) for item in (principal.claims.get("projects") or ())}
    if project and project not in allowed:
        raise PermissionError("runner credential cannot access project")


def _stable_runner_id(value: object) -> str:
    """Strip the Prefect attempt suffix from one Runner execution identity."""
    return str(value or "").partition("#prefect:")[0].strip()


def _bind_machine_identity(principal: Any, operation: str, arguments: dict[str, Any]) -> None:
    """Bind caller-controlled telemetry and writes to the credential label.

    Account issues a Runner credential under a stable machine label.  Letting a
    bearer choose any ``node_id`` would let one machine overwrite another
    machine's Activity row or write with its execution identity.
    """
    expected = str(principal.claims.get("hand") or "").strip()
    if not expected:
        raise PermissionError("runner credential has no machine identity")
    supplied = (str(arguments.get("node_id") or "").strip()
                if operation == "beat"
                else _stable_runner_id(arguments.get("runner_id")))
    if operation != "card_context" and supplied != expected:
        raise PermissionError("runner identity does not match credential")
    if operation != "beat":
        return

    allowed = {str(item) for item in (principal.claims.get("projects") or ())}
    projects = {str(item).strip() for item in (arguments.get("projects") or ())
                if str(item).strip()}
    if not projects:
        projects = set(allowed)
    if not projects or not projects.issubset(allowed):
        raise PermissionError("runner heartbeat project is not credential-visible")
    hand_ref = str(arguments.get("hand_ref") or "").strip()
    if not hand_ref:
        raise ValueError("runner heartbeat requires hand_ref")
    # These fields are protocol invariants, not caller-selectable Activity
    # classifications. Other health/capacity facts remain observed telemetry.
    arguments.update({"node_id": expected, "kind": "runner", "projects": sorted(projects),
                      "project": None, "hand_ref": hand_ref})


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
    def __init__(self, authenticate: BearerAuthenticator, activity_api: ActivityAPI,
                 execution_api: ExecutionAPI, work_plan_api: WorkPlanAPI,
                 hands_api: HandsAPI) -> None:
        self.authenticate = authenticate
        self.activity_api = activity_api
        self.execution_api = execution_api
        self.work_plan_api = work_plan_api
        self.hands_api = hands_api

    def _invoke(self, channel: str, operation: str, arguments: dict[str, Any]) -> dict:
        if (channel, operation) == ("activity_api", "beat"):
            values = dict(arguments)
            node_id = str(values.pop("node_id"))
            return self.activity_api.beat(node_id, **values)
        if (channel, operation) == ("execution_api", "next_work"):
            return self.execution_api.next_work(**arguments)
        if (channel, operation) == ("work_plan_api", "card_context"):
            return self.work_plan_api.card_context(
                str(arguments.get("card_id") or ""), str(arguments.get("board") or "")
            )
        if (channel, operation) == ("execution_api", "block_card"):
            return self.execution_api.block_card(**arguments)
        if (channel, operation) == ("execution_api", "complete_card"):
            return self.execution_api.complete_card(**arguments)
        if channel == "execution_api" and operation in {
            "create_orchestration", "orchestration", "append_orchestration_step",
            "close_orchestration",
        }:
            values = dict(arguments)
            values.pop("runner_id", None)
            if operation == "create_orchestration":
                return self.execution_api.create_orchestration(**values)
            if operation == "orchestration":
                return self.execution_api.orchestration(
                    str(values.get("orchestration_id") or "")
                )
            orchestration_id = str(values.pop("orchestration_id", ""))
            if operation == "append_orchestration_step":
                return self.execution_api.append_orchestration_step(
                    orchestration_id, **values,
                )
            return self.execution_api.close_orchestration(orchestration_id, **values)
        if channel == "hands_api":
            values = dict(arguments)
            values.pop("runner_id", None)
            if operation == "create_managed_session":
                return self.hands_api.create_managed_session(**values)
            if operation == "managed_session":
                return self.hands_api.managed_session(str(values.get("binding_id") or ""))
            if operation == "interrupt_managed_session":
                return self.hands_api.interrupt_managed_session(**values)
            if operation == "archive_managed_session":
                return self.hands_api.archive_managed_session(**values)
            if operation == "release_binding":
                return self.hands_api.release_binding(**values)
        raise KeyError((channel, operation))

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
        channel, operation, replay_fenced = route
        if channel == "hands_api" and "hands:session" not in principal.scopes:
            await _json(send, 403, {"error": "runtime_session_scope_required"}); return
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
                _bind_machine_identity(principal, operation, arguments)
                if replay_fenced:
                    request_id = headers.get("idempotency-key", "").strip()
                    if not request_id or len(request_id) > 128: raise ValueError("idempotency_key_required")
                    digest = hashlib.sha256(raw).hexdigest()
                    replay = idempotency.begin(owner, request_id, path, digest)
                    if replay is not None:
                        await _json(send, 200, replay); return
            if method == "GET":
                _assert_project_access(principal, arguments)
            with bound(principal):
                result = self._invoke(channel, operation, arguments)
            document = result if isinstance(result, dict) else {"result": result}
            if request_id:
                if channel == "hands_api" and operation == "create_managed_session" \
                        and document.get("state") in {"pending", "unknown"}:
                    # Runtime intent reservation is the durable fence. Do not
                    # freeze an unresolved create response in the HTTP replay
                    # cache; a retry must be able to adopt the Provider orphan.
                    idempotency.abandon(owner, request_id)
                else:
                    idempotency.complete(owner, request_id, document)
            await _json(send, 200, document)
        except json.JSONDecodeError:
            if request_id: idempotency.abandon(owner, request_id)
            await _json(send, 400, {"error": "invalid_json"})
        except PermissionError as error:
            if request_id: idempotency.abandon(owner, request_id)
            await _json(send, 403, {"error": str(error) or "forbidden"})
        except RuntimeError as error:
            if request_id: idempotency.abandon(owner, request_id)
            # Machine adapters may only depend on a module's public API, so
            # Provider errors are classified by their stable public shape
            # instead of importing Runtime's domain classes.  A Provider
            # outage is not a business/CAS conflict; releasing the outer HTTP
            # fence lets HandsApplication's durable intent own recovery.
            if (isinstance(error, RuntimeProviderFailure)
                    and error.availability in {
                        "unavailable", "unauthorized", "unknown",
                    }):
                await _json(send, 503, {
                    "error": "runtime_provider_unavailable",
                    "availability": error.availability,
                })
            else:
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
