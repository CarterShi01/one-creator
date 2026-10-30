"""Refresh the official Plan lease outside business-request handling.

The private runtime owns the schedule, while Deployment owns the actual
Instance operation.  A refresh therefore runs in a bounded background loop;
Project, Work, and Expert requests only read the verified local cache.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
from typing import Any, AsyncIterator


Refresh = Callable[[Path], dict[str, Any]]
_LOGGER = logging.getLogger(__name__)


def _deployment_refresh(instance_root: Path) -> dict[str, Any]:
    # Import lazily so the ordinary OC App composition remains independent of
    # Deployment when Personal lifecycle management is not enabled.
    from deployment.pairing import refresh_activation

    return refresh_activation(instance_root)


class PlanLeaseRefresher:
    """Maintain one Instance-bound lease without blocking product requests."""

    def __init__(
        self,
        instance_root: Path,
        *,
        refresh: Refresh = _deployment_refresh,
        free_interval_seconds: float = 60.0,
        paid_interval_seconds: float = 6 * 60 * 60.0,
        retry_interval_seconds: float = 30.0,
    ) -> None:
        if min(free_interval_seconds, paid_interval_seconds, retry_interval_seconds) <= 0:
            raise ValueError("Plan lease refresh intervals must be positive")
        self.instance_root = instance_root
        self._refresh = refresh
        self._free_interval = free_interval_seconds
        self._paid_interval = paid_interval_seconds
        self._retry_interval = retry_interval_seconds
        self._task: asyncio.Task[None] | None = None
        self._stopping: asyncio.Event | None = None
        self.last_result: dict[str, Any] | None = None
        self.last_error: str | None = None

    @classmethod
    def from_environment(cls) -> "PlanLeaseRefresher | None":
        if os.environ.get("OC_PLAN_AUTO_REFRESH") != "1":
            return None
        raw_root = os.environ.get("CONTEXTOCTOPUS_INSTANCE_ROOT", "").strip()
        if not raw_root:
            raise RuntimeError(
                "OC_PLAN_AUTO_REFRESH requires CONTEXTOCTOPUS_INSTANCE_ROOT"
            )
        root = Path(raw_root)
        if not root.is_absolute():
            raise RuntimeError("CONTEXTOCTOPUS_INSTANCE_ROOT must be absolute")
        return cls(root)

    async def _run(self) -> None:
        assert self._stopping is not None
        delay = 0.0
        while not self._stopping.is_set():
            if delay:
                try:
                    await asyncio.wait_for(self._stopping.wait(), timeout=delay)
                    return
                except TimeoutError:
                    pass
            try:
                result = await asyncio.to_thread(self._refresh, self.instance_root)
                self.last_result = result
                self.last_error = None
                delay = (
                    self._free_interval
                    if result.get("plan_id") == "free"
                    else self._paid_interval
                )
            except asyncio.CancelledError:
                raise
            except Exception as error:  # A valid cached lease remains usable offline.
                self.last_error = type(error).__name__
                delay = self._retry_interval
                _LOGGER.warning(
                    "Plan lease refresh failed; the verified local cache remains authoritative (%s)",
                    type(error).__name__,
                )

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator["PlanLeaseRefresher"]:
        if self._task is not None:
            raise RuntimeError("Plan lease refresher is already running")
        self._stopping = asyncio.Event()
        self._task = asyncio.create_task(
            self._run(), name="contextoctopus-plan-lease-refresh",
        )
        try:
            yield self
        finally:
            self._stopping.set()
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
            self._stopping = None


__all__ = ["PlanLeaseRefresher"]
