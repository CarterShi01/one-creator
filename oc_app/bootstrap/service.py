"""Composition root for the long-running OC App service Host (managed Team only)."""

from __future__ import annotations

from dataclasses import replace

from contexture.server import ContextureOptions, compile_application

from oc_app.hosts.service.application import ServiceHost, transport_security
from oc_app.hosts.service.ratelimit import SignInRateLimit
from oc_app.hosts.service.web import WebEdge
from oc_app.http_api import build_http_api
from oc_app.platform.http import BearerAuthenticator
from storage import content_store_from_env

from .application import app as oc_application


def build_service_host(
    options: ContextureOptions,
    *,
    storage_catalog=None,
    sql_runtime=None,
    locale: str | None = None,
    graph_config=None,
    team_catalog=None,
    managed_graph_factory=None,
) -> ServiceHost:
    """Construct one object graph; do not open a listener or run a lifecycle.

    The managed graph is the only Team authority: every Host is composed with
    the accepted Team catalog and a managed graph (``managed_service_options``).
    Owner, releases, Team authoring, worker admission, Project navigation and
    Reconciliation pins attach inside the managed serving lifespan.
    """
    from .graph_managed import ManagedOCGraph
    from .graph_runtime import GraphRuntimeConfig
    from .graph_team import AcceptedTeamCatalog

    if options.transport != "streamable-http":
        raise ValueError("the unified OC App Host requires streamable-http transport")
    if (not isinstance(graph_config, GraphRuntimeConfig) or graph_config.mode != "managed"
            or not isinstance(team_catalog, AcceptedTeamCatalog) or not callable(managed_graph_factory)):
        raise ValueError("The OC service Host is managed-only: graph_config, team_catalog and "
                         "managed_graph_factory are required (see graph_managed.managed_service_options)")
    from .runtime import OcApplicationRuntime
    from .storage import configure_storage
    catalog, runtime = configure_storage(catalog=storage_catalog, runtime=sql_runtime)
    content_store = content_store_from_env(storage_root=catalog.instance_root)

    class ConfiguredRuntime(OcApplicationRuntime):
        def __init__(self):
            super().__init__(storage_catalog=catalog, sql_runtime=runtime,
                             content_store=content_store, team_catalog=team_catalog)

    application = replace(oc_application, channels=ConfiguredRuntime)
    compiled = compile_application(application)
    compiled.index.channels.services.reconciliation_api.managed_targets = True
    managed_graph = managed_graph_factory(compiled)
    if not isinstance(managed_graph, ManagedOCGraph) or managed_graph.compiled is not compiled:
        raise ValueError("Managed composition must share the compiled Index")
    if managed_graph.bridge.team_catalog is not team_catalog:
        raise ValueError("Managed composition must share the accepted Team catalog")
    mcp_surface = managed_graph.build_mcp_surface(options, locale=locale)
    authenticate = BearerAuthenticator(options.auth)
    from .graph_http import ManagedHttpApiApplication
    from .graph_managed import GraphStatusHttp
    human_api = build_http_api(compiled.index.channels.services, authenticate)
    browser_origins = getattr(human_api, "browser_origins", ())
    # Team reads come from the served generation (single authority).
    http_surface = ManagedHttpApiApplication(
        human_api,
        runtime=managed_graph.runtime, team_catalog=team_catalog,
        contexts=managed_graph.http_contexts(),
    )
    http_surface = GraphStatusHttp(http_surface, managed_graph, authenticate)
    from .space import ManagedTeamSpace
    compiled.index.channels.services.space_api.team = ManagedTeamSpace(
        managed_graph, record_change=compiled.index.channels.services.operations_api.record_projection,
    )
    if getattr(human_api, "space", None) is not None:
        human_api.space.after_team_commit = lambda: managed_graph.publish_head(
            reason="import Team files into the space")
    if getattr(human_api, "sharing", None) is not None:
        human_api.sharing.after_team_commit = lambda: managed_graph.publish_head(
            reason="accept an explicitly reviewed Team resource package")
    if getattr(human_api, "server_info", None) is not None:
        # The served Runtime role map is answered by the outermost (managed
        # graph) surface, so role-map composition must route through it.
        human_api.server_info.handle = http_surface.try_handle
    if human_api.changes is not None:
        human_api.changes.handle = http_surface.try_handle
    return ServiceHost(
        compiled=compiled,
        server=mcp_surface.server,
        mcp=mcp_surface.application,
        http=http_surface,
        authenticate=authenticate,
        security=transport_security(options, mcp_surface.transport),
        browser_origins=browser_origins,
        web=WebEdge.from_environment(),
        rate_limit=SignInRateLimit.from_environment(),
    )


__all__ = ["build_service_host"]
