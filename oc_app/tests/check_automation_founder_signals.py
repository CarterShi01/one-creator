#!/usr/bin/env python3
"""HITL reporting identity, privacy and publish-before-suspend checks."""

from __future__ import annotations

from unittest.mock import patch

from automation.founder_signals import AutomationFounderSignals
from automation import prefect_flows


class Sink:
    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}

    def publish(self, **command):
        self.rows[command["source_event_id"]] = {
            **command, "signal_id": "fs_" + str(len(self.rows) + 1), "state": "open",
        }
        return {"ok": True, "created": True, "signal": self.rows[command["source_event_id"]]}

    def open_for(self, *, signal_type, subject_ref):
        return tuple(row for row in self.rows.values()
                     if row["signal_type"] == signal_type
                     and subject_ref in row["subject_refs"] and row["state"] == "open")

    def resolve(self, *, source_event_id, resolved_at=""):
        row = self.rows[source_event_id]
        changed = row["state"] == "open"
        row["state"] = "resolved"
        row["resolved_at"] = resolved_at
        return {"ok": True, "changed": changed, "signal": row}

    def open(self, *, signal_type):
        return tuple(row for row in self.rows.values()
                     if row["signal_type"] == signal_type and row["state"] == "open")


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
        self.founder_signals = self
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


class StopAtSuspend(Exception):
    pass


def _flow_order(*, fail_publish: bool) -> list[str]:
    events: list[str] = []
    app = FlowApp(events, fail_publish=fail_publish)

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
        except (RuntimeError, StopAtSuspend):
            pass
    return events


def main() -> None:
    sink = Sink()
    reporter = AutomationFounderSignals(sink)
    first = reporter.waiting(observation("elicit-1"))
    repeated = reporter.waiting(observation("elicit-1"))
    assert first["created"] is True and repeated["created"] is False
    encoded = str(first)
    assert "must never be copied" not in encoded and "elicit-1" in first["signal"]["source_event_id"]
    reporter.resolve_waiting(observation("elicit-1"))
    second = reporter.waiting(observation("elicit-2"))
    assert second["signal"]["source_event_id"].endswith(":elicit-2")
    assert len(sink.rows) == 2
    reporter.resolve_waiting(observation("elicit-2"))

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
    assert blocked_again["signal"]["source_event_id"] != blocked["signal"]["source_event_id"]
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
    assert old_attempt_block["signal"]["state"] == "resolved"
    completed = reporter.completed(outcome)
    assert completed["signal"]["signal_type"] == "automation.attempt.completed"
    task = {"id": "51", "revision": "7"}
    unroutable = reporter.unroutable(
        "demo", task, reason_code="runner", observed_at="2026-09-06T03:03:00Z",
    )
    assert "runner" not in unroutable["signal"]["summary"].lower()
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
    assert recurrent_unroutable["signal"]["source_event_id"] != unroutable["signal"]["source_event_id"]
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
    print("automation FounderSignal checks: PASS")


if __name__ == "__main__":
    main()
