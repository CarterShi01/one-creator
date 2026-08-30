"""One-time Project binding ticket persistence."""

from __future__ import annotations

import contextlib
from pathlib import Path

from oc_app.platform.persistence.object_db import connect, immediate_transaction

from ..domain.binding import ProjectBindingTicket


class ObjectDbProjectBindingRepository:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = path

    def put_ticket(self, ticket: ProjectBindingTicket) -> None:
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            connection.execute(
                "INSERT INTO project_binding_ticket(ticket_id,ticket_hash,owner_ref,state,expires_at,updated_at,doc) "
                "VALUES(?,?,?,?,?,?,?)",
                (ticket.ticket_id, ticket.ticket_hash, ticket.owner_ref, ticket.state,
                 ticket.manifest.expires_at, ticket.updated_at, ticket.model_dump_json(exclude_none=True)),
            )

    def ticket_by_hash(self, ticket_hash: str, owner_ref: str) -> ProjectBindingTicket:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM project_binding_ticket WHERE ticket_hash=? AND owner_ref=?",
                (ticket_hash, owner_ref),
            ).fetchone()
        if row is None:
            raise KeyError("project binding ticket")
        return ProjectBindingTicket.model_validate_json(row[0])

    def update_ticket(self, ticket: ProjectBindingTicket, *, expected_state: str) -> None:
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            result = connection.execute(
                "UPDATE project_binding_ticket SET state=?,updated_at=?,doc=? "
                "WHERE ticket_id=? AND state=?",
                (ticket.state, ticket.updated_at, ticket.model_dump_json(exclude_none=True),
                 ticket.ticket_id, expected_state),
            )
            if result.rowcount != 1:
                raise RuntimeError("project binding ticket state conflict")

    def has_applied_receipt(self, *, project_ref: str, machine_ref: str,
                            root_fingerprint: str) -> bool:
        """Return true only for a receipt already verified by Project Binding.

        JSON is intentionally validated through the domain model instead of
        relying on SQLite JSON extensions: the receipt is security evidence,
        not merely an indexed projection.
        """
        with contextlib.closing(connect(self._path)) as connection:
            rows = connection.execute(
                "SELECT doc FROM project_binding_ticket WHERE state='applied'"
            ).fetchall()
        for row in rows:
            ticket = ProjectBindingTicket.model_validate_json(row["doc"])
            receipt = ticket.receipt or {}
            if (
                receipt.get("project_ref") == project_ref
                and receipt.get("machine_ref") == machine_ref
                and receipt.get("root_fingerprint") == root_fingerprint
            ):
                return True
        return False


__all__ = ["ObjectDbProjectBindingRepository"]
