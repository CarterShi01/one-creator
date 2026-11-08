"""Recover the existing owner workflow, never a parallel reconciliation saga."""

import tempfile
import unittest
from pathlib import Path

from oc_app.tests.check_reconciliation_contract import Projects, Schedules, application


class LostProcessAfterWrite(Projects):
    def __init__(self):
        super().__init__()
        self.fail_once = True
        self.writes = 0

    def write_resource(self, subject_ref, *, ref, body, **command):
        self.writes += 1
        result = super().write_resource(subject_ref, ref=ref, body=body, **command)
        if self.fail_once:
            self.fail_once = False
            raise SystemExit("fixture process terminated after owner commit")
        return result


class LostScheduleAfterWrite(Schedules):
    def __init__(self):
        super().__init__()
        self.fail_once = True
        self.lookup_allowed = True

    async def create_schedule(self, **command):
        result = await super().create_schedule(**command)
        self.jobs[-1] = result["job"]
        if self.fail_once:
            self.fail_once = False
            raise SystemExit("fixture process terminated after Schedule commit")
        return result

    async def list_schedules(self):
        if not self.lookup_allowed:
            return {"ok": False, "error": "unavailable"}
        return {"ok": True, "jobs": self.jobs}


class ReconciliationApplyingRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_unknown_schedule_receipt_does_not_create_duplicate_on_failed_lookup(self):
        with tempfile.TemporaryDirectory(prefix="oc-reconcile-schedule-", dir="/tmp") as directory:
            _runtime, _projects, service = application(Path(directory) / "oc.db")
            owner = LostScheduleAfterWrite()
            service.schedule_api = owner
            preview = service.request(
                selector={"kind": "session", "session_ref": "session-1"},
                target_policy={"schedule_candidate": {
                    "prompt": "Review the authorized source", "schedule": "0 12 * * *",
                    "name": "Reviewed fixture schedule",
                }},
                idempotency_key="schedule-unknown",
            )
            with self.assertRaises(SystemExit):
                await service.decide(run_ref=preview["run_ref"], plan_digest=preview["plan_digest"],
                                     decision="approve_exact")
            self.assertEqual(len(owner.jobs), 1)
            self.assertEqual(service.get(preview["run_ref"])["state"], "applying")
            owner.lookup_allowed = False
            with self.assertRaisesRegex(RuntimeError, "owner_receipt_unknown"):
                await service.resume(preview["run_ref"], preview["plan_digest"])
            self.assertEqual(len(owner.jobs), 1)
            owner.lookup_allowed = True
            restored = await service.resume(preview["run_ref"], preview["plan_digest"])
            self.assertEqual(restored["state"], "finalized")
            self.assertEqual(len(owner.jobs), 1)
    async def test_persisted_applying_run_resumes_exact_owner_receipt_without_duplicate_content(self):
        with tempfile.TemporaryDirectory(prefix="oc-reconcile-applying-", dir="/tmp") as directory:
            database = Path(directory) / "oc.db"
            _runtime, _projects, service = application(database)
            owner = LostProcessAfterWrite()
            service.project_api = owner
            preview = service.request(
                selector={"kind": "session", "session_ref": "session-1"},
                target_policy={"project_ref": "project://one-creator"},
                idempotency_key="applying-recovery",
            )
            with self.assertRaises(SystemExit):
                await service.decide(run_ref=preview["run_ref"], plan_digest=preview["plan_digest"],
                                     decision="approve_exact")
            interrupted = service.get(preview["run_ref"])
            self.assertEqual(interrupted["state"], "applying")
            self.assertEqual(owner.writes, 1)
            owner_ref = service.actor_ref()
            self.assertIsNone(service.repository.coverage(owner_ref, interrupted["source_summary"][0]["source_ref"]))
            _runtime, _projects, reopened = application(database)
            reopened.project_api = owner
            restored = await reopened.resume(preview["run_ref"], preview["plan_digest"])
            self.assertEqual(restored["state"], "finalized")
            self.assertEqual(owner.writes, 1)
            self.assertEqual(len(owner.resources), 1)
            self.assertTrue(restored["receipts"][0]["result"]["deduped"])
            source = restored["source_summary"][0]["source_ref"]
            self.assertIsNotNone(reopened.repository.coverage(owner_ref, source))

    async def test_wrong_resume_digest_does_not_advance_coverage_or_call_owner(self):
        with tempfile.TemporaryDirectory(prefix="oc-reconcile-digest-", dir="/tmp") as directory:
            _runtime, _projects, service = application(Path(directory) / "oc.db")
            owner = LostProcessAfterWrite()
            service.project_api = owner
            preview = service.request(
                selector={"kind": "session", "session_ref": "session-1"},
                target_policy={"project_ref": "project://one-creator"},
                idempotency_key="wrong-digest",
            )
            with self.assertRaises(SystemExit):
                await service.decide(run_ref=preview["run_ref"], plan_digest=preview["plan_digest"],
                                     decision="approve_exact")
            with self.assertRaisesRegex(ValueError, "digest"):
                await service.resume(preview["run_ref"], "0" * 64)
            self.assertEqual(owner.writes, 1)
            self.assertEqual(service.get(preview["run_ref"])["state"], "applying")

    async def test_success_receipt_for_another_plan_is_not_accepted(self):
        with tempfile.TemporaryDirectory(prefix="oc-reconcile-receipt-", dir="/tmp") as directory:
            _runtime, _projects, service = application(Path(directory) / "oc.db")
            owner = LostProcessAfterWrite()
            service.project_api = owner
            preview = service.request(
                selector={"kind": "session", "session_ref": "session-1"},
                target_policy={"project_ref": "project://one-creator"},
                idempotency_key="wrong-receipt",
            )
            plan = service.repository.plan(preview["run_ref"], preview["plan_digest"])
            operation = plan.operations[0]
            wrong = {"operation_id": operation.operation_id, "action": operation.action,
                     "outcome": "ok", "plan_digest": "0" * 64, "result": {"deduped": True}}
            service.repository.begin_operation(preview["run_ref"], operation.operation_id, wrong,
                                               at=service.clock())
            with self.assertRaisesRegex(RuntimeError, "another plan"):
                await service.decide(run_ref=preview["run_ref"], plan_digest=preview["plan_digest"],
                                     decision="approve_exact")
            self.assertEqual(owner.writes, 0)
            self.assertEqual(service.get(preview["run_ref"])["state"], "failed_retriable")
