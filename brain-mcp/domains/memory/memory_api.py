"""brain-mcp · domains/memory/memory_api -- the MCP surface for the central Memory space.

Design: [`docs/design/memory-plane.md`](../../../docs/design/memory-plane.md).

## Why the write surface lives here too (rather than a separate usecase gate)

`memory-plane.md` defines write-back as going through MCP: hands only ever hold a
disposable cache, and artifacts flow back to the center through these tools. Read and
write are two halves of the same domain, and splitting them across two directories would
leave "where do this domain's tools live" without a clear answer.

> Reorganizing directories is a later-stage concern (`intent/`'s second-level directories
> get re-cut along domain boundaries). This pass leaves directory layout alone; the only
> guarantee it makes is that **tools belonging to the same domain live in the same file**.

## Why the names aren't `memory_read` / `memory_write`

`memory_write` / `memory_ingest_adr` are the cockpit-compatibility write surface (in
`memory_tools.py`). Their runtime destination has since also moved to the central Memory
space, but those tool names are kept reserved for the older cockpit's calls. So this newer
per-unit surface uses `memory_<noun>_<verb>` names instead, with zero collision.

## Three boundaries (each mapped to a section of memory-plane.md)

1. **The ownership gate lives in the business layer** (`memory_center`), not in the
   engine -- the engine has no tenancy model at all.
2. **owner is decided by the principal**, never self-declared by the caller: there is no
   `owner` parameter in any tool signature at all. This follows the tenancy design's
   approach of removing the parameter rather than adding validation on top of it (leaving
   the parameter in place would tempt the next person to copy it).
3. **Uniform fail-closed behavior**: invisible, nonexistent, and malformed all return the
   same `not_found`.
"""
from __future__ import annotations

try:
    from mcp.server.fastmcp import Context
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
    """The principal for this call. If it can't be determined, that means anonymous --
    it is never defaulted to the founder.

    This is a hard rule: an unrecognized identity means anonymous, not the founder.
    Any default that falls back to the founder is a disaster waiting to happen.
    """
    return principal_ctx.current_or("") or ""


def _error(exc):
    if isinstance(exc, MC.MemoryNotFound):
        return {"ok": False, "error": "not_found"}
    return {"ok": False, "error": "rejected", "reason": str(exc)}


def register(mcp, *, io, persona=None, tools=None):
    allowed = TOOLS if tools is None else (TOOLS & set(tools))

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
        """Read either the body of one document or the listing of one unit from the central
        Memory space.

        `ref` = `work://<project>/<wi_id>-<slug>[/<file>]`. A directory ref returns a
        listing; a file ref returns the body. Invisible, nonexistent, and malformed
        all return the same `not_found`.
        """
        return await _call(MC.read, ref, _who(), byte_budget=int(byte_budget))

    @expose("memory_doc_write")
    async def memory_doc_write(ref: str, body: str, doc: str = "note", tier: int = 1,
                               ctx: Context | None = None) -> dict:
        """Write one artifact back to the center. **The hand-side cache is never the source of
        truth; writing back must go through this tool.**

        The absence of an `owner` parameter is deliberate: it's determined by the
        caller's identity. `doc` is the document type (its closed set is defined in
        the Context derived view), and `tier` is in {1, 3}.
        """
        front = {"doc": str(doc or "note"), "tier": int(tier)}
        return await MUTATION.execute_async(
            "memory_doc_write", _call, MC.write, ref, _who(), body=body, front=front)

    @expose("memory_find")
    async def memory_find(query: str, project: str | None = None, limit: int = 20,
                          ctx: Context | None = None) -> dict:
        """Full-text search. Every result is checked for visibility individually -- the engine has no concept of owner; that gate lives in the business layer."""
        return await _call(MC.search, query, _who(),
                           project=project, limit=int(limit))

    @expose("memory_unit_open")
    async def memory_unit_open(project: str, unit: str,
                               ctx: Context | None = None) -> dict:
        """Create the directory skeleton for one per-item Context unit (idempotent). `unit` = `<wi_id>-<slug>`."""
        return await MUTATION.execute_async(
            "memory_unit_open", _call, MC.create_unit, project, unit, _who())

    @expose("memory_unit_list")
    async def memory_unit_list(project: str, ctx: Context | None = None) -> dict:
        """List the per-item units in this project that are visible to me."""
        return await _call(MC.list_units, project, _who())

    @expose("memory_cache_pull")
    async def memory_cache_pull(project: str, unit: str | None = None,
                                ctx: Context | None = None) -> dict:
        """Materialize the units visible to me into a local, disposable cache
        (`~/.oc/cache/<project>/...`).

        The cache is never the source of truth: it can be deleted anytime, isn't
        backed up, isn't tracked in git, and gets re-pulled fresh on a new machine.
        **Local edits never take effect automatically** -- to take effect they must
        be written back to the center via `memory_doc_write`.
        """
        return await _call(MC.export_cache, project, _who(), unit=unit)

    return sorted(allowed)
