"""Narrow machine protocols for non-Agent workloads."""

from .activity import ActivityHttpApplication
from .activity import ROUTES as ACTIVITY_ROUTES
from .runner import ROUTES as RUNNER_ROUTES
from .runner import RunnerHttpApplication

__all__ = [
    "ACTIVITY_ROUTES", "ActivityHttpApplication",
    "RUNNER_ROUTES", "RunnerHttpApplication",
]
