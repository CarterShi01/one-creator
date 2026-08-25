"""Process-level liveness, readiness, and deployment endpoints."""

from .health import handle_liveness

__all__ = ["handle_liveness"]
