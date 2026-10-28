#!/usr/bin/env python3
"""HITL reporting identity, privacy and publish-before-suspend checks."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from automation.messages import AutomationMessages
from automation import prefect_flows


class Sink:
    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}

    def publish(self, **command):
        self.rows[command["source_event_key"]] = {
            **command, "message_id": "msg_" + str(len(self.rows) + 1), "state": "open",
        }
        return {"ok": True, "created": True, "message": self.rows[command["source_event_key"]]}

    def open_for(self, *, message_type, subject_ref):
        return tuple(row for row in self.rows.values()
                     if row["message_type"] == message_type
                     and subject_ref in row["subject_refs"] and row["state"] == "open")

    def resolve(self, *, source_event_key, resolved_at=""):
        row = self.rows[source_event_key]
        changed = row["state"] == "open"
        row["state"] = "resolved"
        row["resolved_at"] = resolved_at
        return {"ok": True, "changed": changed, "message": row}

    def open(self, *, message_type):
        return tuple(row for row in self.rows.values()
                     if row["message_type"] == message_type and row["state"] == "open")


def observation(elicitation_ref: str = "elicit-1") -> dict:
    return {
        "signal": "waiting_human",
        "attempt": {
            "attempt_id": "pat_" + "a" * 32, "project": "demo", "task_id": "42",
            "updated_at": "2026-09-06T03:00:00Z",
        },
        "session": {
            "ref": "session-1", "observed_at": "2026-09-06T03:00:01Z",
            "pending_elicitation_refs": [elicitation_ref],
            "prompt": "must never be copied",
        },
    }


class FlowApp:
    def __init__(self, events: list[str], *, fail_publish: bool = False) -> None:
        self.events = events
        self.messages = self
        self.fail_publish = fail_publish

    def begin(self, *args, **kwargs):
        return {"signal": "running", "task": {"status": "running"},
                "attempt": observation()["attempt"]}

    def observe(self, attempt_id):
        return observation()

    def waiting(self, observed):
        self.events.append("publish")
        if self.fail_publish:
            raise RuntimeError("inbox down")

    def block(self, attempt_id, reason):
        self.events.append("block")
        return observation()


class StopAtSuspend(Exception):
    pass


def _flow_order(*, fail_publish: bool) -> list[str]:
    events: list[str] = []
    app = FlowApp(events, fail_publish=fail_publish)

    def suspend(**kwargs):
        events.append("suspend")
        raise StopAtSuspend()

    context = SimpleNamespace(flow_run=SimpleNamespace(
        id="flow-1", state=SimpleNamespace(type="RUNNING", id="running-state-1"),
    ))
    with patch.object(prefect_flows, "build_automation_application", return_value=app), \
            patch('oc_app.bootstrap.storage.configure_storage', return_value=(None, type('CheckedRuntime', (), {'check': lambda self: None})())), \
            patch.object(prefect_flows, "get_run_context", return_value=context), \
            patch.object(prefect_flows, "suspend_flow_run", side_effect=suspend):
        try:
            prefect_flows.execute_task.fn("demo", "42", "1", "key")
        except (RuntimeError, StopAtSuspend):
            pass
    return events


class TakeoverFlowApp:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    def begin(self, *args, **kwargs):
        return {
            "signal": "running", "task": {"status": "running"},
            "attempt": {"attempt_id": "pat_takeover"},
        }

    def observe(self, attempt_id):
        assert attempt_id == "pat_takeover"
        return {
            "signal": "human_control",
            "attempt": {
                "attempt_id": attempt_id, "control_mode": "takeover_requested",
            },
        }

    def confirm_takeover(self, attempt_id):
        self.events.append("confirm")
        return {"attempt_id": attempt_id, "control_mode": "human_control"}


def _takeover_flow_order() -> list[str]:
    events: list[str] = []
    app = TakeoverFlowApp(events)

    def suspend(**kwargs):
        events.append("suspend")
        raise StopAtSuspend()

    context = type("Context", (), {"flow_run": type("Run", (), {"id": "flow-1"})()})()
    with patch.object(prefect_flows, "build_automation_application", return_value=app), \
            patch('oc_app.bootstrap.storage.configure_storage', return_value=(None, type('CheckedRuntime', (), {'check': lambda self: None})())), \
            patch.object(prefect_flows, "get_run_context", return_value=context), \
            patch.object(prefect_flows, "suspend_flow_run", side_effect=suspend):
        try:
            prefect_flows.execute_task.fn("demo", "42", "1", "key")
        except StopAtSuspend:
            pass
    return events


def main() -> None:
    sink = Sink()
    reporter = AutomationMessages(sink)
    first = reporter.waiting(observation("elicit-1"))
    repeated = reporter.waiting(observation("elicit-1"))
    assert first["created"] is True and repeated["created"] is False
    encoded = str(first)
    assert "must never be copied" not in encoded and "elicit-1" in first["message"]["source_event_key"]
    reporter.resolve_waiting(observation("elicit-1"))
    second = reporter.waiting(observation("elicit-2"))
    assert second["message"]["source_event_key"].endswith(":elicit-2")
    assert len(sink.rows) == 2
    reporter.resolve_waiting(observation("elicit-2"))

    current = reporter.waiting(observation("elicit-current"))["message"]
    historical_observation = {
        **observation("elicit-old"),
        "attempt": {
            **observation()["attempt"],
            "attempt_id": "pat_" + "b" * 32,
        },
    }
    historical = reporter.waiting(historical_observation)["message"]
    unknown = sink.publish(
        source_event_key="waiting:unknown:elicit",
        message_type="automation.hitl.waiting",
        summary="unknown",
        instruction="",
        evidence_refs=(),
        subject_refs=("automation://attempt/pat_" + "c" * 32,),
        occurred_at="2026-09-06T03:00:02Z",
    )["message"]
    assert reporter.resolve_stale_waiting(
        {observation()["attempt"]["attempt_id"]},
        {observation()["attempt"]["attempt_id"], historical_observation["attempt"]["attempt_id"]},
        resolved_at="2026-09-06T03:00:03Z",
    ) == 1
    assert current["state"] == "open"
    assert historical["state"] == "resolved"
    assert unknown["state"] == "open"
    reporter.resolve_waiting(observation("elicit-current"))

    outcome = {
        "attempt": {**observation()["attempt"], "completed_at": "2026-09-06T03:02:00Z"},
        "task": {"id": "42"},
    }
    blocked = reporter.blocked(outcome, reason="missing acceptance evidence")
    assert blocked is not None and blocked["created"] is True
    assert "missing acceptance evidence" not in str(blocked)
    reporter.resolve_blocked(outcome)
    second_outcome = {
        **outcome,
        "attempt": {**outcome["attempt"], "updated_at": "2026-09-06T03:01:00Z"},
    }
    blocked_again = reporter.blocked(second_outcome, reason="missing acceptance evidence")
    assert blocked_again is not None and blocked_again["created"] is True
    assert blocked_again["message"]["source_event_key"] != blocked["message"]["source_event_key"]
    reporter.resolve_blocked(second_outcome, resolved_at="2026-09-06T03:01:30Z")
    superseded = {
        **outcome,
        "attempt": {
            **outcome["attempt"],
            "attempt_id": "pat_" + "b" * 32,
            "updated_at": "2026-09-06T03:01:40Z",
        },
    }
    old_attempt_block = reporter.blocked(outcome, reason="first Attempt stopped")
    assert old_attempt_block is not None and old_attempt_block["created"] is True
    reporter.resolve_blocked(superseded, resolved_at="2026-09-06T03:01:50Z")
    assert old_attempt_block["message"]["state"] == "resolved"
    completed = reporter.completed(outcome)
    assert completed["message"]["message_type"] == "automation.attempt.completed"
    task = {"id": "51", "revision": "7"}
    unroutable = reporter.unroutable(
        "demo", task, reason_code="runner", observed_at="2026-09-06T03:03:00Z",
    )
    assert "runner" not in unroutable["message"]["summary"].lower()
    repeated_unroutable = reporter.unroutable(
        "demo", task, reason_code="runner", observed_at="2026-09-06T03:03:30Z",
    )
    assert repeated_unroutable["created"] is False
    assert reporter.unroutable_reason(RuntimeError("unexpected database error")) is None
    assert reporter.resolve_unroutable(
        "demo", "51", resolved_at="2026-09-06T03:04:00Z",
    )
    recurrent_unroutable = reporter.unroutable(
        "demo", task, reason_code="runner", observed_at="2026-09-06T03:04:30Z",
    )
    assert recurrent_unroutable["created"] is True
    assert recurrent_unroutable["message"]["source_event_key"] != unroutable["message"]["source_event_key"]
    reporter.resolve_unroutable("demo", "51", resolved_at="2026-09-06T03:04:45Z")
    reporter.unroutable(
        "demo", {"id": "52", "revision": "8"}, reason_code="host",
        observed_at="2026-09-06T03:05:00Z",
    )
    assert reporter.resolve_stale_unroutable(
        "demo", {"51"}, resolved_at="2026-09-06T03:06:00Z",
    ) == 1

    assert _flow_order(fail_publish=False) == ["publish", "block", "suspend"]
    assert _flow_order(fail_publish=True) == ["publish"]
    assert _takeover_flow_order() == ["confirm", "suspend"]
    print("automation Message checks: PASS")


if __name__ == "__main__":
    main()
