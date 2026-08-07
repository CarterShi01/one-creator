"""WorkItem runtime errors."""


class WorkItemError(RuntimeError):
    code = "workitem-error"


class WorkItemNotFound(WorkItemError):
    code = "not-found"


class WorkItemConflict(WorkItemError):
    code = "conflict"


class WorkItemCorrupt(WorkItemError):
    code = "corrupt"


class WorkItemValidationError(WorkItemError):
    code = "validation"
