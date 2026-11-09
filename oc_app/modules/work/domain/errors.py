class WorkConflictError(RuntimeError):
    """A caller attempted to mutate a stale Task revision."""


__all__ = ["WorkConflictError"]
