"""The one stable, lazy Contexture application declaration for OC App.

Concrete services are assembled by :mod:`oc_app.bootstrap`; importing this
module only exposes declarations and performs no storage or network I/O.
"""

from .bootstrap.application import (
    AreasResource,
    CurrentFocusResource,
    GoalObjectShapesResource,
    GoalsResource,
    ProjectIndexResource,
    app,
)

__all__ = [
    "AreasResource",
    "CurrentFocusResource",
    "GoalObjectShapesResource",
    "GoalsResource",
    "ProjectIndexResource",
    "app",
]
