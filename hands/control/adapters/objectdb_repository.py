"""Persistence for explicit Omnigent Host to OC Machine identity links."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from storage.relational import SQLiteFactory, SQLiteRepository
from ..domain import RuntimeBindingConflict, RuntimeHostLink


class ObjectDbHandsRepository(SQLiteRepository):
    def __init__(self, path: str | Path | None = None, *, factory: SQLiteFactory | None = None,
                 connection=None) -> None:
        if factory is None:
            raise ValueError('Hands repository requires an explicit SQLiteFactory')
        if path is not None and Path(path).expanduser().resolve() != factory.path.resolve():
            raise ValueError('repository path and factory disagree')
        super().__init__(factory=factory, connection=connection)

    @staticmethod
    def _link(row) -> RuntimeHostLink:
        return RuntimeHostLink.model_validate_json(row["doc"])

    def host_link(self, owner_ref: str, provider: str,
                  provider_host_ref: str) -> RuntimeHostLink | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM hand_host_link "
                "WHERE owner_ref=? AND provider=? AND provider_host_ref=?",
                (owner_ref, provider, provider_host_ref),
            ).fetchone()
        return self._link(row) if row else None

    def host_links(self, owner_ref: str) -> list[RuntimeHostLink]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM hand_host_link WHERE owner_ref=? ORDER BY machine_ref",
                (owner_ref,),
            ).fetchall()
        return [self._link(row) for row in rows]

    def host_links_for_machine(self, provider: str,
                               machine_ref: str) -> list[RuntimeHostLink]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM hand_host_link WHERE provider=? AND machine_ref=? "
                "ORDER BY owner_ref",
                (provider, machine_ref),
            ).fetchall()
        return [self._link(row) for row in rows]

    def put_host_link(self, link: RuntimeHostLink) -> None:
        try:
            with self._write() as connection:
                connection.execute(
                    "INSERT INTO hand_host_link(owner_ref,provider,provider_host_ref,machine_ref,"
                    "paired_by,created_at,revision,doc) VALUES(?,?,?,?,?,?,?,?)",
                    (link.owner_ref, link.provider, link.provider_host_ref, link.machine_ref,
                     link.paired_by, link.created_at, link.revision,
                     link.model_dump_json(exclude_none=True)),
                )
        except sqlite3.IntegrityError as error:
            raise RuntimeBindingConflict("runtime Host or Machine is already linked") from error

    def update_host_link(self, link: RuntimeHostLink, *, expected_revision: int) -> None:
        with self._write() as connection:
            result = connection.execute(
                "UPDATE hand_host_link SET machine_ref=?,paired_by=?,revision=?,doc=? "
                "WHERE owner_ref=? AND provider=? AND provider_host_ref=? AND revision=?",
                (link.machine_ref, link.paired_by, link.revision,
                 link.model_dump_json(exclude_none=True), link.owner_ref, link.provider,
                 link.provider_host_ref, expected_revision),
            )
            if result.rowcount != 1:
                raise RuntimeBindingConflict("runtime Host link revision conflict")


__all__ = ["ObjectDbHandsRepository"]
