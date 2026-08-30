"""Narrow machine protocols for non-Agent workloads."""

from .activity import ActivityHttpApplication
from .activity import ROUTES as ACTIVITY_ROUTES

__all__ = [
    "ACTIVITY_ROUTES", "ActivityHttpApplication",
]
