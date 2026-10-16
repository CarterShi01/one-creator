"""Authorization errors with stable, non-sensitive reason codes."""


class AuthorizationError(ValueError):
    """Base error for invalid authorization state or commands."""


class AuthorizationConflict(AuthorizationError):
    """A compare-and-swap write observed a newer revision."""


class AuthorizationNotFound(AuthorizationError):
    """A requested tenant, scope, or assignment does not exist."""


class AuthorizationUnavailable(RuntimeError):
    """The authorization authority is unavailable and access must fail closed."""


__all__ = [
    "AuthorizationConflict",
    "AuthorizationError",
    "AuthorizationNotFound",
    "AuthorizationUnavailable",
]
