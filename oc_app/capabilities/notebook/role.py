from contexture import Role, Tool

from oc_app.capabilities.access import services


class ListNotebook(Tool):
    def __init__(self): super().__init__(name="list-metadata", description="List Notebook document metadata.", read_only=True)
    async def invoke(self, limit: int = 300): return services(self).notebook_api.list_metadata(limit)


class SearchNotebook(Tool):
    def __init__(self): super().__init__(name="search", description="Search Notebook Markdown content.", read_only=True)
    async def invoke(self, query: str, limit: int = 40): return services(self).notebook_api.search(query, limit)


class ReadNotebook(Tool):
    def __init__(self): super().__init__(name="read", description="Read one Notebook Markdown document.", read_only=True)
    async def invoke(self, ref: str, byte_budget: int = 20_000): return services(self).notebook_api.read(ref, byte_budget)


class CaptureNotebook(Tool):
    def __init__(self): super().__init__(name="capture", description="Capture a new Notebook inbox document.")
    async def invoke(self, body: str, note_kind: str = "fleeting", title: str | None = None,
                     source_ref: str | None = None, author: str | None = None,
                     inbox_scope: str = "", origin: str = "cockpit",
                     context_view: str | None = None, context_selection: str | None = None):
        return services(self).notebook_api.capture(
            body=body, note_kind=note_kind, title=title, source_ref=source_ref,
            author=author, inbox_scope=inbox_scope, origin=origin,
            context_view=context_view, context_selection=context_selection)


class CreateNotebook(Tool):
    def __init__(self): super().__init__(name="create", description="Create one UTF-8 Markdown note at a new explicit Vault path.")
    async def invoke(self, path: str, body: str): return services(self).notebook_api.create(path, body)


class EditNotebook(Tool):
    def __init__(self): super().__init__(name="edit", description="Replace one exact text occurrence in a note; use the read mtime to reject concurrent edits.")
    async def invoke(self, ref: str, old_text: str, new_text: str,
                     expected_mtime_ns: int | None = None):
        return services(self).notebook_api.edit(ref, old_text, new_text, expected_mtime_ns)


class MoveNotebook(Tool):
    def __init__(self): super().__init__(name="move", description="Move or rename one note to a new explicit Markdown path.")
    async def invoke(self, ref: str, destination: str,
                     expected_mtime_ns: int | None = None):
        return services(self).notebook_api.move(ref, destination, expected_mtime_ns)


class DeleteNotebook(Tool):
    def __init__(self): super().__init__(name="delete", description="Soft-delete one note into the Vault trash; confirm_ref must exactly repeat ref.")
    async def invoke(self, ref: str, confirm_ref: str,
                     expected_mtime_ns: int | None = None):
        return services(self).notebook_api.delete(ref, confirm_ref, expected_mtime_ns)


class NotebookRole(Role):
    def __init__(self):
        super().__init__(name="notebook",
            description="Manage Obsidian Vault notes independently from Project Resources.",
            instructions=(
                "Notebook content remains external. Use stable notebook:// refs; read before "
                "editing, pass mtime_ns for optimistic concurrency, preserve Obsidian Markdown "
                "semantics, and never trigger Git sync from a note mutation. Delete is recoverable "
                "and requires an exact repeated ref."
            ),
            tools=[ListNotebook(), SearchNotebook(), ReadNotebook(), CaptureNotebook(),
                   CreateNotebook(), EditNotebook(), MoveNotebook(), DeleteNotebook()])


__all__ = ["NotebookRole"]
