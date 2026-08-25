"""Stable WorkItem domain failures."""


class WorkItemDomainError(ValueError):
    pass


__all__ = ["WorkItemDomainError"]
