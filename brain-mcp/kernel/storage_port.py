"""Brain-side port for the top-level Storage custody boundary.

Domains consume stable store ids through this module. Only the composition
root may bind the concrete top-level ``storage`` package, after all required
activation evidence has passed. An unbound port is an error unless an isolated
test explicitly injects its own path into the domain under test.
"""

from __future__ import annotations

import os


_API = None
_DESK_FACTORY = None
_DESK_ERRORS = {}


def configure(api, *, desk_factory=None, desk_errors=None):
    """Bind one already-validated Storage API for the process."""
    global _API, _DESK_FACTORY, _DESK_ERRORS
    if api is None:
        raise RuntimeError("Storage API is required")
    if _API is not None and _API is not api:
        raise RuntimeError("Storage port is already configured")
    _API = api
    if desk_factory is not None:
        if not callable(desk_factory):
            raise RuntimeError("Desk factory must be callable")
        _DESK_FACTORY = desk_factory
    if desk_errors is not None:
        if not isinstance(desk_errors, dict):
            raise RuntimeError("Desk error mapping must be a dict")
        _DESK_ERRORS = {str(code): tuple(types) for code, types in desk_errors.items()}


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


def provider_home(provider="hermes", instance="default"):
    """Resolve provider-native state without exposing it as an OC business root."""
    if _API is None:
        raise RuntimeError("Storage port is not configured")
    return os.fspath(_API.provider_home(provider, instance).path)


def desk(value=None, *, audit=None):
    """Return one principal-scoped Desk handle; never expose its physical root."""
    if _DESK_FACTORY is None:
        raise RuntimeError("Storage Desk port is not configured")
    owner = principal(value)
    return _DESK_FACTORY(owner, audit=audit)


def desk_error_code(error):
    """Classify adapter errors without importing the top-level Storage package here."""
    for code in ("audit_failed", "not_found", "conflict", "quota_exceeded",
                 "invalid_request"):
        if isinstance(error, _DESK_ERRORS.get(code, ())):
            return code
    # Offline injected adapters use the same public exception names without
    # configuring the production port.  Do not collapse arbitrary runtime
    # failures into a caller validation error.
    names = {kind.__name__ for kind in type(error).__mro__}
    for code, known in (
            ("audit_failed", {"DeskAuditError"}),
            ("not_found", {"DeskNotFound"}),
            ("conflict", {"DeskConflict"}),
            ("quota_exceeded", {"DeskQuotaExceeded"}),
            ("invalid_request", {"DeskTypeError", "UnsafePath", "StorageLocationError",
                                 "ValueError", "TypeError"})):
        if names & known:
            return code
    return "unavailable"
