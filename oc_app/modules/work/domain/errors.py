from oc_app.kernel.failures import RevisionConflict


class WorkConflictError(RevisionConflict):
    """A caller attempted to mutate a stale Task revision."""


class LeaseConflict(WorkConflictError):
    """Another holder owns the Task, or the lease changed underneath a writer."""

class WorkBoundaryMigrationRequired(RevisionConflict):
    error_code = "work_boundary_migration_required"

    def __init__(self) -> None:
        super().__init__("Installed Work data needs an approved affair-boundary migration; run the offline preview before enabling writes.")


__all__ = ["LeaseConflict", "WorkConflictError", "WorkBoundaryMigrationRequired"]
