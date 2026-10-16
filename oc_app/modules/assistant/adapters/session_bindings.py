"""OC-owned binding from external assistant Sessions to one principal scope."""

from storage.migrations import Migration
from storage.relational import SQLiteRepository


SQL = """
CREATE TABLE oc_assistant_session_binding (
 provider_id TEXT NOT NULL,
 session_id TEXT NOT NULL,
 tenant_id TEXT NOT NULL,
 principal_ref TEXT NOT NULL,
 created_at TEXT NOT NULL,
 PRIMARY KEY(provider_id,session_id),
 FOREIGN KEY(tenant_id) REFERENCES oc_tenant(tenant_id)
);
CREATE INDEX oc_assistant_session_owner
 ON oc_assistant_session_binding(tenant_id,principal_ref,provider_id,session_id);
"""


def schema_contributions():
    return (Migration("assistant.v1", "assistant", 1, SQL, ("authorization.v1",)),)


class SqlAssistantSessionBindings(SQLiteRepository):
    def claim(self, provider_id, session_id, tenant_id, principal_ref, created_at):
        facts = tuple(str(value or "").strip() for value in (
            provider_id, session_id, tenant_id, principal_ref, created_at,
        ))
        if not all(facts) or not facts[3].startswith("principal://"):
            raise ValueError("complete assistant Session binding facts are required")
        with self._write() as connection:
            row = connection.execute(
                "SELECT tenant_id,principal_ref FROM oc_assistant_session_binding WHERE provider_id=? AND session_id=?",
                facts[:2],
            ).fetchone()
            if row is not None:
                if (row[0], row[1]) != facts[2:4]:
                    raise PermissionError("assistant Session belongs to another principal")
                return
            connection.execute(
                "INSERT INTO oc_assistant_session_binding VALUES (?,?,?,?,?)", facts,
            )

    def owned(self, provider_id, session_id, tenant_id, principal_ref):
        with self._read() as connection:
            row = connection.execute(
                "SELECT 1 FROM oc_assistant_session_binding WHERE provider_id=? AND session_id=? AND tenant_id=? AND principal_ref=?",
                (provider_id, session_id, tenant_id, principal_ref),
            ).fetchone()
            return row is not None

    def session_ids(self, provider_id, tenant_id, principal_ref):
        with self._read() as connection:
            return frozenset(row[0] for row in connection.execute(
                "SELECT session_id FROM oc_assistant_session_binding WHERE provider_id=? AND tenant_id=? AND principal_ref=?",
                (provider_id, tenant_id, principal_ref),
            ).fetchall())


__all__ = ["SqlAssistantSessionBindings", "schema_contributions"]
