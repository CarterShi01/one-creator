"""Contexture Memory capability backed only by MemoryAPI."""

from contexture import Role, Tool


class ReadMemory(Tool):
    def __init__(self): super().__init__(name="read", description="Read one host-authorized project or global Memory document.", read_only=True)
    async def invoke(self, uri: str, byte_budget: int = 256 * 1024):
        return self.channels.memory_api.read(uri, byte_budget)


class SearchMemory(Tool):
    def __init__(self): super().__init__(name="search", description="Semantic search of host-authorized global/project/task Memory.", read_only=True)
    async def invoke(self, query: str, limit: int = 20):
        return self.channels.memory_api.search(query, limit)


class AppendMemory(Tool):
    def __init__(self): super().__init__(name="append", description="Append one note to a host-authorized project or global Memory document.")
    async def invoke(self, uri: str, body: str, title: str | None = None):
        return self.channels.memory_api.append(uri, body, title)


class IngestMemoryAdr(Tool):
    def __init__(self): super().__init__(name="ingest-adr", description="Ingest one ADR into the host-selected project's durable Memory.")
    async def invoke(self, markdown: str): return self.channels.memory_api.ingest_adr(markdown)


class ProjectMemoryRole(Role):
    def __init__(self):
        super().__init__(name="memory",
            description="Manage durable Memory; not Goal Context or Project knowledge.",
            instructions="The host determines project visibility, founder status, Storage authority, and writer identity; callers only name stable Memory refs.",
            tools=[ReadMemory(), SearchMemory(), AppendMemory(), IngestMemoryAdr()])


__all__ = ["ProjectMemoryRole"]
