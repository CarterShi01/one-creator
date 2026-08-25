from contexture import Role, Tool


class ListNotebook(Tool):
    def __init__(self): super().__init__(name="list-metadata", description="List Notebook document metadata.", read_only=True)
    async def invoke(self, limit: int = 300): return self.channels.notebook_api.list_metadata(limit)


class SearchNotebook(Tool):
    def __init__(self): super().__init__(name="search", description="Search Notebook Markdown content.", read_only=True)
    async def invoke(self, query: str, limit: int = 40): return self.channels.notebook_api.search(query, limit)


class ReadNotebook(Tool):
    def __init__(self): super().__init__(name="read", description="Read one Notebook Markdown document.", read_only=True)
    async def invoke(self, ref: str, byte_budget: int = 20_000): return self.channels.notebook_api.read(ref, byte_budget)


class CaptureNotebook(Tool):
    def __init__(self): super().__init__(name="capture", description="Capture a new Notebook inbox document.")
    async def invoke(self, body: str, note_kind: str = "fleeting", title: str | None = None,
                     source_ref: str | None = None, author: str | None = None,
                     inbox_scope: str = "", origin: str = "cockpit",
                     context_view: str | None = None, context_selection: str | None = None):
        return self.channels.notebook_api.capture(
            body=body, note_kind=note_kind, title=title, source_ref=source_ref,
            author=author, inbox_scope=inbox_scope, origin=origin,
            context_view=context_view, context_selection=context_selection)


class NotebookRole(Role):
    def __init__(self):
        super().__init__(name="notebook",
            description="Read and capture external Markdown/Git Notebook truth.",
            instructions="Notebook content remains external; paths must be stable Notebook refs.",
            tools=[ListNotebook(), SearchNotebook(), ReadNotebook(), CaptureNotebook()])


__all__ = ["NotebookRole"]
