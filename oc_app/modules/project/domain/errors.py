"""Project business failures."""

from oc_app.kernel.failures import InvalidInput


class ProjectDomainError(InvalidInput):
    pass


__all__ = ["ProjectDomainError"]
