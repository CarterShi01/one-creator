"""Object DB store for the router seat, its definition versions and decisions."""

from __future__ import annotations

import json

from oc_app.bootstrap.storage import repository_factory
from storage.migrations import Migration
from storage.relational import SQLiteFactory, SQLiteRepository

from ..api import AutomationConflict

AUTOMATION_SCHEMA_SQL = """
CREATE TABLE automation_seat (
  principal_ref    TEXT PRIMARY KEY,
  client_id        TEXT NOT NULL,
  state            TEXT NOT NULL CHECK(state IN ('on','paused')),
  last_check_in_at TEXT,
  revision         INTEGER NOT NULL CHECK(revision>=1),
  doc              TEXT NOT NULL CHECK(json_valid(doc))
);
CREATE INDEX ix_automation_seat_client ON automation_seat(client_id);

CREATE TABLE automation_definition (
  principal_ref TEXT NOT NULL,
  version       INTEGER NOT NULL CHECK(version>=1),
  saved_at      TEXT NOT NULL,
  digest        TEXT NOT NULL,
  doc           TEXT NOT NULL CHECK(json_valid(doc)),
  PRIMARY KEY(principal_ref, version)
);

CREATE TABLE automation_decision (
  decision_id   TEXT PRIMARY KEY,
  principal_ref TEXT NOT NULL,
  message_ref   TEXT,
  task_ref      TEXT,
  outcome       TEXT NOT NULL,
  created_at    TEXT NOT NULL,
  doc           TEXT NOT NULL CHECK(json_valid(doc))
);
CREATE INDEX ix_automation_decision_message
  ON automation_decision(principal_ref, message_ref, created_at);
CREATE INDEX ix_automation_decision_task
  ON automation_decision(principal_ref, task_ref, created_at);
CREATE INDEX ix_automation_decision_time
  ON automation_decision(principal_ref, created_at);
"""

#: "The next connection this person allows becomes the router": written when
#: the person copies the router sentence, read once on the consent page.
#: Appended to the single migration tail (``oc_app.bootstrap.retired_schemas``).
SEAT_INTENT_SQL = """
CREATE TABLE IF NOT EXISTS automation_seat_intent (
  principal_ref TEXT PRIMARY KEY,
  expires_at    TEXT NOT NULL,
  doc           TEXT NOT NULL CHECK(json_valid(doc))
);
"""

#: Tables of the automation OC used to run itself (task sessions, attempts,
#: runners, lanes, per-project policy). Nothing has read them since Omnigent and
#: Prefect left on 2026-11-10, and the owner allowed their rows to go.
RETIRED_TABLES = (
    "automation_attempt_binding", "task_session_binding", "automation_runner",
    "automation_lane", "project_automation_policy",
)
RETIRED_DROP_SQL = "\n".join(f"DROP TABLE IF EXISTS {name};" for name in RETIRED_TABLES)


