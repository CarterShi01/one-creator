#!/usr/bin/env python3
"""message.v2 withdraws only the open Messages of the retired Notebook producer."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from oc_app.bootstrap.storage import registered_schemas
from oc_app.modules.automation.inbox.adapters import ObjectDbMessageRepository
from storage.api import StorageRuntime
from storage.relational import immediate_transaction


def _row(message_id: str, producer: str, message_type: str, state: str) -> tuple:
    doc = {
        "schema": "oc.message/1", "message_id": message_id, "ref": "message://" + message_id,
        "recipient_ref": "principal://carter", "producer_id": producer,
        "source_event_key": message_id, "message_type": message_type,
        "kind": "action_required", "priority": "normal", "summary": "fixture",
        "instruction": "", "subject_refs": [], "evidence_refs": [],
        "completion_policy": "source", "state": state,
        "occurred_at": "2026-10-01T00:00:00Z", "received_at": "2026-10-01T00:00:01Z",
        "resolved_at": "2026-10-02T00:00:00Z" if state == "resolved" else None,
        "withdrawn_at": None, "revision": 2 if state == "resolved" else 1,
        "payload_digest": "b" * 64,
    }
    return (message_id, doc["recipient_ref"], producer, message_id, message_type,
            "action_required", "normal", "source", state, doc["occurred_at"],
            doc["received_at"], doc["resolved_at"], None, doc["revision"], "b" * 64,
            json.dumps(doc))


def main() -> None:
    migrations = registered_schemas()
    boundary = next(i for i, migration in enumerate(migrations)
                    if migration.migration_id == "message.v2")
    # Later owners may append their own migrations; none of them may touch Message.
    assert not any(migration.migration_id.startswith("message.")
                   for migration in migrations[boundary + 1:]), "message.v2 must be the last Message migration"
    with TemporaryDirectory(prefix="oc-message-notebook-") as directory:
        path = Path(directory) / "object.db"
        old = StorageRuntime(path=path, migrations=migrations[:boundary])
        old.initialize()
        rows = (
            _row("msg_" + "1" * 24, "notebook.metadata", "notebook.inbox.backlog", "open"),
            _row("msg_" + "2" * 24, "notebook.metadata", "notebook.inbox.backlog", "resolved"),
            _row("msg_" + "3" * 24, "operations.health", "operations.component.red", "open"),
        )
        with old.relational.connect() as handle:
            with immediate_transaction(handle) as connection:
                connection.executemany(
                    "INSERT INTO message VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows,
                )
        new = StorageRuntime(path=path, migrations=migrations)
        # message.v2 plus whatever later owners appended after it.
        assert new.upgrade()["registered"] == len(migrations) - boundary
        repository = ObjectDbMessageRepository(factory=new.relational)
        withdrawn = repository.get("msg_" + "1" * 24)
        assert withdrawn["state"] == "withdrawn", withdrawn
        assert withdrawn["withdraw_reason"] == "producer-retired"
        assert withdrawn["revision"] == 2 and withdrawn["withdrawn_at"].endswith("Z")
        with new.relational.connect() as connection:
            column = connection.execute(
                "SELECT state,revision,withdrawn_at FROM message WHERE message_id=?",
                ("msg_" + "1" * 24,),
            ).fetchone()
        assert (column[0], column[1]) == ("withdrawn", 2) and column[2] == withdrawn["withdrawn_at"]
        assert repository.get("msg_" + "2" * 24)["state"] == "resolved"
        assert repository.get("msg_" + "3" * 24)["state"] == "open"
    print("Message Notebook retirement migration: PASS")


if __name__ == "__main__":
    main()
