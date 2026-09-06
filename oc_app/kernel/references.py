"""Stable identifiers shared without coupling owner modules to each other."""

from __future__ import annotations

import re
from urllib.parse import quote


_PROJECT = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")


class StableReferenceError(ValueError):
    pass


def task_context_ref(project: str, task_id: str, path: str = "") -> str:
    selected_project = str(project or "")
    if not _PROJECT.fullmatch(selected_project):
        raise StableReferenceError("invalid project Memory name")
    task = str(task_id or "")
    if not task.isdigit() or int(task) < 1:
        raise StableReferenceError("invalid Task Context id")
    parts = [part for part in str(path or "").strip("/").split("/") if part]
    if any(part in {".", ".."} or "\x00" in part for part in parts):
        raise StableReferenceError("invalid Task Context path")
    suffix = "" if not parts else "/" + "/".join(
        quote(part, safe="-._~") for part in parts
    )
    return f"memory://project/{selected_project}/tasks/{task}/context{suffix}"


__all__ = ["StableReferenceError", "task_context_ref"]
