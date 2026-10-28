"""Fault/retry receipts, binding finalize, and two-ended checkpoint order."""

from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path

from distribution.client.project_adoption_probe.probe.cursor import CursorStore
from distribution.client.state import ClientLayout
from oc_app.modules.project_adoption.adapters import ObjectDbAdoptionRepository
from oc_app.modules.project_adoption.application import ProjectAdoptionApplication


def sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class Projects:
    def __init__(self) -> None:
        self.fail_on_read: int | None = 3
        self.reads = 0
        self.issued = 0

    def get_project(self, slug: str) -> dict:
        self.reads += 1
        if self.fail_on_read == self.reads:
            raise OSError("injected Project read failure")
        return {"slug": slug, "revision": 1}

    def issue_binding(self, **command) -> dict:
        self.issued += 1
        return {"ticket": "opaque-ticket", "ticket_id": "pbt_" + "a" * 32,
                "project_ref": "project://demo", "project_payload_digest": sha("project")}

    def record_binding_receipt(self, *, ticket: str, receipt: dict) -> dict:
        assert ticket == "opaque-ticket"
        return receipt


class CreateProjects(Projects):
    def __init__(self) -> None:
        super().__init__()
        self.fail_on_read = None
        self.project: dict | None = None
        self.writes = 0

    def get_project(self, slug: str) -> dict:
        if self.project is None:
            raise KeyError(slug)
        return dict(self.project)

    def upsert_project(self, **payload) -> dict:
        self.writes += 1
        if self.project is not None:
            raise AssertionError("crash recovery attempted a duplicate Project write")
        self.project = {**payload, "revision": 1, "status": "active"}
        return dict(self.project)


class StableProjects(Projects):
    def __init__(self) -> None:
        super().__init__()
        self.fail_on_read = None


class ReceiptGapRepository:
    """Inject a crash after the domain write but before its success receipt."""

    def __init__(self, delegate: ObjectDbAdoptionRepository) -> None:
        self.delegate = delegate
        self.fail_once = True

    def __getattr__(self, name: str):
        return getattr(self.delegate, name)

    def complete_operation(self, run_id: str, operation_id: str,
                           receipt: dict, *, at: str) -> None:
        if self.fail_once and receipt.get("action") == "create_project":
            self.fail_once = False
            raise OSError("injected receipt persistence gap")
        self.delegate.complete_operation(run_id, operation_id, receipt, at=at)


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-adoption-saga-") as directory:
        base = Path(directory)
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(base / "object.db").initialize()
        repository = ObjectDbAdoptionRepository(base / "object.db")
        projects = Projects()
        service = ProjectAdoptionApplication(
            repository, actor_ref=lambda: "principal://founder",
            clock=lambda: "2026-08-26T13:00:00Z",
            project_api=projects,
        )
        cursors = CursorStore(ClientLayout.resolve(base / "client"))
        source_id = sha("source")
        local = cursors.save_candidate(source_id, {"segment": {"head": 10}})
        candidate = local["candidate_digest"]
        started = service.start(
            source_id=source_id, machine_ref="machine://hand-1",
            root_fingerprint=sha("root"), candidate_cursor_digest=candidate,
        )
        staged = service.stage(
            run_id=started["run_id"], candidate_cursor_digest=candidate,
            operations=[
                {"action": "reuse_project", "target_ref": "project://demo",
                 "expected_revision": 1,
                 "reason": "reuse the existing Project", "confidence": "high"},
                {"action": "skip_evidence", "payload": {"reason": "already-done"},
                 "reason": "completed evidence needs no active object", "confidence": "high"},
                {"action": "bind_project", "target_ref": "project://demo",
                 "payload": {"target_id": "claude-code", "expected_state_digest": sha("state")},
                 "reason": "finish through the one local binding chain", "confidence": "high"},
            ],
        )
        plan_digest = staged["plan"]["plan_digest"]
        try:
            service.apply(run_id=started["run_id"], plan_digest=plan_digest)
        except RuntimeError as error:
            assert "retriable" in str(error)
        else:
            raise AssertionError("fault injection did not stop the first apply")
        assert repository.run(started["run_id"], "principal://founder").state == "failed_retriable"
        applied = service.apply(run_id=started["run_id"], plan_digest=plan_digest)
        assert applied["binding_ticket"] == "opaque-ticket" and projects.issued == 1
        persisted = repository.run(started["run_id"], "principal://founder")
        assert "ticket" not in (persisted.binding or {})
        assert "opaque-ticket" not in (base / "object.db").read_bytes().decode("latin-1")
        binding_receipt = {
            "schema": "oc.project-binding.receipt/1", "state": "applied",
            "ticket_id": "pbt_" + "a" * 32,
            "project_ref": "project://demo", "receipt_digest": sha("binding"),
        }
        commit = service.finalize(
            run_id=started["run_id"], binding_ticket=applied["binding_ticket"],
            binding_receipt=binding_receipt,
            candidate_cursor_digest=candidate,
        )
        assert commit["state"] == "finalized"
        assert cursors.read(source_id)["committed_digest"] == "", "server finalize must not mutate Client state"
        advanced = cursors.commit(
            source_id, candidate_digest=candidate, expected_committed_digest="",
            server_receipt=commit,
        )
        assert advanced["committed_digest"] == candidate
        recovered = service.start(
            source_id=source_id, machine_ref="machine://hand-1",
            root_fingerprint=sha("root"), candidate_cursor_digest=candidate,
        )
        assert recovered["server_checkpoint"]["cursor_digest"] == candidate


