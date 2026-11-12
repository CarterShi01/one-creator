"""Read side of the retired Project directory binding.

Directory binding (ticket, local apply, receipt) was removed on 2026-11-12.
Receipts applied before that still prove which Workspaces were bound, so the
Workspace owner keeps reading and revoking them here; nothing issues new ones.
"""

from __future__ import annotations

from pathlib import Path

from storage.relational import SQLiteFactory, SQLiteRepository
from oc_app.bootstrap.storage import repository_factory

from ..domain.binding import ProjectBindingTicket


class ObjectDbProjectBindingRepository(SQLiteRepository):
    def __init__(self, path: str | Path | None = None, *, factory: SQLiteFactory | None = None,
                 connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    def has_applied_receipt(self, *, project_ref: str, machine_ref: str,
                            root_fingerprint: str) -> bool:
        """Return true only for a receipt already verified by Project Binding.

        JSON is intentionally validated through the domain model instead of
        relying on SQLite JSON extensions: the receipt is security evidence,
        not merely an indexed projection.
        """
        return self.applied_receipt(
            project_ref=project_ref, machine_ref=machine_ref,
            root_fingerprint=root_fingerprint,
        ) is not None

    def applied_receipt(self, *, project_ref: str, machine_ref: str,
                        root_fingerprint: str) -> dict | None:
        """Return verified evidence plus its application time for reactivation gates."""
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM project_binding_ticket WHERE state='applied' "
                "ORDER BY updated_at DESC,ticket_id DESC"
            ).fetchall()
        for row in rows:
            ticket = ProjectBindingTicket.model_validate_json(row["doc"])
            receipt = ticket.receipt or {}
            if (
                receipt.get("project_ref") == project_ref
                and receipt.get("machine_ref") == machine_ref
                and receipt.get("root_fingerprint") == root_fingerprint
            ):
                return {
                    "ticket_id": ticket.ticket_id, "applied_at": ticket.updated_at,
                    "receipt": receipt,
                }
        return None

    def revoke_applied_receipts(self, *, project_ref: str, machine_ref: str,
                                root_fingerprint: str, revoked_at: str,
                                revoked_by: str, reason: str,
                                exclude_ticket_id: str | None = None) -> int:
        """Revoke matching durable evidence while retaining its audit document.

        An empty ``project_ref`` intentionally matches every Project.  It is
        used when a newly applied receipt supersedes any previous owner of the
        same Machine/root identity.
        """
        changed = 0
        with self._write() as connection:
            rows = connection.execute(
                "SELECT ticket_id,doc FROM project_binding_ticket WHERE state='applied'"
            ).fetchall()
            for stored in rows:
                ticket = ProjectBindingTicket.model_validate_json(stored["doc"])
                receipt = ticket.receipt or {}
                if ticket.ticket_id == exclude_ticket_id:
                    continue
                if project_ref and receipt.get("project_ref") != project_ref:
                    continue
                if (receipt.get("machine_ref") != machine_ref
                        or receipt.get("root_fingerprint") != root_fingerprint):
                    continue
                revoked = ticket.model_copy(update={
                    "state": "revoked", "revoked_at": revoked_at,
                    "revoked_by": revoked_by, "revocation_reason": reason,
                    "updated_at": revoked_at,
                })
                result = connection.execute(
                    "UPDATE project_binding_ticket SET state='revoked',updated_at=?,doc=? "
                    "WHERE ticket_id=? AND state='applied'",
                    (revoked_at, revoked.model_dump_json(exclude_none=True),
                     ticket.ticket_id),
                )
                changed += int(result.rowcount)
        return changed


__all__ = ["ObjectDbProjectBindingRepository"]
