"""Contexture Desk capability backed only by DeskAPI."""

import base64

from contexture import Role, Tool

from oc_app.capabilities.access import services


class ListDesk(Tool):
    def __init__(self):
        super().__init__(name="list", description="List one directory in the bound Central Desk.", read_only=True)
    async def invoke(self, path: str = "", limit: int = 200):
        return services(self).desk_api.list_desk(path, limit)


class SearchDesk(Tool):
    def __init__(self):
        super().__init__(name="search", description="Semantic search of visible Desk files in one authorized branch.", read_only=True)
    async def invoke(self, query: str, path: str = "", limit: int = 20):
        return services(self).desk_api.search_desk(query, path, limit)


class StatDesk(Tool):
    def __init__(self):
        super().__init__(name="stat", description="Read metadata and strong etag for one Desk entry.", read_only=True)
    async def invoke(self, path: str = ""):
        return services(self).desk_api.stat_desk(path)


class ReadDesk(Tool):
    def __init__(self):
        super().__init__(name="read", description="Read a bounded Desk file body.", read_only=True)
    async def invoke(self, path: str, byte_budget: int = 262_144):
        value = dict(services(self).desk_api.read_desk(path, byte_budget))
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
    def __init__(self):
        super().__init__(name="write", description="Create or CAS-replace a Desk file.")
    async def invoke(self, path: str, content: str, encoding: str = "utf-8",
                     expected_etag: str | None = None):
        if encoding == "utf-8":
            data = content.encode("utf-8")
        elif encoding == "base64":
            data = base64.b64decode(content, validate=True)
        else:
            raise ValueError("encoding must be utf-8 or base64")
        return services(self).desk_api.write_desk(path, data, expected_etag)


class MakeDeskDirectory(Tool):
    def __init__(self):
        super().__init__(name="mkdir", description="Create a Desk directory, including missing parents.")
    async def invoke(self, path: str):
        return services(self).desk_api.mkdir_desk(path)


class MoveDeskEntry(Tool):
    def __init__(self):
        super().__init__(name="move", description="CAS-move a Desk entry within the same bound Desk.")
    async def invoke(self, source: str, target: str, expected_etag: str):
        return services(self).desk_api.move_desk(source, target, expected_etag)


class TrashDeskEntry(Tool):
    def __init__(self):
        super().__init__(name="trash", description="Move a Desk entry to recoverable trash.")
    async def invoke(self, path: str, expected_etag: str):
        return services(self).desk_api.trash_desk(path, expected_etag)


class RestoreDeskEntry(Tool):
    def __init__(self):
        super().__init__(name="restore", description="Restore a trashed Desk entry without overwriting.")
    async def invoke(self, trash_id: str):
        return services(self).desk_api.restore_desk(trash_id)


class DeskRole(Role):
    def __init__(self):
        super().__init__(
            name="desk",
            description="Manage the principal's Central Desk files; Obsidian Vault is notebook.",
            instructions="The host binds identity to DeskAPI. Read etags before CAS mutations.",
            tools=[ListDesk(), SearchDesk(), StatDesk(), ReadDesk(), WriteDesk(), MakeDeskDirectory(),
                   MoveDeskEntry(), TrashDeskEntry(), RestoreDeskEntry()],
        )


__all__ = ["DeskRole"]
