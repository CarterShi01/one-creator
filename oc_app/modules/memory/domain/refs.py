"""Stable Memory identities; physical paths remain inside the adapter."""

from dataclasses import dataclass
import re
from urllib.parse import quote, unquote, urlsplit


GLOBAL_NAMES = frozenset({"MEMORY.md", "USER.md", "global-notes.md"})
_PROJECT = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")


class MemoryReferenceError(ValueError):
    pass


def _project(value: str) -> str:
    text = str(value or "")
    if not _PROJECT.fullmatch(text):
        raise MemoryReferenceError("invalid project Memory name")
    return text


@dataclass(frozen=True)
class MemoryRef:
    scope: str
    name: str

    @property
    def uri(self) -> str:
        return memory_ref(self.scope, self.name)


@dataclass(frozen=True)
class TaskContextRef:
    """Stable address for execution material stored by Memory.

    The Task and its lifecycle remain Kanboard-owned.  This reference only
    identifies the Markdown body; it deliberately contains no derived Root
    membership so it stays stable when dependency links are repaired.
    """

    project: str
    task_id: str
    path: str = ""

    @property
    def uri(self) -> str:
        return task_context_ref(self.project, self.task_id, self.path)


def memory_ref(scope: str, name: str) -> str:
    if scope == "global":
        decoded = unquote(str(name or ""))
        if decoded not in GLOBAL_NAMES:
            raise MemoryReferenceError("invalid global Memory document")
        return f"memory://global/{quote(decoded, safe='-._~')}"
    if scope == "project":
        return f"memory://project/{_project(name)}"
    raise MemoryReferenceError("invalid Memory scope")


def task_context_ref(project: str, task_id: str, path: str = "") -> str:
    task = str(task_id or "")
    if not task.isdigit() or int(task) < 1:
        raise MemoryReferenceError("invalid Task Context id")
    parts = [part for part in str(path or "").strip("/").split("/") if part]
    if any(part in {".", ".."} or "\x00" in part for part in parts):
        raise MemoryReferenceError("invalid Task Context path")
    suffix = "" if not parts else "/" + "/".join(quote(part, safe="-._~") for part in parts)
    return f"memory://project/{_project(project)}/tasks/{task}/context{suffix}"


def parse_task_context_ref(value: str) -> TaskContextRef:
    parsed = urlsplit(str(value or ""))
    parts = [unquote(part) for part in parsed.path.split("/") if part]
    if (parsed.scheme != "memory" or parsed.netloc != "project"
            or parsed.query or parsed.fragment or len(parts) < 4
            or parts[1] != "tasks" or parts[3] != "context"):
        raise MemoryReferenceError("invalid Task Context ref")
    project = _project(parts[0])
    task = parts[2]
    if not task.isdigit() or int(task) < 1:
        raise MemoryReferenceError("invalid Task Context id")
    tail = parts[4:]
    if any(part in {".", ".."} or "\x00" in part for part in tail):
        raise MemoryReferenceError("invalid Task Context path")
    return TaskContextRef(project, task, "/".join(tail))


def parse_memory_ref(value: str) -> MemoryRef:
    parsed = urlsplit(str(value or ""))
    parts = [part for part in parsed.path.split("/") if part]
    if parsed.scheme != "memory" or parsed.query or parsed.fragment or len(parts) != 1:
        raise MemoryReferenceError("invalid Memory ref")
    if parsed.netloc == "global":
        name = unquote(parts[0])
        if name not in GLOBAL_NAMES:
            raise MemoryReferenceError("invalid global Memory document")
        return MemoryRef("global", name)
    if parsed.netloc == "project":
        return MemoryRef("project", _project(parts[0]))
    raise MemoryReferenceError("invalid Memory ref")
