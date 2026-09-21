from contexture import Role, Tool

from oc_app.capabilities.access import services


class AppendReceipt(Tool):
    def __init__(self):
        super().__init__(name="append", description="Append one owner-scoped metadata-only receipt idempotently.")
    async def invoke(self, receipt_id: str, type: str, timestamp: str, actor: str,
                     target_refs: list[str], outcome: str, evidence_refs: list[str],
                     memory_ref: str | None = None):
        return services(self).audit_api.append({
            "receipt_id": receipt_id, "type": type, "timestamp": timestamp,
            "actor": actor, "target_refs": target_refs, "outcome": outcome,
            "evidence_refs": evidence_refs, "memory_ref": memory_ref,
        })


class AuditRole(Role):
    def __init__(self):
        super().__init__(
            name="audit", description="Maintain metadata-only, owner-scoped change receipts.",
            instructions="Receipt bodies never contain business content; owner identity is host-derived.",
            tools=[AppendReceipt()],
        )


__all__ = ["AuditRole"]
