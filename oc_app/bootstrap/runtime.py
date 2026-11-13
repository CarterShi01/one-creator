"""The one Contexture lifecycle handle for the OC application."""

from __future__ import annotations

import os
from typing import Any

from contexture import Channels

from ..capabilities.team.external_mcp.catalog import declared_bindings
from ..platform.connectors import configured_gateway
from ..platform.connectors.agent_gateway import ExternalToolStatusRegistry
from ..modules.plan import PlanLeaseRefresher
from .services import ApplicationServices


class OcApplicationRuntime(Channels):
    """Keep in-process services separate from lifecycle-aware connections.

    Contexture deliberately accepts one application handle.  OC uses that
    handle as a composition envelope: ``services`` is a plain object graph;
    ``agent_gateway`` is an outbound connection and is the only member opened
    by the framework lifecycle today.
    """

    def __init__(self, *, services: ApplicationServices | None = None,
                 gateway: Any = None, plan_lease_refresher: Any = None,
                 **service_options: Any) -> None:
        bindings = declared_bindings()
        registry = (getattr(gateway, "registry", None) if gateway is not None else None)
        registry = registry or ExternalToolStatusRegistry(bindings)
        self.agent_gateway = (configured_gateway(bindings=bindings, registry=registry)
                              if gateway is None else gateway)
        self.plan_lease_refresher = (
            PlanLeaseRefresher.from_environment()
            if plan_lease_refresher is None else plan_lease_refresher
        )
        if services is None:
            # Every real MCP/HTTP Host runs on Authorization.  The legacy
            # composition mode exists only for isolated tests and migration
            # readers that instantiate ApplicationServices directly.
            configured = os.environ.get("OC_AUTHORIZATION_ENFORCED")
            service_options.setdefault(
                "authorization_enforced",
                True if configured is None else configured == "1",
            )
            self.services = ApplicationServices(
                external_tool_status_registry=registry, **service_options
            )
        else:
            self.services = services
        from ..modules.space.application.watcher import SpaceChangeWatcher
        folder = getattr(self.services, "space_api", None)
        watch_path = getattr(getattr(folder, "folder", None), "watch_path", None)
        self.space_watcher = SpaceChangeWatcher(
            watch_path() if callable(watch_path) else None,
            self.services.resource_changes,
        ) if callable(watch_path) else None

    async def open(self) -> None:
        lifecycle = getattr(self.agent_gateway, "lifespan", None)
        if callable(lifecycle):
            self.agent_gateway = await self.enter(lifecycle())
        refresh_lifecycle = getattr(self.plan_lease_refresher, "lifespan", None)
        if callable(refresh_lifecycle):
            self.plan_lease_refresher = await self.enter(refresh_lifecycle())
        if self.space_watcher is not None:
            self.space_watcher = await self.enter(self.space_watcher.lifespan())

    async def close(self) -> None:
        # ``enter`` owns transport unwinding.  Clearing no application service
        # references here is intentional: HTTP and MCP share this stable graph
        # for the whole Host lifespan.
        return None


__all__ = ["OcApplicationRuntime"]
