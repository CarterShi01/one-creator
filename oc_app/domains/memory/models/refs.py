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


def memory_ref(scope: str, name: str) -> str:
    if scope == "global":
        decoded = unquote(str(name or ""))
        if decoded not in GLOBAL_NAMES:
            raise MemoryReferenceError("invalid global Memory document")
        return f"memory://global/{quote(decoded, safe='-._~')}"
    if scope == "project":
        return f"memory://project/{_project(name)}"
    raise MemoryReferenceError("invalid Memory scope")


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
