#!/usr/bin/env python3
"""Offline checks for production hosts moved out of repository tools."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
from pathlib import Path

from oc_app.hosts.cli.project_intent_dream import main as dream_main
from oc_app.hosts.cli.project_portfolio import main as portfolio_main
from oc_app.hosts.cli.team_usage import main as usage_main
from oc_app.hosts.workers.team_usage import main as sweep_main
from oc_app.hosts.workers import idea_top3
from oc_app.modules.team.adapters import otel_usage, usage


def check() -> None:
    sink = io.StringIO()
    with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        assert portfolio_main(["--selftest"]) == 0
        assert usage_main(["--selftest"]) == 0
        assert sweep_main(["--selftest"]) == 0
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

    payload = b'{"date":"2026-08-25","top3":[{"rank":1,"title":"A","score":9}]}'
    command = idea_top3.command(json.loads(payload), payload, occurred_at="2026-08-25T01:00:00Z")
    assert command == {
        "date": "2026-08-25", "count": 1,
        "source_version": __import__("hashlib").sha256(payload).hexdigest()[:24],
        "occurred_at": "2026-08-25T01:00:00Z",
    }
    assert "title" not in command

    first_retry = idea_top3.command(json.loads(payload), payload)
    second_retry = idea_top3.command(json.loads(payload), payload)
    assert first_retry == second_retry
    assert first_retry["occurred_at"] == "2026-08-25T00:00:00Z"

    print("operational hosts: PASS")


if __name__ == "__main__":
    check()
