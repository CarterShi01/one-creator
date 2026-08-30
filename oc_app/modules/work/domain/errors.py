class WorkConflictError(RuntimeError):
    """A caller attempted to mutate a stale Kanboard Task revision."""


__all__ = ["WorkConflictError"]