def check_domain_write_receipt_gap() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-adoption-receipt-gap-") as directory:
        base = Path(directory)
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(base / "object.db").initialize()
        durable = ObjectDbAdoptionRepository(base / "object.db")
        repository = ReceiptGapRepository(durable)
        projects = CreateProjects()
        service = ProjectAdoptionApplication(
            repository, actor_ref=lambda: "principal://founder",
            clock=lambda: "2026-08-26T13:30:00Z",
            project_api=projects,
        )
        candidate = sha("receipt-gap-candidate")
        run = service.start(
            source_id=sha("receipt-gap-source"), machine_ref="machine://hand-1",
            root_fingerprint=sha("receipt-gap-root"),
            candidate_cursor_digest=candidate,
        )
        staged = service.stage(
            run_id=run["run_id"], candidate_cursor_digest=candidate,
            operations=[
                {"action": "create_project", "target_ref": "project://new-domain",
                 "payload": {"slug": "new-domain", "title": "New domain",
                             "description": "Durable responsibility", "types": ["area"]},
                 "reason": "evidence identifies a durable Project", "confidence": "high"},
                {"action": "bind_project", "target_ref": "project://new-domain",
                 "payload": {"target_id": "claude-code", "expected_state_digest": sha("state")},
                 "reason": "bind through the shared local transaction", "confidence": "high"},
            ],
        )
        digest = staged["plan"]["plan_digest"]
        try:
            service.apply(run_id=run["run_id"], plan_digest=digest)
        except RuntimeError as error:
            assert "retriable" in str(error)
        else:
            raise AssertionError("receipt-gap fault did not interrupt apply")
        assert projects.writes == 1 and projects.project is not None
        applied = service.apply(run_id=run["run_id"], plan_digest=digest)
        assert applied["binding_ticket"] == "opaque-ticket"
        assert projects.writes == 1, "started receipt must recover without a duplicate create"
        project_receipt = next(
            durable.receipt(run["run_id"], operation["operation_id"])
            for operation in staged["plan"]["operations"]
            if operation["action"] == "create_project"
        )
        assert project_receipt["outcome"] == "ok"
        assert project_receipt["result"]["deduped"] is True


def main() -> int:
    check()
    check_domain_write_receipt_gap()
    print("project adoption saga: receipt retry and server/client checkpoint order pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
