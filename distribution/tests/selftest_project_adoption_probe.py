"""Local Project-scoped evidence, cursor, rewrite, and secret boundaries."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from distribution.client.project_adoption_probe.probe.cursor import (
    CursorConflictError,
    CursorStore,
    _digest,
)
from distribution.client.project_adoption_probe.probe.inventory import inventory
from distribution.client.project_adoption_probe.probe.readers import read_delta
from distribution.client.project_root import resolve_project_root
from distribution.client.state import ClientLayout


def _line(value: dict) -> str:
    return json.dumps(value, separators=(",", ":")) + "\n"


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-adoption-probe-") as directory:
        base = Path(directory)
        project = base / "project"
        child = project / "src"
        outside = base / "outside"
        sessions = base / "sessions"
        child.mkdir(parents=True); outside.mkdir(); sessions.mkdir()
        (project / ".oc").mkdir()
        (project / ".oc" / "project").write_text("demo\n", encoding="utf-8")
        assert resolve_project_root(child).root == project.resolve()
        os.environ["OC_PROJECT"] = "wrong-override"
        assert resolve_project_root(child).slug == "demo"

        matching = sessions / "matching.jsonl"
        matching.write_text(
            _line({"type": "user", "sessionId": "s1", "cwd": str(child),
                   "timestamp": "2026-08-26T01:00:00Z", "message": {"content": "build adoption"}})
            + _line({"type": "assistant", "sessionId": "s1", "cwd": str(child),
                     "timestamp": "2026-08-26T01:01:00Z", "message": {"content": [{"type": "text", "text": "done"}, {"type": "tool_use", "text": "never"}]}}),
            encoding="utf-8",
        )
        (sessions / "outside.jsonl").write_text(
            _line({"type": "user", "sessionId": "s2", "cwd": str(outside),
                   "timestamp": "2026-08-26T01:00:00Z", "message": {"content": "private outside body"}}),
            encoding="utf-8",
        )
        found = inventory(child, roots_by_engine={"claude-code": [sessions], "codex": []})
        assert len(found["sessions"]) == 1 and found["stats"]["unrelated"] == 1
        descriptor = found["sessions"][0]
        chunk = read_delta(descriptor, byte_budget=100_000)
        assert [item["text"] for item in chunk["events"]] == ["build adoption", "done"]
        matching.write_text(matching.read_text(encoding="utf-8") + _line({
            "type": "user", "sessionId": "s1", "cwd": str(child),
            "timestamp": "2026-08-26T01:02:00Z", "message": {"content": "api_key=super-secret-value"},
        }), encoding="utf-8")
        appended = read_delta(descriptor, chunk["candidate_cursor"], byte_budget=100_000)
        assert appended["events"] == [] and appended["stats"]["bytes"] > 0
        matching.write_text(
            _line({"type": "user", "sessionId": "s1", "cwd": str(child),
                   "timestamp": "2026-08-26T02:00:00Z", "message": {"content": "rewritten"}})
            + _line({"type": "assistant", "sessionId": "s1", "cwd": str(child),
                     "timestamp": "2026-08-26T02:01:00Z", "message": {"content": "and grew"}})
            + _line({"type": "user", "sessionId": "s1", "cwd": str(child),
                     "timestamp": "2026-08-26T02:02:00Z", "message": {"content": "more bytes than before"}}),
            encoding="utf-8",
        )
        rewritten = read_delta(descriptor, appended["candidate_cursor"], byte_budget=100_000)
        assert rewritten["rewritten"] is True, "a rewrite that also grows must not look like append"

        partial = sessions / "partial.jsonl"
        first = _line({"type": "user", "sessionId": "partial", "cwd": str(child),
                       "timestamp": "2026-08-26T03:00:00Z", "message": {"content": "first"}})
        second = _line({"type": "user", "sessionId": "partial", "cwd": str(child),
                        "timestamp": "2026-08-26T03:01:00Z", "message": {"content": "second"}})
        partial.write_text(first, encoding="utf-8")
        partial_descriptor = next(
            item for item in inventory(child, roots_by_engine={"claude-code": [sessions], "codex": []})["sessions"]
            if item["session_id"] == "partial"
        )
        baseline = read_delta(partial_descriptor, byte_budget=100_000)
        with partial.open("a", encoding="utf-8") as stream:
            stream.write(second[:-1])
        cut = read_delta(partial_descriptor, baseline["candidate_cursor"], byte_budget=100_000)
        assert cut["events"] == [], "a partial JSONL record must stay pending"
        with partial.open("a", encoding="utf-8") as stream:
            stream.write("\n")
        completed = read_delta(partial_descriptor, cut["candidate_cursor"], byte_budget=100_000)
        assert [item["text"] for item in completed["events"]] == ["second"]

        store = CursorStore(ClientLayout.resolve(base / "client"))
        state = store.save_candidate("source", {"s1": rewritten["candidate_cursor"]})
        try:
            store.commit("source", candidate_digest=state["candidate_digest"],
                         expected_committed_digest="wrong", server_receipt={})
        except CursorConflictError:
            pass
        else:
            raise AssertionError("cursor commit accepted without a matching finalized receipt")
        unsigned = {
            "schema": "oc.adoption.commit-receipt/1", "state": "finalized",
            "source_id": "source", "cursor_digest": state["candidate_digest"],
        }
        forged = {**unsigned, "receipt_digest": "0" * 64}
        try:
            store.commit("source", candidate_digest=state["candidate_digest"],
                         expected_committed_digest="", server_receipt=forged)
        except CursorConflictError:
            pass
        else:
            raise AssertionError("cursor commit accepted a forged server receipt")
        receipt = {**unsigned, "receipt_digest": _digest(unsigned)}
        committed = store.commit(
            "source", candidate_digest=state["candidate_digest"],
            expected_committed_digest="", server_receipt=receipt,
        )
        assert committed["server_receipt_digest"] == receipt["receipt_digest"]
        assert (base / "client").stat().st_mode & 0o777 == 0o700


def main() -> int:
    check()
    print("project adoption probe: root, scope, redaction, rewrite, and CAS pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