def schema_contributions() -> tuple[Migration, ...]:
    # Appended after every earlier owner: the registry order is append-only.
    return (
        Migration("automation.v1", "automation", 1, AUTOMATION_SCHEMA_SQL,
                  ("work.tasks.v2",), baseline=False),
        Migration("retired.drop.v1", "retired.drop", 1, RETIRED_DROP_SQL,
                  ("automation.v1",), baseline=False),
    )


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class SqlAutomationRepository(SQLiteRepository):
    def __init__(self, path=None, *, factory: SQLiteFactory | None = None, connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    # ------------------------------------------------------------------ seat
    def seat(self, principal_ref: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM automation_seat WHERE principal_ref=?", (principal_ref,),
            ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def seats_with_deferred(self) -> list[dict]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM automation_seat WHERE json_array_length("
                "coalesce(json_extract(doc,'$.deferred_push'),'[]'))>0",
            ).fetchall()
        return [json.loads(row["doc"]) for row in rows]

    def seat_for_client(self, principal_ref: str, client_id: str) -> dict | None:
        seat = self.seat(principal_ref)
        return seat if seat and client_id and seat.get("client_id") == client_id else None

    def save_seat(self, seat: dict, *, expected_revision: int | None = None) -> dict:
        with self._write() as connection:
            row = connection.execute(
                "SELECT revision FROM automation_seat WHERE principal_ref=?",
                (seat["principal_ref"],),
            ).fetchone()
            current = int(row["revision"]) if row is not None else 0
            if expected_revision is not None and current != int(expected_revision):
                raise AutomationConflict("the seat changed; read it again")
            connection.execute(
                "INSERT INTO automation_seat(principal_ref,client_id,state,last_check_in_at,"
                "revision,doc) VALUES(?,?,?,?,?,?) ON CONFLICT(principal_ref) DO UPDATE SET "
                "client_id=excluded.client_id,state=excluded.state,"
                "last_check_in_at=excluded.last_check_in_at,revision=excluded.revision,"
                "doc=excluded.doc",
                (seat["principal_ref"], seat["client_id"], seat["state"],
                 seat.get("last_check_in_at"), seat["revision"], _json(seat)),
            )
        return seat

    def delete_seat(self, principal_ref: str) -> bool:
        with self._write() as connection:
            count = connection.execute(
                "DELETE FROM automation_seat WHERE principal_ref=?", (principal_ref,),
            ).rowcount
        return count == 1

    # ----------------------------------------------------------- seat intent
    def intent(self, principal_ref: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM automation_seat_intent WHERE principal_ref=?", (principal_ref,),
            ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def save_intent(self, intent: dict) -> dict:
        with self._write() as connection:
            connection.execute(
                "INSERT INTO automation_seat_intent(principal_ref,expires_at,doc) VALUES(?,?,?) "
                "ON CONFLICT(principal_ref) DO UPDATE SET expires_at=excluded.expires_at,"
                "doc=excluded.doc",
                (intent["principal_ref"], intent["expires_at"], _json(intent)),
            )
        return intent

    def clear_intent(self, principal_ref: str) -> None:
        with self._write() as connection:
            connection.execute("DELETE FROM automation_seat_intent WHERE principal_ref=?",
                               (principal_ref,))

    # ------------------------------------------------------------ definition
    def definition(self, principal_ref: str, version: int | None = None) -> dict | None:
        with self._read() as connection:
            if version is None:
                row = connection.execute(
                    "SELECT doc FROM automation_definition WHERE principal_ref=? "
                    "ORDER BY version DESC LIMIT 1", (principal_ref,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT doc FROM automation_definition WHERE principal_ref=? AND version=?",
                    (principal_ref, int(version)),
                ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def definitions(self, principal_ref: str, *, limit: int = 50) -> list[dict]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM automation_definition WHERE principal_ref=? "
                "ORDER BY version DESC LIMIT ?", (principal_ref, max(1, min(int(limit), 200))),
            ).fetchall()
        return [json.loads(row["doc"]) for row in rows]

    def add_definition(self, definition: dict) -> dict:
        with self._write() as connection:
            row = connection.execute(
                "SELECT max(version) AS version FROM automation_definition WHERE principal_ref=?",
                (definition["principal_ref"],),
            ).fetchone()
            latest = int(row["version"] or 0)
            if definition["version"] != latest + 1:
                raise AutomationConflict("the definition changed; read it again")
            connection.execute(
                "INSERT INTO automation_definition(principal_ref,version,saved_at,digest,doc) "
                "VALUES(?,?,?,?,?)",
                (definition["principal_ref"], definition["version"], definition["saved_at"],
                 definition["digest"], _json(definition)),
            )
        return definition

    # -------------------------------------------------------------- decision
    def add_decision(self, decision: dict) -> dict:
        with self._write() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO automation_decision(decision_id,principal_ref,"
                "message_ref,task_ref,outcome,created_at,doc) VALUES(?,?,?,?,?,?,?)",
                (decision["decision_id"], decision["principal_ref"], decision["message_ref"],
                 decision["task_ref"], decision["outcome"], decision["created_at"],
                 _json(decision)),
            )
        return decision

    def save_decision(self, decision: dict) -> dict:
        with self._write() as connection:
            count = connection.execute(
                "UPDATE automation_decision SET task_ref=?,outcome=?,doc=? "
                "WHERE decision_id=? AND principal_ref=?",
                (decision["task_ref"], decision["outcome"], _json(decision),
                 decision["decision_id"], decision["principal_ref"]),
            ).rowcount
        if count != 1:
            raise KeyError(decision["decision_id"])
        return decision

    def decision(self, principal_ref: str, decision_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM automation_decision WHERE decision_id=? AND principal_ref=?",
                (decision_id, principal_ref),
            ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def decisions_for_messages(self, principal_ref: str,
                               message_refs: list[str]) -> dict[str, list[dict]]:
        """Decisions per Message, oldest first."""

        result: dict[str, list[dict]] = {}
        wanted = [ref for ref in dict.fromkeys(message_refs) if ref]
        for start in range(0, len(wanted), 400):
            chunk = wanted[start:start + 400]
            marks = ",".join("?" for _ in chunk)
            with self._read() as connection:
                rows = connection.execute(
                    "SELECT message_ref,doc FROM automation_decision WHERE principal_ref=? "
                    f"AND message_ref IN ({marks}) ORDER BY created_at,decision_id",
                    (principal_ref, *chunk),
                ).fetchall()
            for row in rows:
                result.setdefault(str(row["message_ref"]), []).append(json.loads(row["doc"]))
        return result

    def decisions_for_task(self, principal_ref: str, task_ref: str) -> list[dict]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM automation_decision WHERE principal_ref=? AND task_ref=? "
                "ORDER BY created_at,decision_id", (principal_ref, task_ref),
            ).fetchall()
        return [json.loads(row["doc"]) for row in rows]

    def recent_decisions(self, principal_ref: str, *, limit: int = 50) -> list[dict]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM automation_decision WHERE principal_ref=? "
                "ORDER BY created_at DESC,decision_id LIMIT ?",
                (principal_ref, max(1, min(int(limit), 200))),
            ).fetchall()
        return [json.loads(row["doc"]) for row in rows]

    def count_work_since(self, principal_ref: str, since: str) -> int:
        with self._read() as connection:
            row = connection.execute(
                "SELECT count(*) AS n FROM automation_decision WHERE principal_ref=? "
                "AND outcome='open_work' AND created_at>=?", (principal_ref, since),
            ).fetchone()
        return int(row["n"])


__all__ = [
    "AUTOMATION_SCHEMA_SQL", "RETIRED_TABLES", "SqlAutomationRepository",
    "schema_contributions",
]
