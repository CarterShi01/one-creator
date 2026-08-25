"""Build the explicit REST surface over the same compiled Runtime/Index."""

from __future__ import annotations

from typing import Any

from contexture.web import RestSurface

from ..authentication import BearerAuthenticator
from .routes import HUMAN_ROUTES


def build_rest_surface(compiled: Any, authenticate: BearerAuthenticator) -> RestSurface:
    return RestSurface(
        compiled.runtime(),
        routes=HUMAN_ROUTES,
        authenticate=authenticate,
        # Workspace may carry an 8 MiB binary through a JSON/base64 envelope.
        max_body_bytes=12 * 1024 * 1024,
    )


__all__ = ["build_rest_surface"]
