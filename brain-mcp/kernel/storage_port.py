"""Brain-side port for the top-level Storage custody boundary.

Domains consume stable store ids through this module.  Only the composition
root may bind the concrete top-level ``storage`` package, after all required
activation evidence has passed.  With no binding the legacy address graph is
left intact for isolated tests and the pre-cutover deployment.
"""

from __future__ import annotations

import os


_API = None


def configure(api):
    """Bind one already-validated Storage API for the process."""
    global _API
    if api is None:
        raise RuntimeError("Storage API is required")
    if _API is not None and _API is not api:
        raise RuntimeError("Storage port is already configured")
    _API = api


def configured():
    return _API is not None


def principal(value=None):
    """Resolve the current storage tenant without consulting provider Home."""
    if value:
        return value
    try:
        import principal_ctx
        value = principal_ctx.current_or(None)
    except Exception:  # noqa: BLE001 - offline tools use the process principal below.
        value = None
    return value or os.environ.get("OC_MCP_PRINCIPAL") or "founder"


def location(store_id, **scope):
    if _API is None:
        raise RuntimeError("Storage port is not configured")
    return os.fspath(_API.location(store_id, **scope).path)


def collection(store_id, **scope):
    if _API is None:
        raise RuntimeError("Storage port is not configured")
    return os.fspath(_API.collection_path(store_id, **scope))


def container(store_id, **scope):
    if _API is None:
        raise RuntimeError("Storage port is not configured")
    return os.fspath(_API.container_path(store_id, **scope))
