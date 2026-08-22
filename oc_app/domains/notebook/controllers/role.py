from contexture import Role, Tool

from ..use_cases import capture, list_metadata, read, search


class ListNotebook(Tool):
    def __init__(self) -> None: super().__init__(name="list-metadata", description="List Notebook document metadata.", read_only=True)
    async def invoke(self, limit: int = 300) -> dict: return list_metadata(self.channels.notebook_repository, limit)
class SearchNotebook(Tool):
    def __init__(self) -> None: super().__init__(name="search", description="Search Notebook Markdown content.", read_only=True)
    async def invoke(self, query: str, limit: int = 40) -> dict: return search(self.channels.notebook_repository, query, limit)
class ReadNotebook(Tool):
    def __init__(self) -> None: super().__init__(name="read", description="Read one Notebook Markdown document.", read_only=True)
    async def invoke(self, ref: str, byte_budget: int = 20_000) -> dict: return read(self.channels.notebook_repository, ref, byte_budget)
class CaptureNotebook(Tool):
    def __init__(self) -> None: super().__init__(name="capture", description="Capture a new Notebook inbox document.")
    async def invoke(self, body: str, note_kind: str = "fleeting", title: str | None = None,
                     source_ref: str | None = None, author: str | None = None,
                     inbox_scope: str = "", origin: str = "cockpit",
                     context_view: str | None = None,
                     context_selection: str | None = None) -> dict:
        return capture(
            self.channels.notebook_repository, body=body, note_kind=note_kind,
            title=title, source_ref=source_ref, author=author, inbox_scope=inbox_scope,
            origin=origin, context_view=context_view, context_selection=context_selection,
        )
class NotebookRole(Role):
    def __init__(self) -> None:
        super().__init__(name="notebook", description="Read and capture external Markdown/Git Notebook truth.", instructions="Notebook content remains external; paths must be stable Notebook refs.", tools=[ListNotebook(), SearchNotebook(), ReadNotebook(), CaptureNotebook()])
