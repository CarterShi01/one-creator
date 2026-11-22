"""Stable identifiers shared without coupling owner modules to each other."""

from __future__ import annotations

from urllib.parse import quote


TASK_REF_PREFIX = "work://task/"

#: The Project folders a person edits on the page (new page, folders, move,
#: recycle). The single definition: the Project owner enforces it and reports
#: it on its listings; the space marks the same folders editable.
PROJECT_EDITABLE_COLLECTIONS = ("notes", "resources")


class StableReferenceError(ValueError):
    pass


def _task(task_id: object) -> str:
    task = str(task_id or "")
    if not task.isdigit() or int(task) < 1:
        raise StableReferenceError("invalid Task id")
    return str(int(task))


def task_ref(task_id: object) -> str:
    """The persisted identity of one Task; Task ids are global (ADR 0156)."""

    return f"{TASK_REF_PREFIX}{_task(task_id)}"


def task_id_from_ref(ref: object) -> str:
    """Return the Task id named by exactly ``work://task/{id}``."""

    value = str(ref or "").strip().rstrip("/")
    if not value.startswith(TASK_REF_PREFIX):
        raise StableReferenceError("a Task ref must be work://task/{id}")
    return _task(value.removeprefix(TASK_REF_PREFIX))


def task_context_ref(task_id: object, path: str = "") -> str:
    parts = [part for part in str(path or "").strip("/").split("/") if part]
    if any(part in {".", ".."} or "\x00" in part for part in parts):
        raise StableReferenceError("invalid Task Context path")
    suffix = "" if not parts else "/" + "/".join(
        quote(part, safe="-._~") for part in parts
    )
    return f"{task_ref(task_id)}/context{suffix}"


__all__ = [
    "PROJECT_EDITABLE_COLLECTIONS", "StableReferenceError", "TASK_REF_PREFIX", "task_context_ref", "task_id_from_ref",
    "task_ref",
]
