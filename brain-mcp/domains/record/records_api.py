"""brain-mcp · Records API — founder-only receipt audit surface."""
from __future__ import annotations

import persona as PERSONA
import records_tools as R
from mcp_compat import Context


def register(mcp, *, io, persona=None, tools=None):
    allowed = set(tools or PERSONA.RECORDS)

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    @expose("record_append")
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

    @expose("record_list")
    async def record_list(limit: int = 200, ctx: Context | None = None) -> dict:
        """List metadata-only Cockpit receipts, newest first. Founder cockpit only."""
        if not PERSONA.is_orchestrator():
            return PERSONA.denied("record_list")
        return await io(R.list_, limit)

    @expose("approval_prepare")
    async def approval_prepare(source: str, confirmation_id: str | None = None,
                               target_refs: list[str] | None = None,
                               evidence_refs: list[str] | None = None,
                               confirmation_prefix: str | None = None,
                               draft_payload: dict | None = None,
                               ctx: Context | None = None) -> dict:
        """Create a narrow approval receipt and return args for the next confirmed mutation.

        This is not general Records write access: it can only create metadata-only
        answer receipts for `command:/...` confirmations.
        """
        return await io(R.approval_prepare, source, confirmation_id,
                        target_refs, evidence_refs, confirmation_prefix,
                        draft_payload)

    @expose("approval_binding_prepare")
    async def approval_binding_prepare(mutation: str, command: dict,
                                       target_refs: list[str], source: str,
                                       ttl_seconds: int = 900,
                                       ctx: Context | None = None) -> dict:
        """Create an expiring, one-use approval binding for one exact mutation.

        ``command`` never enters Records or mutation audit: only its canonical
        digest is durable.  Pass the returned ``approval_binding`` to the
        matching confirmed writer.
        """
        return await io(R.approval_binding_prepare, mutation, command,
                        target_refs, source, ttl_seconds=ttl_seconds)
