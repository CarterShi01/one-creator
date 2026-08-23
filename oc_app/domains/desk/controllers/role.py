"""Desk controllers over a host-bound, principal-scoped Storage repository."""

from __future__ import annotations

import base64

from contexture import Role, Tool

from ..use_cases import list_metadata, mkdir, move, read, restore, stat, trash, write


def _repository(tool: Tool):
    """The host resolves the principal and constructs this repository first."""
    return tool.channels.desk_repository


class ListDesk(Tool):
    def __init__(self) -> None:
        super().__init__(name="list", description="List one directory in the bound Central Desk.", read_only=True)

    async def invoke(self, path: str = "", limit: int = 200) -> dict:
        return list_metadata(_repository(self), path, limit=limit)


class StatDesk(Tool):
    def __init__(self) -> None:
        super().__init__(name="stat", description="Read metadata and strong etag for one Desk entry.", read_only=True)

    async def invoke(self, path: str = "") -> dict:
        return stat(_repository(self), path)


class ReadDesk(Tool):
    def __init__(self) -> None:
        super().__init__(name="read", description="Read a bounded Desk file body.", read_only=True)

    async def invoke(self, path: str, byte_budget: int = 262_144) -> dict:
        value = dict(read(_repository(self), path, byte_budget=byte_budget))
        data = value.pop("data")
        mime = str(value.get("mime_type") or "")
        if mime.startswith("text/") or mime in {"application/json", "application/yaml", "application/x-ndjson"}:
            try:
                value.update(content=data.decode("utf-8"), encoding="utf-8")
                return value
            except UnicodeDecodeError:
                pass
        value.update(content=base64.b64encode(data).decode("ascii"), encoding="base64")
        return value


class WriteDesk(Tool):
    def __init__(self) -> None:
        super().__init__(name="write", description="Create or CAS-replace a Desk file.")

    async def invoke(self, path: str, content: str, encoding: str = "utf-8",
                     expected_etag: str | None = None) -> dict:
        if encoding == "utf-8":
            data = content.encode("utf-8")
        elif encoding == "base64":
            data = base64.b64decode(content, validate=True)
        else:
            raise ValueError("encoding must be utf-8 or base64")
        return write(_repository(self), path, data, expected_etag=expected_etag)


class MakeDeskDirectory(Tool):
    def __init__(self) -> None:
        super().__init__(name="mkdir", description="Create a Desk directory, including missing parents.")

    async def invoke(self, path: str) -> dict:
        return mkdir(_repository(self), path)


class MoveDeskEntry(Tool):
    def __init__(self) -> None:
        super().__init__(name="move", description="CAS-move a Desk entry within the same bound Desk.")

    async def invoke(self, source: str, target: str, expected_etag: str) -> dict:
        return move(_repository(self), source, target, expected_etag)


class TrashDeskEntry(Tool):
    def __init__(self) -> None:
        super().__init__(name="trash", description="Move a Desk entry to recoverable trash.")

    async def invoke(self, path: str, expected_etag: str) -> dict:
        return trash(_repository(self), path, expected_etag)


class RestoreDeskEntry(Tool):
    def __init__(self) -> None:
        super().__init__(name="restore", description="Restore a trashed Desk entry without overwriting.")

    async def invoke(self, trash_id: str) -> dict:
        return restore(_repository(self), trash_id)


class DeskRole(Role):
    """Storage is the authority; this Role deliberately holds no principal field."""

    def __init__(self) -> None:
        super().__init__(
            name="desk",
            description="Operate the authenticated principal's Central Desk through Storage.",
            instructions="The host supplies a principal-bound repository and mutation/audit protocol. Read etags before CAS mutations.",
            tools=[ListDesk(), StatDesk(), ReadDesk(), WriteDesk(), MakeDeskDirectory(),
                   MoveDeskEntry(), TrashDeskEntry(), RestoreDeskEntry()],
        )
