class WorkConflictError(RuntimeError):
    """A caller attempted to mutate a stale Task revision."""


class LeaseConflict(WorkConflictError):
    """Another holder owns the Task, or the lease changed underneath a writer."""


__all__ = ["LeaseConflict", "WorkConflictError"]
