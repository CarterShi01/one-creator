"""Contexture controller for the OC metadata-only receipt policy."""
from contexture import Role, Tool

from oc_app.policies.audit import append_receipt


class AppendReceipt(Tool):
    def __init__(self) -> None:
        super().__init__(name="append", description="Append one owner-scoped metadata-only receipt idempotently.")

    async def invoke(self, receipt_id: str, type: str, timestamp: str, actor: str,
                     target_refs: list[str], outcome: str, evidence_refs: list[str],
                     memory_ref: str | None = None) -> dict:
        return append_receipt(owner_ref=self.channels.caller().ref, receipt_id=receipt_id, type=type,
                              timestamp=timestamp, actor=actor, target_refs=target_refs,
                              outcome=outcome, evidence_refs=evidence_refs, memory_ref=memory_ref)


class AuditRole(Role):
    def __init__(self) -> None:
        super().__init__(name="audit", description="Maintain metadata-only, owner-scoped change receipts.",
                         instructions="Receipt bodies never contain business content; owner identity is host-derived.",
                         tools=[AppendReceipt()])
