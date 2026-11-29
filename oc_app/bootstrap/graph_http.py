"""Opt-in Human HTTP glue over real managed leases and trusted Host identity."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, fields
from typing import Any

from contexture.application.managed_runtime import ManagedRuntime
from contexture.core.graph.errors import GraphError
from contexture.core.graph.policy import VerifiedContext
from contexture.core.principal import Principal, bound

from oc_app.http_api.application import HttpApiApplication
from oc_app.http_api.routing import authoring_error_status
from oc_app.http_api.team import TeamHttpQuery
from oc_app.platform.http import send_json, web_request
from oc_app.platform.http.operations import operation_scope

from .graph_native import NativeTransportEvidence
from .graph_team import AcceptedTeamCatalog, CatalogEvidence


@dataclass
class _IdentityScope:
    initial: NativeTransportEvidence
    active: bool = True


class TrustedHttpContexts:
    """Injected live Host resolver, never a credential/claim-to-permission mapper.

    The resolver must verify current Account/Authorization facts and return
    server-selected routing evidence. Configure this same port as the managed
    runtime's contexts; native transport adapters use ``transport_current``.
    There is no production policy, anonymous identity or permissive default.
    """

    def __init__(self, resolve: Callable[[Principal], NativeTransportEvidence]):
        if not callable(resolve):
            raise TypeError("A trusted synchronous live Host resolver is required")
        self.resolve = resolve
        self._scope: ContextVar[_IdentityScope | None] = ContextVar(
            "oc-managed-http-identity", default=None,
        )

    def _resolve(self, principal: Principal) -> NativeTransportEvidence:
        evidence = self.resolve(principal)
        if (not isinstance(evidence, NativeTransportEvidence)
                or not isinstance(evidence.context, VerifiedContext)
                or not isinstance(evidence.principal, Principal)
                or evidence.principal != principal
                or evidence.context.actor_id != principal.subject
                or type(evidence.selection) is not frozenset):
            raise GraphError("permission_denied", "Trusted HTTP routing identity mismatch")
        return evidence

    @contextmanager
    def bind(self, principal: Principal) -> Iterator[None]:
        scope = _IdentityScope(self._resolve(principal))
        token = self._scope.set(scope)
        try:
            yield
        finally:
            scope.active = False
            self._scope.reset(token)

    def transport_current(self) -> NativeTransportEvidence:
        scope = self._scope.get()
        if scope is None or not scope.active:
            raise GraphError("permission_denied", "Trusted HTTP request identity required")
        principal = scope.initial.principal
        assert isinstance(principal, Principal)
        evidence = self._resolve(principal)
        if evidence.context != scope.initial.context:
            raise GraphError("permission_denied", "Current HTTP authority identity changed")
        return evidence

    def current(self) -> VerifiedContext:
        evidence = self.transport_current()
        assert isinstance(evidence.context, VerifiedContext)
        return evidence.context

    def catalog_current(self) -> CatalogEvidence:
        evidence = self.transport_current()
        assert isinstance(evidence.context, VerifiedContext)
        return CatalogEvidence(evidence.context, evidence.selection)


# These channels reach Team directly or through Project Type/assignment ports.
# Public binding receipts remain on their existing bootstrap contract.
_CATALOG_CHANNELS = frozenset({
    "team_api", "project_api", "work_api", "work_lease_api",
    "reconciliation_api",
})
_QUERY_PATHS = frozenset({
    "/v1/team/roster", "/v1/team/resources", "/v1/team/tree",
    "/v1/team/methods", "/v1/team/method", "/v1/team/method-candidates",
    "/v1/projects/types",
    "/v1/work/tasks", "/v1/work/task",
    "/v1/work/context", "/v1/work/board", "/v1/work/dag",
    "/v1/work/inputs", "/v1/work/input-candidates",
})
_CATALOG_ROUTES = frozenset({
    ("GET", "/v1/space/export"),
    ("POST", "/v1/space/import/preview"),
    ("POST", "/v1/space/import/commit"),
    ("GET", "/v1/account/sharing/drafts"),
    ("GET", "/v1/account/sharing/draft"),
    ("GET", "/v1/account/sharing/draft-file"),
    ("GET", "/v1/account/sharing/catalog"),
    ("POST", "/v1/account/sharing/drafts/create"),
    ("POST", "/v1/account/sharing/drafts/update"),
    ("POST", "/v1/account/sharing/drafts/file"),
    ("POST", "/v1/account/sharing/drafts/delete"),
    ("POST", "/v1/account/sharing/drafts/send"),
    ("POST", "/v1/account/sharing/catalog/preview"),
    ("POST", "/v1/account/sharing/import/preview"),
    ("POST", "/v1/account/sharing/import/commit"),
    *(("GET", "/v1/change-history/" + route)
      for route in ("operations", "operation", "diff", "version", "download")),
    *(("POST", "/v1/change-history/" + route) for route in ("begin", "apply", "finish", "resume")),
})


class _OrdinaryResponse:
    def __init__(self, maximum: int):
        self.maximum = maximum
        self.messages: list[dict] = []
        self.size = 0
        self.complete = False

    async def send(self, message: dict) -> None:
        if self.complete or len(self.messages) >= 1024:
            raise OverflowError("managed_response_too_large")
        self.size += len(message.get("body", b"")) + sum(
            len(key) + len(value) for key, value in message.get("headers", ())
        )
        if self.size > self.maximum:
            raise OverflowError("managed_response_too_large")
        self.messages.append(dict(message))
        if message["type"] == "http.response.body" and not message.get("more_body"):
            self.complete = True


class ManagedHttpApiApplication(HttpApiApplication):
    """Buffer bounded ordinary responses until fresh request-exit authorization.

    Notification/message streams, auth/bootstrap and static launchers bypass
    graph acquisition entirely. Cancellation propagates only after the catalog
    has joined the actual synchronous worker, before any buffered success.
    """

    def __init__(self, surface: HttpApiApplication, *, runtime: ManagedRuntime,
                 team_catalog: AcceptedTeamCatalog, contexts: TrustedHttpContexts,
                 maximum_response_bytes: int = 16 * 1024 * 1024):
        # A production composition supplies a late-bound runtime (``.current``)
        # that serves only inside the managed lifespan.
        late = not isinstance(runtime, ManagedRuntime) and hasattr(runtime, "current")
        if ((not isinstance(runtime, ManagedRuntime) and not late)
                or not isinstance(team_catalog, AcceptedTeamCatalog)
                or not isinstance(contexts, TrustedHttpContexts)):
            raise TypeError("Real managed runtime, Team catalog and trusted HTTP contexts required")
        if maximum_response_bytes <= 0:
            raise ValueError("A bounded ordinary response budget is required")
        super().__init__(**{field.name: getattr(surface, field.name)
                           for field in fields(HttpApiApplication)})
        self.runtime = runtime
        self.team_catalog = team_catalog
        self.contexts = contexts
        self.maximum_response_bytes = maximum_response_bytes

    def requires_catalog(self, scope: dict) -> bool:
        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        if method == "GET" and path in _QUERY_PATHS:
            return True
        if (method, path) in _CATALOG_ROUTES:
            return True
        if method in {"GET", "HEAD"} and path.startswith((
            "/bundle/", "/v1/distribution/targets/", "/v1/distribution/artifacts/",
        )):
            return True
        return any(
            route.method == method and route.path == path and not route.public
            and route.channel in _CATALOG_CHANNELS
            for route in self.module_routes.routes
        )

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        if not self.requires_catalog(scope):
            return await super().try_handle(scope, receive, send)
        distribution = str(scope.get("path") or "").startswith(("/bundle/", "/v1/distribution/"))
        authenticate = (self.distribution.authenticate if distribution
                        else self.module_routes.authenticate)
        principal = await authenticate(web_request(scope))
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        response = _OrdinaryResponse(self.maximum_response_bytes)
        operation_failure: GraphError | None = None

        async def execute(call: Callable[[], object]) -> object:
            nonlocal operation_failure
            try:
                return await self.team_catalog.to_thread(call)
            except GraphError as error:
                operation_failure = error
                raise

        runtime = self.runtime if isinstance(self.runtime, ManagedRuntime) else self.runtime.current
        if runtime is None:
            await send_json(send, 503, {"error": "source_unavailable", "detail": "not_ready"})
            return True
        try:
            with self.contexts.bind(principal), bound(principal):
                async with self.team_catalog.request(
                    runtime, current=self.contexts.catalog_current,
                    # Runtime selection is the accepted graph generation, not
                    # the host build's complete manifest.  Catalog evidence
                    # still intersects that graph with the authenticated
                    # transport context and rechecks it on exit.  Keeping the
                    # build manifest out of the request means one missed core
                    # migration cannot turn an unrelated node into an atomic
                    # permission failure for every Team-backed HTTP route.
                    selection=None,
                ):
                    # Validate snapshot/transport identity even for an owner
                    # operation that ultimately does not read any Profile.
                    self.team_catalog.hands()
                    with operation_scope(principal, execute):
                        if str(scope.get("path") or "") == "/v1/team/tree":
                            controller = next((controller for controller in self.module_queries.controllers
                                               if isinstance(controller, TeamHttpQuery)), None)
                            if controller is None:
                                raise GraphError("team_tree_unsupported", "Team domain read API is required")

                            def read_tree() -> object:
                                controller.api.list_roster()
                                return self.team_catalog.tree()

                            value = await execute(read_tree)
                            await send_json(response.send, 200, value)
                            handled = True
                        else:
                            handled = await super().try_handle(scope, receive, response.send)
                        if operation_failure is not None:
                            raise operation_failure
                        refreshed = await authenticate(web_request(scope))
                        if refreshed != principal:
                            raise GraphError("permission_denied", "Current HTTP credential changed")
                        self.contexts.transport_current()
                if not handled or not response.complete:
                    raise RuntimeError("Managed ordinary HTTP response did not complete")
        except GraphError as error:
            if scope.get("path") == "/v1/team/draft-decision":
                await send_json(send, authoring_error_status(error.code), {"error": error.code})
                return True
            forbidden = error.code in {"permission_denied", "profile_scope_invalid"}
            await send_json(send, 403 if forbidden else 503, {
                "error": "forbidden" if forbidden else "source_unavailable",
                "detail": error.code,
            })
            return True
        except PermissionError:
            await send_json(send, 403, {"error": "forbidden"})
            return True
        except OverflowError as error:
            await send_json(send, 413, {"error": str(error)})
            return True
        for message in response.messages:
            await send(message)
        return True


__all__ = ["ManagedHttpApiApplication", "TrustedHttpContexts"]
