#!/usr/bin/env python3
"""One-way predecessor inbox to Message authority migration rehearsal."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from oc_app.bootstrap.message_migration import commit_message_cutover
from oc_app.bootstrap.storage import registered_schemas, storage_runtime
from oc_app.modules.automation.inbox.adapters.migration_report import inspect_predecessor
from storage.api import StorageRuntime
from storage.relational import immediate_transaction


def main() -> None:
    migrations = registered_schemas()
    boundary = next(i for i, migration in enumerate(migrations)
                    if migration.migration_id == "message.v1")
    with TemporaryDirectory(prefix="oc-message-migration-") as directory:
        path = Path(directory) / "object.db"
        old = StorageRuntime(path=path, migrations=migrations[:boundary])
        old.initialize()
        legacy = {
            "schema": "oc.founder-signal/1", "signal_id": "fs_0123456789abcdef01234567",
            "producer_id": "idea_factory.daily", "source_event_id": "top3:2026-09-21:v1",
            "signal_type": "idea_factory.daily_top3", "mode": "update", "blocking": False,
            "group": "digest", "severity": "info", "summary": "Top 3 已生成", "guide": "",
            "evidence_ref": {"label": "Idea", "href": "information://idea-factory/daily-top3"},
            "action_ref": {"label": "old route", "href": "/?legacy=1"},
            "subject_refs": ["information://idea-factory/daily-top3"],
            "resolution": "acknowledge", "occurred_at": "2026-09-21T09:00:00Z",
            "received_at": "2026-09-21T09:00:01Z", "state": "open", "resolved_at": None,
            "payload_digest": "a" * 64,
        }
        with old.relational.connect() as handle:
          with immediate_transaction(handle) as connection:
            connection.execute(
                "INSERT INTO oc_account_authority VALUES(1,'active','fixture',1,'2026-09-21T00:00:00Z')"
            )
            connection.execute(
                "INSERT INTO oc_account_user(id,display_name,role,status,session_epoch,"
                "permission_profile,permission_overrides,permission_revision,created_at,"
                "activated_at,last_login_at,password_algo,password_salt,password_hash,password_n,"
                "password_r,password_p,password_dklen,preferences,extra) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("carter", "Carter", "owner", "active", 1, "full-collaborator", "{}", 1,
                 "2026-09-21T00:00:00Z", "2026-09-21T00:00:00Z", None,
                 None, None, None, None, None, None, None,
                 json.dumps({"cockpit_triage": {"revision": 1, "marks": {
                     legacy["signal_id"]: {"state": "done"},
                 }}}), "{}"),
            )
            connection.execute(
                "INSERT INTO oc_account_user(id,display_name,role,status,session_epoch,"
                "permission_profile,permission_overrides,permission_revision,created_at,"
                "activated_at,last_login_at,password_algo,password_salt,password_hash,password_n,"
                "password_r,password_p,password_dklen,preferences,extra) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("another-owner", "Another", "owner", "active", 1, "full-collaborator", "{}", 1,
                 "2026-09-21T00:00:00Z", "2026-09-21T00:00:00Z", None,
                 None, None, None, None, None, None, None, "{}", "{}"),
            )
            connection.execute(
                "INSERT INTO founder_signal(signal_id,producer_id,source_event_id,signal_type,"
                "group_name,severity,blocking,state,occurred_at,received_at,resolved_at,"
                "payload_digest,doc) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (legacy["signal_id"], legacy["producer_id"], legacy["source_event_id"],
                 legacy["signal_type"], legacy["group"], legacy["severity"], 0, legacy["state"],
                 legacy["occurred_at"], legacy["received_at"], None,
                 legacy["payload_digest"], json.dumps(legacy, ensure_ascii=False)),
            )
        missing_recipient = inspect_predecessor(path)
        assert missing_recipient["ready"] is False
        assert missing_recipient["problems"] == [
            "predecessor rows require an explicit recipient_ref",
        ]
        report = inspect_predecessor(path, recipient_ref="principal://carter")
        assert report["ready"] is True and report["state"] == "predecessor"
        assert report["message_count"] == 1
        assert report["active_owner_ids"] == ["another-owner", "carter"]
        assert report["recipient_ref"] == "principal://carter"
        assert report["linked_disposition_marks"] == 1
        unsafe = {**legacy, "evidence_ref": {"label": "external", "href": "https://example.test/raw"}}
        with old.relational.connect() as connection:
          with immediate_transaction(connection):
            connection.execute(
                "UPDATE founder_signal SET doc=? WHERE signal_id=?",
                (json.dumps(unsafe, ensure_ascii=False), legacy["signal_id"]),
            )
        rewritten = inspect_predecessor(path, recipient_ref="principal://carter")
        assert rewritten["ready"] is True
        assert rewritten["rewritten_evidence_refs"] == 1
        try:
            storage_runtime(path).upgrade()
        except Exception:
            pass
        else:
            raise AssertionError("migration must require an explicit recipient intent")
        invalid_subject = {**unsafe, "subject_refs": ["https://example.test/not-a-ref"]}
        with old.relational.connect() as connection:
          with immediate_transaction(connection):
            connection.execute(
                "UPDATE founder_signal SET doc=? WHERE signal_id=?",
                (json.dumps(invalid_subject, ensure_ascii=False), legacy["signal_id"]),
            )
        rejected = inspect_predecessor(path, recipient_ref="principal://carter")
        assert rejected["ready"] is False
        assert rejected["problems"] == ["1 predecessor rows contain unconvertible typed refs"]
        with old.relational.connect() as connection:
          with immediate_transaction(connection):
            connection.execute(
                "UPDATE founder_signal SET doc=? WHERE signal_id=?",
                (json.dumps(unsafe, ensure_ascii=False), legacy["signal_id"]),
            )
        receipt = commit_message_cutover(path, recipient_ref="principal://carter")
        assert receipt["status"] == "committed"
        assert receipt["rewritten_evidence_refs"] == 1
        upgraded = storage_runtime(path)
        upgraded.check()
        with upgraded.relational.connect(readonly=True) as connection:
            names = {row[0] for row in connection.execute(
                "SELECT name FROM sqlite_schema WHERE type='table'"
            )}
            assert "founder_signal" not in names
            assert {"message", "message_disposition", "message_command_receipt"} <= names
            row = connection.execute("SELECT doc FROM message").fetchone()
            message = json.loads(row[0])
            assert message["message_id"] == "msg_0123456789abcdef01234567"
            assert message["recipient_ref"] == "principal://carter"
            assert message["payload_digest"] == "a" * 64
            assert "action_ref" not in message and message["completion_policy"] == "acknowledge"
            assert message["evidence_refs"] == ["information://idea-factory/daily-top3"]
            assert message["state"] == "resolved" and message["revision"] == 2
            assert message["resolved_at"] == legacy["received_at"]
            disposition = json.loads(connection.execute(
                "SELECT doc FROM message_disposition"
            ).fetchone()[0])
            assert disposition["acknowledged_at"] == legacy["received_at"]
            preferences = json.loads(connection.execute(
                "SELECT preferences FROM oc_account_user WHERE id='carter'"
            ).fetchone()[0])
            assert "cockpit_triage" not in preferences
        current = inspect_predecessor(path)
        assert current["ready"] is True and current["state"] == "current"
        assert current["message_count"] == 1
    print("Message migration checks: PASS")


if __name__ == "__main__":
    main()
