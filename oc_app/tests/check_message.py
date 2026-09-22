#!/usr/bin/env python3
"""Message Domain/Application/Repository contract and isolation checks."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from oc_app.bootstrap.message_integrations import configured_message_recipient_ref
from oc_app.modules.message import (
    BoundMessageSink, MessageActor, MessageApplication, MessageConflict,
    ObjectDbMessageRepository,
)


def main() -> None:
    with patch.dict("os.environ", {"OC_MESSAGE_RECIPIENT_REF": "principal://carter"}, clear=True):
        assert configured_message_recipient_ref() == "principal://carter"
    with patch.dict("os.environ", {}, clear=True):
        try:
            configured_message_recipient_ref()
        except RuntimeError:
            pass
        else:
            raise AssertionError("deterministic Message recipient was inferred implicitly")
    with TemporaryDirectory(prefix="oc-message-") as directory:
        path = Path(directory) / "object.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        identity = {"value": "carter"}
        notifications: list[dict] = []
        audits: list[dict] = []
        ticks = iter(f"2026-09-21T10:{minute:02d}:00Z" for minute in range(40))
        app = MessageApplication(
            ObjectDbMessageRepository(path),
            actor=lambda: MessageActor(identity["value"]),
            clock=lambda: next(ticks),
            principal_exists=lambda ref: ref in {"principal://carter", "principal://member"},
            notification_observer=lambda message: notifications.append(message),
            audit=lambda event: audits.append(event),
        )
        sink = BoundMessageSink(
            app, "automation.prefect", lambda: "principal://carter",
        )
        first = sink.publish(
            source_event_key="completed:pat_1",
            message_type="automation.attempt.completed",
            summary="Task #1 已完成",
            instruction="查看结果并确认。",
            subject_refs=("kanban://demo/_work/1",),
            evidence_refs=("automation://attempt/pat_1",),
            occurred_at="2026-09-21T09:00:00Z",
        )
        message = first["message"]
        assert first["created"] and message["ref"] == "message://" + message["message_id"]
        duplicate = sink.publish(
            source_event_key="completed:pat_1", message_type="automation.attempt.completed",
            summary="Task #1 已完成", instruction="查看结果并确认。",
            subject_refs=("kanban://demo/_work/1",), evidence_refs=("automation://attempt/pat_1",),
            occurred_at="2026-09-21T09:00:00Z",
        )
        assert duplicate["created"] is False and len(notifications) == 1
        try:
            sink.publish(
                source_event_key="completed:pat_1", message_type="automation.attempt.completed",
                summary="篡改", occurred_at="2026-09-21T09:00:00Z",
            )
        except MessageConflict:
            pass
        else:
            raise AssertionError("same source key accepted a different immutable payload")

        page = app.list_messages()
        assert [row["message"]["message_id"] for row in page["messages"]] == [message["message_id"]]
        assert app.get_message(message["ref"])["effective_disposition"] == "unread"
        identity["value"] = "member"
        try:
            app.get_message(message["ref"])
        except KeyError:
            pass
        else:
            raise AssertionError("cross-principal Message read was allowed")
        identity["value"] = "carter"

        read = app.mark_read(message["ref"], 0, "read-1")
        assert read["effective_disposition"] == "read" and read["disposition"]["revision"] == 1
        replay = app.mark_read(message["ref"], 0, "read-1")
        assert replay["replayed"] and replay["receipt_ref"] == read["receipt_ref"]
        try:
            app.snooze(message["ref"], "2026-09-21T12:00:00Z", 1, "read-1")
        except MessageConflict:
            pass
        else:
            raise AssertionError("idempotency key reuse was accepted")
        snoozed = app.snooze(message["ref"], "2026-09-21T12:00:00Z", 1, "snooze-1")
        assert snoozed["effective_disposition"] == "snoozed"
        assert app.list_messages()["messages"] == []
        assert len(app.list_messages(include_snoozed=True)["messages"]) == 1
        acknowledged = app.acknowledge(message["ref"], 2, "ack-1")
        assert acknowledged["message"]["state"] == "resolved"
        assert acknowledged["effective_disposition"] == "acknowledged"

        source_message = sink.publish(
            source_event_key="blocked:pat_2", message_type="automation.attempt.blocked",
            summary="Task #2 阻塞", subject_refs=("automation://attempt/pat_2",),
            occurred_at="2026-09-21T09:30:00Z",
        )["message"]
        try:
            app.acknowledge(source_message["ref"], 0, "ack-source")
        except PermissionError:
            pass
        else:
            raise AssertionError("recipient resolved a source-completed Message")
        assert app.get_message(source_message["ref"])["disposition"] is None
        resolved = sink.resolve(source_event_key="blocked:pat_2")
        assert resolved["changed"] and resolved["message"]["state"] == "resolved"

        # Observer failures occur after commit and cannot erase accepted Message facts.
        failing_observers = MessageApplication(
            ObjectDbMessageRepository(path), actor=lambda: MessageActor("carter"),
            clock=lambda: "2026-09-21T10:39:00Z", principal_exists=lambda _: True,
            notification_observer=lambda _: (_ for _ in ()).throw(RuntimeError("push down")),
            audit=lambda _: (_ for _ in ()).throw(RuntimeError("audit down")),
        )
        durable = BoundMessageSink(
            failing_observers, "operations.health", lambda: "principal://carter",
        ).publish(
            source_event_key="red:database", message_type="operations.component.red",
            summary="Database is red", occurred_at="2026-09-21T10:30:00Z",
            subject_refs=("operations://component/database",),
        )["message"]
        assert failing_observers.get_message(durable["ref"])["message"]["state"] == "open"
        recorded = failing_observers.mark_read(durable["ref"], 0, "audit-failure")
        assert recorded["effective_disposition"] == "read"

        first_page = app.list_messages(state="all", limit=1, include_snoozed=True)
        assert first_page["next_cursor"]
        second_page = app.list_messages(
            state="all", cursor=first_page["next_cursor"], limit=2,
            include_snoozed=True,
        )
        first_ids = {row["message"]["message_id"] for row in first_page["messages"]}
        second_ids = {row["message"]["message_id"] for row in second_page["messages"]}
        assert first_ids.isdisjoint(second_ids) and len(first_ids | second_ids) == 3
        assert all("summary" not in event and "instruction" not in event for event in audits)
        assert not any(key in message for key in (
            "session_id", "run_id", "agent_ref", "handler_ref", "claimed_by",
        ))
    print("Message checks: PASS")


if __name__ == "__main__":
    main()
