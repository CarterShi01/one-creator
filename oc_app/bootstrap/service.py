"""Composition root for the long-running OC App service Host."""

from __future__ import annotations

from dataclasses import replace
import os
from typing import Any

from contexture.server import ContextureOptions, compile_application

from oc_app.hosts.service.application import ServiceHost, transport_security
from oc_app.hosts.service.mcp import build_mcp_surface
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
    graph_manifest=None,
    graph_contracts=None,
    graph_adapter: Any = None,
    graph_adapter_factory=None,
    team_catalog=None,
    graph_http_contexts=None,
    team_authoring_factory=None,
    worker_capabilities=None,
    project_navigation_factory=None,
    reconciliation_versions=None,
    managed_graph_factory=None,
) -> ServiceHost:
    """Construct one object graph; do not open a listener or run a lifecycle."""
    if options.transport != "streamable-http":
        raise ValueError("the unified OC App Host requires streamable-http transport")
    if (graph_adapter_factory is not None or team_catalog is not None
            or graph_http_contexts is not None or team_authoring_factory is not None
            or worker_capabilities is not None or project_navigation_factory is not None
            or reconciliation_versions is not None):
        from .graph_runtime import GraphRuntimeConfig
        if not isinstance(graph_config, GraphRuntimeConfig) or graph_config.mode != "managed":
            raise ValueError("Accepted Team catalog and adapter factory require explicit managed mode")
    if graph_http_contexts is not None and (team_catalog is None or managed_graph_factory is not None):
        raise ValueError("Managed HTTP contexts require the accepted Team catalog")
    if graph_adapter_factory is not None and (graph_adapter is not None or not callable(graph_adapter_factory)):
        raise ValueError("State one explicit managed adapter factory or an adapter")
    if team_authoring_factory is not None and (
            team_catalog is None or not callable(team_authoring_factory)):
        raise ValueError("Managed Team authoring requires one trusted factory and accepted catalog")
    if worker_capabilities is not None and (
        team_catalog is None or not callable(getattr(worker_capabilities, "verify", None))
        or not callable(getattr(worker_capabilities, "hold", None))
    ):
        raise ValueError("Managed worker execution requires trusted capabilities and accepted Team catalog")
    if project_navigation_factory is not None and not callable(project_navigation_factory):
        raise ValueError("Managed Project navigation requires one trusted factory")
    if reconciliation_versions is not None and (
        not callable(getattr(reconciliation_versions, "capture", None))
        or not callable(getattr(reconciliation_versions, "hold", None))
    ):
        raise ValueError("Managed Reconciliation requires trusted version capture and async fence")
    from .runtime import OcApplicationRuntime
    from .storage import configure_storage
    catalog, runtime = configure_storage(catalog=storage_catalog, runtime=sql_runtime)
    content_environment = dict(os.environ)
    content_environment.setdefault("OC_STORAGE_ROOT", str(catalog.instance_root))
    content_store = content_store_from_env(content_environment)

    class ConfiguredRuntime(OcApplicationRuntime):
        def __init__(self):
            super().__init__(storage_catalog=catalog, sql_runtime=runtime,
                             content_store=content_store,
                             **({} if team_catalog is None else {"team_catalog": team_catalog}))

    application = replace(oc_application, channels=ConfiguredRuntime)
    compiled = compile_application(application)
    if worker_capabilities is not None:
        compiled.index.channels.services.task_sessions_api.execution_support = worker_capabilities
    if reconciliation_versions is not None:
        compiled.index.channels.services.reconciliation_api.target_versions = reconciliation_versions
    if team_catalog is not None or project_navigation_factory is not None or reconciliation_versions is not None:
        compiled.index.channels.services.reconciliation_api.managed_targets = True
    managed_graph = None
    if managed_graph_factory is not None:
        # Production managed composition: owner/releases open in the MCP
        # serving lifespan; the static bootstrap seam is not consulted.
        from .graph_managed import ManagedOCGraph
        from .graph_runtime import GraphRuntimeConfig
        if (not isinstance(graph_config, GraphRuntimeConfig) or graph_config.mode != "managed"
                or graph_adapter is not None or graph_adapter_factory is not None):
            raise ValueError("Managed composition requires managed mode and no other adapter")
        managed_graph = managed_graph_factory(compiled)
        if not isinstance(managed_graph, ManagedOCGraph) or managed_graph.compiled is not compiled:
            raise ValueError("Managed composition must share the compiled Index")
    if graph_adapter_factory is not None:
        graph_adapter = graph_adapter_factory(compiled)
    from .graph_runtime import GraphBootstrapResult, bootstrap_graph
    graph = (GraphBootstrapResult(compiled, "managed", managed=managed_graph)
             if managed_graph is not None else bootstrap_graph(
        compiled, dataset="runtime", config=graph_config,
        manifest=graph_manifest, contracts=graph_contracts, adapter=graph_adapter,
    ))
    if team_authoring_factory is not None:
        if graph_adapter is None:
            raise ValueError("Managed Team authoring requires the trusted owner adapter")
        from .graph_authoring import NativeTeamAuthoring
        authoring = team_authoring_factory(compiled, graph_adapter)
        if (not isinstance(authoring, NativeTeamAuthoring)
                or authoring.owner is not graph_adapter.owner
                or authoring.provider.bridge.channels.compiled is not compiled
                or authoring.provider.bridge.team_catalog is not team_catalog):
            raise ValueError("Team authoring must share the accepted owner, compiled Index and catalog")
        team_api = compiled.index.channels.services.team_api
        if team_api.expertcompose is not None or team_api.managed_authoring is not None:
            raise ValueError("Team managed Graph permits only one authoring authority")
        team_api.managed_authoring = authoring
    if project_navigation_factory is not None:
        if graph_adapter is None:
            raise ValueError("Managed Project navigation requires the trusted owner adapter")
        from .project_navigation import ProjectNavigationProducer
        navigation = project_navigation_factory(compiled, graph_adapter)
        project_api = compiled.index.channels.services.project_api
        if (not isinstance(navigation, ProjectNavigationProducer)
                or navigation.owner is not graph_adapter.owner
                or navigation.project_api is not project_api
                or project_api.navigation_producer is not None):
            raise ValueError("Project navigation must share the accepted owner and public Project API")
        project_api.navigation_producer = navigation
    mcp_surface = (graph.managed.build_mcp_surface(options, locale=locale)
                   if graph.mode == "managed" else
                   build_mcp_surface(compiled, options, locale=locale))
    authenticate = BearerAuthenticator(options.auth)
    runtime_handle = compiled.index.channels
    http_surface = build_http_api(runtime_handle.services, authenticate)
    if team_catalog is not None and managed_graph is not None:
        # B1: Team reads come from the served generation (single authority).
        from .graph_http import ManagedHttpApiApplication
        if managed_graph.bridge.team_catalog is not team_catalog:
            raise ValueError("Managed composition must share the accepted Team catalog")
        http_surface = ManagedHttpApiApplication(
            http_surface, runtime=managed_graph.runtime, team_catalog=team_catalog,
            contexts=managed_graph.http_contexts(),
        )
    elif team_catalog is not None:
        if graph_adapter is None:
            raise ValueError("Managed Team HTTP requires the trusted runtime adapter")
        from .graph_http import ManagedHttpApiApplication, TrustedHttpContexts
        if not isinstance(graph_http_contexts, TrustedHttpContexts):
            raise ValueError("Managed Team catalog requires trusted live HTTP contexts")
        http_surface = ManagedHttpApiApplication(
            http_surface, runtime=graph_adapter.runtime, team_catalog=team_catalog,
            contexts=graph_http_contexts,
        )
    if managed_graph is not None:
        from .graph_managed import GraphStatusHttp
        http_surface = GraphStatusHttp(http_surface, managed_graph, authenticate)
    return ServiceHost(
        compiled=compiled,
        server=mcp_surface.server,
        mcp=mcp_surface.application,
        http=http_surface,
        authenticate=authenticate,
        security=transport_security(options, mcp_surface.transport),
    )


__all__ = ["build_service_host"]
