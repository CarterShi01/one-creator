"""Stable runtime-provider error taxonomy; no HTTP client details leak upward."""


class RuntimeProviderError(RuntimeError):
    code = "provider_error"
    availability = "unknown"


class RuntimeProviderUnavailable(RuntimeProviderError):
    code = "provider_unavailable"
    availability = "unavailable"


class RuntimeProviderUnauthorized(RuntimeProviderError):
    code = "provider_unauthorized"
    availability = "unauthorized"


class RuntimeProviderNotFound(RuntimeProviderError):
    code = "provider_not_found"
    availability = "available"


class RuntimeProviderInvalidResponse(RuntimeProviderError):
    code = "provider_invalid_response"
    availability = "unknown"


class RuntimeProviderRejected(RuntimeProviderError):
    code = "provider_rejected"
    availability = "available"


class RuntimeBindingConflict(RuntimeError):
    """A binding/link idempotency or CAS invariant was violated."""


__all__ = [
    "RuntimeProviderError", "RuntimeProviderInvalidResponse",
    "RuntimeProviderNotFound", "RuntimeProviderUnauthorized",
    "RuntimeProviderUnavailable", "RuntimeProviderRejected", "RuntimeBindingConflict",
]
