#!/usr/bin/env python3
"""Focused V1 contract checks for the durable Founder inbox."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor

from oc_app.modules.founder_communication.adapters import (
    BoundFounderSignalSink, FounderSignalConflict, ObjectDbFounderSignalRepository,
)
from oc_app.modules.founder_communication.api import FounderCommunicationActor
from oc_app.modules.founder_communication.application import FounderCommunicationApplication


def _application(path: Path, *, founder: bool = True):
    ticks = iter(f"2026-09-06T01:00:{second:02d}Z" for second in range(60))
    app = FounderCommunicationApplication(
        ObjectDbFounderSignalRepository(path),
        actor=lambda: FounderCommunicationActor("founder" if founder else "member", founder),
        clock=lambda: next(ticks),
    )
    return app, BoundFounderSignalSink(app, "automation.prefect")


def _waiting(sink: BoundFounderSignalSink, source: str, *, summary: str = "自动执行等待回答"):
    attempt_id = source.split(":", 2)[1]
    return sink.publish(
        source_event_id=source,
        signal_type="automation.hitl.waiting",
        summary=summary,
        guide="进入执行现场回答；未处理前 Flow 保持暂停。",
        evidence_ref={"label": "Task 42", "href": "kanban://demo/_work/42"},
        action_ref={"label": "进入现场", "href": "/?v=workbench&task=42"},
        subject_refs=("project://demo", f"automation://attempt/{attempt_id}"),
        occurred_at="2026-09-06T00:59:59Z",
    )


def main() -> None:
    with TemporaryDirectory() as directory:
        path = Path(directory) / "object.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        app, sink = _application(path)
        first = _waiting(sink, "waiting:pat_1:el_1")
        duplicate = _waiting(sink, "waiting:pat_1:el_1")
        assert first["created"] is True and duplicate["created"] is False
        assert first["signal"]["signal_id"] == duplicate["signal"]["signal_id"]
        assert first["signal"]["blocking"] is True
        assert first["signal"]["mode"] == "action_required"
        assert first["signal"]["producer_id"] == "automation.prefect"

        # Two independent connections may retry the same source event at once;
        # one durable row wins and both callers receive that row.
        concurrent_apps = [_application(path)[1], _application(path)[1]]
        with ThreadPoolExecutor(max_workers=2) as pool:
            concurrent = list(pool.map(
                lambda selected: _waiting(selected, "waiting:pat_concurrent:el_1"),
                concurrent_apps,
            ))
        assert sum(1 for value in concurrent if value["created"]) == 1
        assert len({value["signal"]["signal_id"] for value in concurrent}) == 1

        try:
            _waiting(sink, "waiting:pat_1:el_1", summary="conflicting retry")
        except FounderSignalConflict:
            pass
        else:
            raise AssertionError("same source identity accepted a different payload")

        for bad in (
            {"evidence_ref": None},
            {"action_ref": None},
            {"evidence_ref": {"label": "bad", "href": "javascript:alert(1)"}},
        ):
            command = {
                "source_event_id": "waiting:bad:" + str(len(str(bad))),
                "signal_type": "automation.hitl.waiting",
                "summary": "bad",
                "guide": "act",
                "evidence_ref": {"label": "Task", "href": "task://1"},
                "action_ref": {"label": "Act", "href": "/act"},
                "occurred_at": "2026-09-06T01:00:00Z",
                **bad,
            }
            try:
                sink.publish(**command)
            except ValueError:
                pass
            else:
                raise AssertionError(f"invalid signal accepted: {bad}")

        second = _waiting(sink, "waiting:pat_1:el_2", summary="同一 Attempt 第二次等待")
        assert second["signal"]["signal_id"] != first["signal"]["signal_id"]
        assert len(sink.open_for(
            signal_type="automation.hitl.waiting", subject_ref="automation://attempt/pat_1",
        )) == 2

        resolved = sink.resolve(source_event_id="waiting:pat_1:el_1")
        assert resolved["changed"] is True and resolved["signal"]["state"] == "resolved"
        again = sink.resolve(source_event_id="waiting:pat_1:el_1")
        assert again["changed"] is False
        other = BoundFounderSignalSink(app, "operations.health")
        try:
            other.resolve(source_event_id="waiting:pat_1:el_2")
        except KeyError:
            pass
        else:
            raise AssertionError("one Producer resolved another Producer's Signal")

        rows = app.overview(state="all", limit=1)
        assert len(rows["signals"]) == 1 and rows["next_cursor"]
        next_page = app.overview(state="all", limit=1, cursor=rows["next_cursor"])
        assert len(next_page["signals"]) == 1
        assert rows["signals"][0]["signal_id"] != next_page["signals"][0]["signal_id"]
        assert app.get_signal(first["signal"]["signal_id"])["signal"]["state"] == "resolved"

        reopened, _ = _application(path)
        assert reopened.get_signal(second["signal"]["signal_id"])["signal"]["state"] == "open"

        outsider, _ = _application(path, founder=False)
        for operation in (outsider.overview, lambda: outsider.get_signal(first["signal"]["signal_id"])):
            try:
                operation()
            except PermissionError:
                pass
            else:
                raise AssertionError("non-founder read the Founder inbox")

    print("founder communication checks: PASS")


if __name__ == "__main__":
    main()
