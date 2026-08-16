"""brain-mcp · Cockpit L2 session API -- a founder-only session index
surface.

Authoritative design: `docs/design/3-surfaces/surfaces.md` §3 / §5.4 / §7.3. Its
shape is copied directly from `records_api.py` in the same directory.

## Three boundaries, all enforced in code, not just documented

1. **Owner isolation** -- owner is taken from the **request identity**;
   fetching someone else's session and fetching a nonexistent session
   both return the exact **same** `not_found`, so existence is never
   leaked. Users never share a pool and never see each other's session
   lists (§7.3 ②).
2. **No stored answer text** -- only the index plus each round's
   original question. Answers live inside a background Hermes run with
   a TTL; once expired, that's reported honestly rather than faked from
   elsewhere (§5.4).
3. **Cockpit-only** -- these tools never appear on the hand surface.
   Sessions are something a **human** manages.

## The `owner` parameter was removed from every tool signature

All five tools originally had signatures like `async def
session_xxx(owner: str, ...)`, with `owner` supplied by the caller, and
the private domain **never verified the caller actually was that
owner**. This was only safe because two conditions happened to both
hold at once: the `is_orchestrator()` gate, and there being exactly one
founder in the whole system.

The moment a second user joins, this becomes a complete vulnerability:
**passing someone else's owner string as a parameter lets you read or
delete their session.**

The fix was to **delete the parameter**, not to add a check:
  - adding a check would leave the parameter (and the signature) still
    inviting a caller to supply a value, and the next person adding a
    tool would likely copy that pattern;
  - deleting it means the action of "specify someone else" **doesn't
    exist on this surface at all** -- it's structurally inexpressible.
`tests/selftest_sessions.py` has a **static** assertion guarding this
(the `owner` parameter must never reappear anywhere in this file).
"""
from __future__ import annotations

import persona as PERSONA
import principal_ctx as PC
import session_tools as S
from mcp.server.fastmcp import Context


def _owner():
    """The owner for this call is the request identity.

    When there's no identity, this **raises** `PrincipalMissing` (raised
    by `principal_ctx.current()`) and never falls back to any default
    identity -- "if I can't tell who you are, assume you're the
    founder" is a disaster under multiple users. A local stdio call in
    the private domain that wants to use these tools must supply an
    identity explicitly rather than relying on an implicit default.
    """
    return PC.current()


def register(mcp, *, io, persona=None, tools=None):
    allowed = set(tools or PERSONA.SESSIONS)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    def _no_identity(tool_name):
        return {"ok": False, "error": "no_principal",
                "detail": "这次调用没有可解析的身份;会话面按 owner 隔离,拒绝按默认身份继续",
                "tool": tool_name}

    @expose("session_create")
    async def session_create(runtime: str = "panel", anchor: dict | None = None,
                             ctx: Context | None = None) -> dict:
        """Open one cockpit L2 session. `anchor` pins it to a project/workitem/goal/area/idea
        so the list groups by object instead of a flat timeline.

        The session belongs to **the caller** — there is no `owner` parameter, by design."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_create")
        try:
            owner = _owner()
        except PC.PrincipalMissing:
            return _no_identity("session_create")
        return await io(S.create, owner, runtime, anchor)

    @expose("session_list")
    async def session_list(ctx: Context | None = None) -> dict:
        """List **your own** sessions grouped by anchor; unanchored ones land in the last
        group, newest first. Bodies are not returned — only the index."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_list")
        try:
            owner = _owner()
        except PC.PrincipalMissing:
            return _no_identity("session_list")
        return await io(S.grouped, owner)

    @expose("session_get")
    async def session_get(session_id: str, ctx: Context | None = None) -> dict:
        """One of **your** sessions with its turns (question text + run pointer). Answer bodies
        live in the backend run and are not mirrored here. Not-yours and not-found are the
        same error — no existence oracle."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_get")
        try:
            owner = _owner()
        except PC.PrincipalMissing:
            return _no_identity("session_get")
        return await io(S.get, owner, session_id)

    @expose("session_append_turn")
    async def session_append_turn(session_id: str, question: str, run_id: str,
                                  flow_id: str | None = None, ctx: Context | None = None) -> dict:
        """Record one turn on **your** session: the question as typed plus the run pointer.
        Never the answer."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_append_turn")
        try:
            owner = _owner()
        except PC.PrincipalMissing:
            return _no_identity("session_append_turn")
        return await io(S.append_turn, owner, session_id, question, run_id, flow_id)

    @expose("session_delete")
    async def session_delete(session_id: str, ctx: Context | None = None) -> dict:
        """Drop one of **your** sessions and its index entry. Someone else's is a no-op
        not_found."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("session_delete")
        try:
            owner = _owner()
        except PC.PrincipalMissing:
            return _no_identity("session_delete")
        return await io(S.remove, owner, session_id)
