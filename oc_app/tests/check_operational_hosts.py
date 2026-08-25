#!/usr/bin/env python3
"""Offline checks for production hosts moved out of repository tools."""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import tempfile
from pathlib import Path

from oc_app.hosts.cli.project_intent_dream import main as dream_main
from oc_app.hosts.cli.project_portfolio import main as portfolio_main
from oc_app.hosts.cli.team_usage import main as usage_main
from oc_app.hosts.workers.team_learning_report import main as learning_main
from oc_app.hosts.workers.team_usage import main as sweep_main
from oc_app.hosts.workers import idea_top3_lark, reflux_reflect
from oc_app.modules.team.adapters import otel_usage, usage
from oc_app.modules.workitem.application import build_idea_top3_draft, idea_top3_run_id
from oc_app.platform.notifications import lark


def check() -> None:
    sink = io.StringIO()
    with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        assert portfolio_main(["--selftest"]) == 0
        assert usage_main(["--selftest"]) == 0
        assert sweep_main(["--selftest"]) == 0
        assert learning_main(["--selftest"]) == 0

    with tempfile.TemporaryDirectory(prefix="oc-operational-hosts-") as temporary:
        root = Path(temporary)
        graph = root / "graph.json"
        graph.write_text('{"nodes": []}\n', encoding="utf-8")
        with contextlib.redirect_stdout(sink):
            assert dream_main(["--project", "one-creator", "--input", str(graph)]) == 0

        ledger = root / "usage.jsonl"
        payload = {
            "resourceLogs": [{"scopeLogs": [{"logRecords": [{
                "eventName": "claude_code.skill_activated",
                "attributes": [{"key": "skill.name", "value": {"stringValue": "architecture"}}],
            }]}]}]
        }
        assert otel_usage.fold(payload) == [("architecture", "skill", "claude-code")]
        assert otel_usage.ingest(payload, usage_path=str(ledger)) == 1
        assert usage.usage_counts(path=str(ledger)) == {"architecture": 1}

    payload = '{"date":"2026-08-25","top3":[{"rank":1,"title":"A","score":9}]}'
    run_id = idea_top3_run_id(payload)
    assert run_id == idea_top3_run_id(payload)
    assert build_idea_top3_draft(payload)[0] == run_id
    assert "Idea Factory 今日 Top3" in idea_top3_lark.render(json.loads(payload))
    assert reflux_reflect.default_run_id(
        dt.datetime(2026, 8, 25, tzinfo=dt.timezone.utc)
    ) == "oc-reflux-reflect-weekly:2026-W35"

    request = lark._request
    try:
        lark._request = lambda *_args, **_kwargs: {
            "code": 0, "data": {"message_id": "test-message"},
        }
        assert lark.send_text("hello", "test-chat", "test-token") == (
            True, "sent msg_id=test-message",
        )
    finally:
        lark._request = request

    print("operational hosts: PASS")


if __name__ == "__main__":
    check()
