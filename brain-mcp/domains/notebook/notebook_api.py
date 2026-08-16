"""brain-mcp · notebook_api — the notebook surface (capture, plus a read-only registration for
the bot side; L2 intent layer).

Design: `docs/design/3-surfaces/surfaces.md` sections 4.1 / 4.4 / 8.2.

## Why the write surface is its own module instead of living in recall_api

`recall_api` is the cross-cutting RECALL read surface, following the general principle that
read-only recall can be called directly. Writing is a different matter: it needs a human gate,
provenance, and destination isolation. Mixing it into the read-only module would break the
at-a-glance guarantee that "this module has no side effects."

## Why recall_notebook gets registered here too

The Panel Bot surface (`PANEL_SURFACE`) only needs notebook access, not the entire RECALL group
(memory and the kanban board have no business being exposed to it). `server.py`'s assembly condition
for recall_api is `RECALL_INTENTS <= surface` (the whole group at once), which the bot surface
doesn't satisfy -- so the notebook read surface would be entirely absent otherwise. That's why it's
registered tool by tool via `tools=` here instead. The cockpit surface already has recall_notebook
registered through recall_api, and server.py excludes it from this group there, so there's no name
collision.

## The three safety constraints on this write path (enforced in notebook_tools.capture)

1. Filenames are generated entirely by the private domain and never accept caller input -- the public
   capture request has no path/slug field at all. This directly eliminates `../../`-style traversal (a
   real incident on the intent side: a slug flowed unsanitized all the way into os.path.join, and that
   exact class of file is what later gets injected into the brain's prompts).
2. Append-only: files are only ever created, never overwritten. Notes are a person's own asset, and
   automation has no authority to overwrite them.
3. Everything lands in `inbox/`, which sits outside every agent's automatic read surface -- only an
   explicitly invoked Notebook Authority gardener/editor capability archives it, which is where the prompt-injection loop
   gets physically broken. Loosen this constraint and an offhand remark jotted down today becomes some
   hand's basis for action next week.
"""
import notebook_tools as NB
import mutation_contract as MUTATION


def register(mcp, *, io, persona=None, tools=None):
    """tools=None registers everything; passing a closed set registers only those tools (server.py passes the intersection with the surface)."""
    want = (lambda name: True) if tools is None else (lambda name: name in tools)

    if want("notebook_capture"):
        @mcp.tool()
        async def notebook_capture(note_kind: str = "fleeting", body: str = "",
                                   title: str | None = None, source_ref: str | None = None,
                                   author: str | None = None, inbox_scope: str = "",
                                   origin: str = "cockpit",
                                   context_view: str | None = None,
                                   context_selection: str | None = None) -> dict:
            """Appends one fleeting thought, conclusion, or idea to the personal notebook inbox (only ever
            creates a new file, never modifies an existing note).

            note_kind:
              - fleeting -- a fleeting thought. Zero-friction capture, no source required; refined
                later by a Notebook Authority gardener/editor capability.
              - deposit  -- a surfaced conclusion. Must carry a source_ref (receipt:// / kanban:// /
                            workitem://) -- a "conclusion" with no source is just another
                            unattributed fleeting thought three weeks from now.
              - idea     -- an archive entry for when idea vetting decides not to pursue something,
                            preserving the reasoning behind that call at the time.

            The destination is fixed at `inbox/` (partner drops one level further to
            `inbox/partner/<id>/`), and the filename is generated server-side from a timestamp --
            no path input is ever accepted. Returns the relpath so the caller can build a
            `notebook://` reference.
            """
            return await MUTATION.execute_async(
                "notebook_capture", io, NB.capture,
                note_kind=note_kind, body=body, title=title,
                source_ref=source_ref, author=author, inbox_scope=inbox_scope,
                origin=origin, context_view=context_view,
                context_selection=context_selection)

    if want("recall_notebook"):
        @mcp.tool()
        async def recall_notebook(query: str | None = None, path: str | None = None) -> dict:
            """RECALL against the OC knowledge notebook (a plain-md knowledge base, read-only). Given `query`,
            searches cross-project accumulated knowledge/lessons; given `path`, reads one entry (from
            a relative path returned by a prior query hit). Given neither, prompts to query first."""
            if path:
                return await io(NB.read, path)
            if query:
                return await io(NB.search, query)
            return {"error": "missing-arg", "hint": "传 query=… 搜,或 path=… 读某篇。"}
