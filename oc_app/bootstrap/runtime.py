"""The one Contexture lifecycle handle for the OC application."""

from __future__ import annotations

import os
from typing import Any

from contexture import Channels

from ..platform.connectors.agent_gateway import ExternalToolStatusRegistry
from ..modules.plan import PlanLeaseRefresher
from .services import ApplicationServices


class OcApplicationRuntime(Channels):
    """Keep in-process services separate from lifecycle-aware connections.

    Contexture deliberately accepts one application handle.  OC uses that
    handle as a composition envelope: ``services`` is a plain object graph;
    the lease refresher and the space watcher are the lifecycle-aware members.
    Team's external-tool gateway channel was removed in 2026-11, so the System
    external-tools registry has no bindings.
    """

    def __init__(self, *, services: ApplicationServices | None = None,
                 plan_lease_refresher: Any = None,
                 **service_options: Any) -> None:
        registry = ExternalToolStatusRegistry(())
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
