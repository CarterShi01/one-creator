"""Controllers for central work-unit Memory; identity comes from the host."""

from contexture import Role, Tool

from ..use_cases import append, ingest_adr, open_work_unit, read, write_work_document


class ReadMemory(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="read",
            description="Read one host-authorized project or global Memory document.",
            read_only=True,
        )

    async def invoke(self, uri: str, byte_budget: int = 256 * 1024) -> dict:
        return read(
            self.channels.memory_repository, uri,
            allowed_projects=tuple(self.channels.memory_allowed_projects),
            founder=bool(self.channels.memory_founder),
            byte_budget=byte_budget,
        )


class OpenWorkUnit(Tool):
    def __init__(self) -> None:
        super().__init__(name="unit-open", description="Create one WorkItem Memory unit's context skeleton.")

    async def invoke(self, project: str, unit: str) -> dict:
        return open_work_unit(self.channels.work_unit_memory_repository, project, unit)


class WriteWorkDocument(Tool):
    def __init__(self) -> None:
        super().__init__(name="doc-write", description="Write a central WorkItem Memory document with host-derived ownership.")

    async def invoke(self, ref: str, body: str, doc: str = "note", tier: int = 1,
                     workitem_ref: str | None = None) -> dict:
        return write_work_document(
            self.channels.work_unit_memory_repository, ref, body,
            owner=self.channels.memory_principal, doc=doc, tier=tier,
            workitem_ref=workitem_ref,
        )


class AppendMemory(Tool):
    def __init__(self) -> None:
        super().__init__(name="append", description="Append one note to a host-authorized project or global Memory document.")

    async def invoke(self, uri: str, body: str, title: str | None = None) -> dict:
        return append(
            self.channels.memory_repository, uri, body, title=title,
            allowed_projects=tuple(self.channels.memory_allowed_projects),
            founder=bool(self.channels.memory_founder),
        )


class IngestMemoryAdr(Tool):
    def __init__(self) -> None:
        super().__init__(name="ingest-adr", description="Ingest one ADR into the host-selected project's durable Memory.")

    async def invoke(self, markdown: str) -> dict:
        return ingest_adr(
            self.channels.memory_repository, markdown, project=self.channels.memory_project,
            allowed_projects=tuple(self.channels.memory_allowed_projects),
            founder=bool(self.channels.memory_founder),
        )


class ProjectMemoryRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="memory",
            description="Operate durable project/global Markdown Memory and WorkItem Memory units.",
            instructions="The host determines project visibility, founder status, Storage authority, and writer identity; callers only name stable Memory or Work Unit refs.",
            tools=[ReadMemory(), AppendMemory(), IngestMemoryAdr(), OpenWorkUnit(), WriteWorkDocument()],
        )
