"""Stable internal Task runtime errors mapped to protocol errors in P4."""


class TaskError(RuntimeError):
    code = "task-error"


class ValidationError(TaskError):
    code = "validation-error"


class Conflict(TaskError):
    code = "conflict"


class TaskNotFound(TaskError):
    code = "task-not-found"


class TaskNotCancelable(TaskError):
    code = "task-not-cancelable"


class NotAllowed(TaskError):
    code = "not-allowed"


class StoreCorrupt(TaskError):
    code = "store-corrupt"
