"""brain-mcp · Records API — founder-only receipt audit surface."""
from __future__ import annotations

import persona as PERSONA
import records_tools as R
from mcp.server.fastmcp import Context


def register(mcp, *, io, persona=None):
    @mcp.tool()
    async def record_append(receipt_id: str, type: str, timestamp: str, actor: str,
                            target_refs: list[str], outcome: str,
                            evidence_refs: list[str], memory_ref: str | None = None,
                            ctx: Context | None = None) -> dict:
        """Append one metadata-only Cockpit receipt. The stable receipt_id makes retries idempotent.
        Body text, tool results and memory content are not accepted by this interface."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("record_append")
        return await io(R.append, receipt_id, type, timestamp, actor, target_refs,
                        outcome, evidence_refs, memory_ref)

    @mcp.tool()
    async def record_list(limit: int = 200, ctx: Context | None = None) -> dict:
        """List metadata-only Cockpit receipts, newest first. Founder cockpit only."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("record_list")
        return await io(R.list_, limit)