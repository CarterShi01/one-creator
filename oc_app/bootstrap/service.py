"""Composition root for the long-running OC App service Host."""

from __future__ import annotations
from dataclasses import replace
import os

from storage import OpenVikingConfig, OpenVikingStore

from contexture.server import ContextureOptions, compile_application

from oc_app.hosts.service.application import ServiceHost, transport_security
from oc_app.hosts.service.mcp import build_mcp_surface
from oc_app.http_api import build_http_api
from oc_app.platform.http import BearerAuthenticator

from .application import app as oc_application


def build_service_host(options: ContextureOptions, *, storage_catalog=None, sql_runtime=None) -> ServiceHost:
    """Construct one object graph; do not open a listener or run a lifecycle."""
    if options.transport != "streamable-http":
        raise ValueError("the unified OC App Host requires streamable-http transport")
    config = OpenVikingConfig.from_env()
    content_store = OpenVikingStore(config)
    content_owner = os.environ.get("OC_DESK_OWNER")
    if not content_owner:
        raise ValueError("OpenViking content requires explicit OC_DESK_OWNER")
    from .runtime import OcApplicationRuntime
    from .storage import configure_storage
    catalog, runtime = configure_storage(catalog=storage_catalog, runtime=sql_runtime)

    class ConfiguredRuntime(OcApplicationRuntime):
        def __init__(self):
            super().__init__(storage_catalog=catalog, sql_runtime=runtime,
                             content_store=content_store, content_owner=content_owner)

    application = replace(oc_application, channels=ConfiguredRuntime)
    compiled = compile_application(application)
    mcp_surface = build_mcp_surface(compiled, options)
    authenticate = BearerAuthenticator(options.auth)
    runtime_handle = compiled.index.channels
    return ServiceHost(
        compiled=compiled,
        server=mcp_surface.server,
        mcp=mcp_surface.application,
        http=build_http_api(runtime_handle.services, authenticate),
        authenticate=authenticate,
        security=transport_security(options, mcp_surface.transport),
    )


__all__ = ["build_service_host"]
