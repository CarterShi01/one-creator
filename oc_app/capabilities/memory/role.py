"""Contexture Memory capability backed only by MemoryAPI."""

from contexture import Role, Tool


class ReadMemory(Tool):
    def __init__(self): super().__init__(name="read", description="Read one host-authorized project or global Memory document.", read_only=True)
    async def invoke(self, uri: str, byte_budget: int = 256 * 1024):
        return self.channels.memory_api.read(uri, byte_budget)


class OpenWorkUnit(Tool):
    def __init__(self): super().__init__(name="unit-open", description="Create one WorkItem Memory unit's context skeleton.")
    async def invoke(self, project: str, unit: str):
        return self.channels.memory_api.open_work_unit(project, unit)


class WriteWorkDocument(Tool):
    def __init__(self): super().__init__(name="doc-write", description="Write a central WorkItem Memory document with host-derived ownership.")
    async def invoke(self, ref: str, body: str, doc: str = "note", tier: int = 1,
                     workitem_ref: str | None = None):
        return self.channels.memory_api.write_work_document(
            ref, body, doc=doc, tier=tier, workitem_ref=workitem_ref)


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
            description="Operate durable project/global Markdown Memory; legacy WorkUnit tools delegate to Workspace.",
            instructions="The host determines project visibility, founder status, Storage authority, and writer identity; callers only name stable Memory or Work Unit refs.",
            tools=[ReadMemory(), AppendMemory(), IngestMemoryAdr(), OpenWorkUnit(), WriteWorkDocument()])


__all__ = ["ProjectMemoryRole"]
