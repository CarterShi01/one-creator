"""Periodic trigger for the Work dispatch sweep inside the serving process.

Every lease operation already expires overdue holds on its way in.  What needs
a clock is the other half of the sweep: noticing that offered Tasks have waited
too long when no Agent calls and nobody has the Workspace open.  It runs in the
OC App process because that is where a published Message reaches the
notification routes.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

_LOG = logging.getLogger("oc_app.hosts.service.dispatch_sweeper")


def sweep_interval_seconds(settings: Any) -> int:
    """Check often enough that a reminder is at most a quarter threshold late."""

    return max(30, min(int(settings.unclaimed_seconds) // 4, 300))


def start_dispatch_sweeper(lease_api: Any, *, interval: float | None = None,
                           stop: threading.Event | None = None,
                           automation: Any | None = None) -> threading.Thread:
    """Start the background sweeper for one serving process."""

    settings = lease_api.settings
    period = float(interval) if interval is not None else float(sweep_interval_seconds(settings))
    stopped = stop or threading.Event()

    def loop() -> None:
        while not stopped.wait(period):
            try:
                lease_api.sweep_unattended()
            except Exception:
                # The next round tries again; a failed sweep changes no state.
                _LOG.exception("Work dispatch sweep failed")
            if automation is not None:
                try:
                    # Pushes held while a router was on duty, now owed to the person.
                    automation.release_deferred_push()
                except Exception:
                    _LOG.exception("Releasing held pushes failed")

    thread = threading.Thread(target=loop, name="oc-work-dispatch-sweeper", daemon=True)
    thread.start()
    return thread


__all__ = ["start_dispatch_sweeper", "sweep_interval_seconds"]
