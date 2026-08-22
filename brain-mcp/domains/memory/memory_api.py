"""brain-mcp - domains/memory/memory_api: the MCP surface for the central Memory space.

See [`docs/design/2-citizens/memory.md`](../../../docs/design/2-citizens/memory.md) for the design.

## Why the write surface lives here too, instead of a separate usecase door

The design calls for writeback to go through MCP: the hand side only ever holds a disposable cache,
and artifacts flow back to the center through these tools. Reads and writes are two halves of the same
domain, and splitting them across two directories would leave "where do this domain's tools live" with
no clear answer.

> Reorganizing directories is a later-phase concern (re-cutting the `intent/` second-level directories
> along closed domain sets). This pass doesn't touch directory layout; it only guarantees that a
> domain's tools all live in the same file.

## Why the names aren't `memory_read` / `memory_write`

`memory_write` / `memory_ingest_adr` are the cockpit-compatibility write surface
(`memory_tools.py`). Their runtime destination has since moved to the central Memory space as well,
but the tool names are kept as-is for the old cockpit to keep calling. So this newer unit-facing
surface uses `memory_<noun>_<verb>` instead, with zero name collisions.

## Three boundaries (each maps directly to memory-plane.md)

1. The ownership gate lives in the business layer (`memory_center`), not in the engine -- the engine
   has no tenancy model at all.
2. Owner is decided by the principal, never self-declared by the caller: there is no `owner` parameter
   in any tool signature at all. This follows the pattern of deleting the parameter rather than adding
   validation for it -- leaving the parameter in place would just invite the next person to copy it.
3. Fail-closed looks the same everywhere: invisible, nonexistent, and syntactically invalid all return
   the same `not_found`.
"""
from __future__ import annotations

try:
    from mcp_compat import Context
except ModuleNotFoundError:            # the selftest environment has no mcp installed
    Context = object

import memory_center as MC
import mutation_contract as MUTATION
import principal_ctx

TOOLS = frozenset({
    "memory_unit_open", "memory_unit_list",
    "memory_doc_read", "memory_doc_write", "memory_find",
    "memory_cache_pull",
})


def _who():
    """The principal for the current call. If it can't be resolved, that's anonymous -- it never falls
    back to the founder.

    This is a hard rule: an unrecognized identity means anonymous, not founder. Any default that
    falls back to "founder" is a disaster waiting to happen.
    """
    return principal_ctx.current_or("") or ""


def _error(exc):
    if isinstance(exc, MC.MemoryNotFound):
        return {"ok": False, "error": "not_found"}
    return {"ok": False, "error": "rejected", "reason": str(exc)}


def register(mcp, *, io, persona=None, tools=None, surface=None):
    allowed = TOOLS if tools is None else (TOOLS & set(tools))
    if surface is None:
        def unavailable(*_args, **_kwargs):
            raise RuntimeError("Memory surface 未由应用组装层注入")
        surface = type("UnavailableMemorySurface", (), {
            "memory_work_unit_read": staticmethod(unavailable),
            "memory_work_unit_write": staticmethod(unavailable),
            "memory_work_unit_search": staticmethod(unavailable),
            "memory_work_unit_open": staticmethod(unavailable),
            "memory_work_unit_list": staticmethod(unavailable),
            "memory_work_unit_cache": staticmethod(unavailable),
        })

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    async def _call(fn, *args, **kwargs):
        try:
            return {"ok": True, **(await io(fn, *args, **kwargs))}
        except MC.MemoryError_ as exc:
            return _error(exc)

    @expose("memory_doc_read")
    async def memory_doc_read(ref: str, byte_budget: int = MC.MAX_BYTES,
                              ctx: Context | None = None) -> dict:
        """Reads one document's body, or one unit's listing, from the central Memory space.

        `ref` = `work://<project>/<wi_id>-<slug>[/<file>]`. A directory ref returns a listing, a
        file ref returns the body. Invisible, nonexistent, and syntactically invalid all produce the
        same `not_found`.
        """
        return await _call(surface.memory_work_unit_read, ref, _who(),
                           byte_budget=int(byte_budget))

    @expose("memory_doc_write")
    async def memory_doc_write(ref: str, body: str, doc: str = "note", tier: int = 1,
                               ctx: Context | None = None) -> dict:
        """Writes an artifact back to the center. The hand-side cache is never the source of truth --
        writeback has to go through here.

        The absence of an `owner` parameter is deliberate: it's determined by the caller's identity.
        `doc` is the document kind (see the Context derived view for the closed set), `tier` is one
        of {1, 3}.
        """
        front = {"doc": str(doc or "note"), "tier": int(tier)}
        return await MUTATION.execute_async(
            "memory_doc_write", _call, surface.memory_work_unit_write,
            ref, _who(), body=body, front=front)

    @expose("memory_find")
    async def memory_find(query: str, project: str | None = None, limit: int = 20,
                          ctx: Context | None = None) -> dict:
        """Full-text search. Every result is filtered for visibility individually -- the engine doesn't know about owner, the gate lives in the business layer."""
        return await _call(surface.memory_work_unit_search, query, _who(),
                           project=project, limit=int(limit))

    @expose("memory_unit_open")
    async def memory_unit_open(project: str, unit: str,
                               ctx: Context | None = None) -> dict:
        """Creates the directory skeleton for a single-cycle Context unit (idempotent). `unit` = `<wi_id>-<slug>`."""
        return await MUTATION.execute_async(
            "memory_unit_open", _call, surface.memory_work_unit_open,
            project, unit, _who())

    @expose("memory_unit_list")
    async def memory_unit_list(project: str, ctx: Context | None = None) -> dict:
        """Lists the single-cycle units I can see under this project."""
        return await _call(surface.memory_work_unit_list, project, _who())

    @expose("memory_cache_pull")
    async def memory_cache_pull(project: str, unit: str | None = None,
                                ctx: Context | None = None) -> dict:
        """Pulls the units I can see down into a local, disposable cache (`~/.oc/cache/<project>/...`).

        The cache is never the source of truth: it can be deleted at any time, is never backed up,
        never goes into git, and gets re-pulled fresh on a new machine. Local edits never take effect
        automatically -- to take effect they must go back through `memory_doc_write` to the center.
        """
        return await _call(surface.memory_work_unit_cache, project, _who(), unit=unit)

    return sorted(allowed)
