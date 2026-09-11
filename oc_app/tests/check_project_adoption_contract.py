"""Project Adoption preview contract, CAS state, and checkpoint safety."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from oc_app.modules.project_adoption.adapters import ObjectDbAdoptionRepository
from oc_app.modules.project_adoption.application import ProjectAdoptionApplication


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-adoption-") as directory:
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(Path(directory) / "object.db").initialize()
        repository = ObjectDbAdoptionRepository(Path(directory) / "object.db")
        service = ProjectAdoptionApplication(
            repository, actor_ref=lambda: "principal://founder",
            clock=lambda: "2026-08-26T12:00:00Z",
        )
        started = service.start(
            source_id=_sha("source"), machine_ref="machine://hand-1",
            root_fingerprint=_sha("root"), candidate_cursor_digest=_sha("candidate-1"),
            scan_summary={"sessions": 2},
        )
        assert started["state"] == "started" and started["revision"] == 1
        assert service.start(
            source_id=_sha("source"), machine_ref="machine://hand-1",
            root_fingerprint=_sha("root"), candidate_cursor_digest=_sha("candidate-1"),
        )["run_id"] == started["run_id"]

        staged = service.stage(
            run_id=started["run_id"], candidate_cursor_digest=_sha("candidate-1"),
            operations=[{
                "action": "create_project", "target_ref": "project://demo",
                "payload": {"slug": "demo", "title": "Demo", "area": "product"},
                "evidence_refs": ["sha256:" + _sha("segment")],
                "reason": "the unbound current directory is the Adoption subject",
                "confidence": "high", "alternatives": ["link an existing Project"],
            }, {
                "action": "skip_evidence", "payload": {"reason": "completed-small-fix"},
                "reason": "a completed README typo does not need an active Task",
                "confidence": "high",
            }, {
                "action": "bind_project", "target_ref": "project://demo",
                "payload": {"target_id": "claude-code", "expected_state_digest": _sha("local")},
                "reason": "the reviewed Project must bind through the shared Client workflow",
                "confidence": "high",
            }],
        )
        plan = staged["plan"]
        unsigned = {key: value for key, value in plan.items() if key != "plan_digest"}
        assert hashlib.sha256(json.dumps(unsigned, ensure_ascii=False, sort_keys=True,
                                         separators=(",", ":")).encode()).hexdigest() == plan["plan_digest"]
        assert staged["state"] == "awaiting_review"
        # Staging and aborting mutate only process state. There is no checkpoint row.
        aborted = service.abort(run_id=started["run_id"], reason="user cancelled")
        assert aborted["state"] == "aborted"

        connection = __import__("sqlite3").connect(Path(directory) / "object.db")
        try:
            assert connection.execute("SELECT count(*) FROM project_adoption_checkpoint").fetchone()[0] == 0
            assert connection.execute("SELECT count(*) FROM project").fetchone()[0] == 0
        finally:
            connection.close()


def main() -> int:
    check()
    print("project adoption contract: preview digest and checkpoint safety pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
