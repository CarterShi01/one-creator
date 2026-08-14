"""Stable Memory identities; physical paths never cross this boundary."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote, unquote, urlsplit

from storage.model import StorageLocationError, validate_scope_value


GLOBAL_NAMES = frozenset({"MEMORY.md", "USER.md", "global-notes.md"})


@dataclass(frozen=True)
class MemoryRef:
    scope: str
    name: str

    @property
    def uri(self) -> str:
        return memory_ref(self.scope, self.name)


def _global_name(value) -> str:
    name = unquote(str(value or ""))
    if name not in GLOBAL_NAMES:
        raise StorageLocationError("invalid global Memory document")
    return name


def memory_ref(scope: str, name: str) -> str:
    if scope == "global":
        return "memory://global/%s" % quote(_global_name(name), safe="-._~")
    if scope == "project":
        return "memory://project/%s" % validate_scope_value("project", name)
    raise StorageLocationError("invalid Memory scope")


def parse_memory_ref(value: str) -> MemoryRef:
    parsed = urlsplit(str(value or ""))
    if parsed.scheme != "memory" or parsed.query or parsed.fragment:
        raise StorageLocationError("invalid Memory ref")
    parts = [part for part in parsed.path.split("/") if part]
    if parsed.netloc == "global" and len(parts) == 1:
        return MemoryRef("global", _global_name(parts[0]))
    if parsed.netloc == "project" and len(parts) == 1:
        return MemoryRef("project", validate_scope_value("project", parts[0]))
    raise StorageLocationError("invalid Memory ref")
