"""Real OC application + SQL ledger contracts; never imported by mock runtime."""
import asyncio
import json
import multiprocessing
from pathlib import Path
import tempfile
import unittest

from hermes.reported import EvidenceOutbox
from hermes.mcp_client import MCPError

REFS = {kind: kind for kind in ("capability", "connection", "definition", "run")}
METHODS = {"capability": "report_provider_observation", "connection": "report_connection_observation",
           "definition": "report_automation_definition", "run": "report_run_transition"}


def receiver(path):
    from oc_app.bootstrap.storage import storage_runtime
    from oc_app.modules.resident.adapters import ReportedResidentProvider, SqlResidentReportRepository
    from oc_app.modules.resident.application import ResidentApplication, ResidentProviderRegistration
    runtime = storage_runtime(Path(path))
    runtime.initialize()
    repo = SqlResidentReportRepository(factory=runtime.relational)
    provider = ReportedResidentProvider("hermes-test", "Hermes test", repo,
                                       declared_offers=("native.cron",))
    repo.bind(provider.provider_ref, "reporter", "2026-11-05T00:00:00Z")
    app = ResidentApplication((ResidentProviderRegistration(
        descriptor=provider, automations=provider, connections=provider),),
        reports=repo, reporter=lambda: "reporter", clock=lambda: "2026-11-05T00:00:00Z")
    return app, repo


class RealClient:
    def __init__(self, path, *, lose=False, wrong=False):
        self.app, self.repo = receiver(path)
        self.calls, self.lose, self.wrong = [], lose, wrong

    def invoke(self, ref, arguments):
        self.calls.append((ref, json.loads(json.dumps(arguments))))
        result = asyncio.run(getattr(self.app, METHODS[ref])(**arguments))
        if self.lose:
            self.lose = False
            raise MCPError("lost acknowledgement after real SQL commit")
        if self.wrong:
            result["receipt"]["sequence"] += 1
        return {"structuredContent": result}


def deliver_process(outbox, database, gate, results):
    try:
        client = RealClient(database)
        box = EvidenceOutbox(Path(outbox), "hermes", "cron")
        gate.wait(30)
        while box.deliver_one(client, REFS, "hermes-test"):
            pass
        results.put((True, client.calls))
    except Exception as error:
        results.put((False, repr(error)))


class DeliveryTests(unittest.TestCase):
    def test_real_contexture_discover_open_shapes(self):
        import os
        from unittest.mock import patch
        from contexture.core.model.system_api import SystemAPI
        from contexture.server.application import compile_application
        from contexture import Contexture
        from oc_app.capabilities.resident import ResidentRole
        from hermes.mcp_client import MCPClient

        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,
                {"OC_STORAGE_ROOT": folder, "OC_AUTHORIZATION_ENFORCED": "0"}):
            from oc_app.bootstrap.storage import storage_runtime
            storage_runtime().initialize()
            api = SystemAPI(compile_application(Contexture(
                name="resident-contract", roots=(ResidentRole,))).disclosure)
            class ActualDisclosure(MCPClient):
                def __init__(self):
                    pass
                def call(self, name, args):
                    value = asyncio.run(api.discover() if name == "contexture_discover"
                                        else api.open(args["ref"]))
                    return {"structuredContent": value}
            refs = ActualDisclosure().report_refs()
            self.assertEqual(refs, {
                "capability": "resident/providers/report-observation",
                "connection": "resident/connections/report-observation",
                "definition": "resident/automations/definitions/report",
                "run": "resident/automations/runs/report"})

    def populate(self, box):
        box.put("provider", "capability", "cron", {"state": "ready"})
        box.put("connection", "connection", "oc-mcp", {"state": "connected"})
        for job in ("job-a", "job-b", "job-c"):
            box.put(job, "definition", job, {"enabled": True})
            for run in ("run-a", "run-b"):
                for state in ("running", "completed"):
                    box.put(job + run + state, "run", run,
                            {"definition_id": job, "status": state})

    def test_mixed_queue_real_sql_and_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            box = EvidenceOutbox(path / "queue.db", "hermes", "cron")
            self.populate(box)
            client = RealClient(path / "oc.db")
            while EvidenceOutbox(box.path, "hermes", "cron").deliver_one(client, REFS, "hermes-test"):
                pass
            self.assertEqual(len(client.calls), 17)
            with box.connect() as db:
                rows = db.execute("SELECT kind,target_ref,wire_sequence FROM wire_reports ORDER BY evidence_sequence").fetchall()
            grouped = {}
            for kind, target, number in rows:
                grouped.setdefault((kind, target), []).append(number)
                self.assertEqual(client.repo.latest(kind, target)["sequence"], 2 if kind == "run" else 1)
            self.assertTrue(all(numbers == ([1, 2] if kind == "run" else [1])
                                for (kind, _), numbers in grouped.items()))
            self.assertEqual(box.pending(), [])

    def test_lost_and_wrong_ack_keep_identical_wire_arguments(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            box = EvidenceOutbox(path / "queue.db", "hermes", "cron")
            self.populate(box)
            client = RealClient(path / "oc.db")
            for _ in range(4):
                self.assertTrue(box.deliver_one(client, REFS, "hermes-test"))
            client.calls.clear()
            client.lose = True
            with self.assertRaises(MCPError):
                box.deliver_one(client, REFS, "hermes-test")
            client.wrong = True
            with self.assertRaises(ValueError):
                EvidenceOutbox(box.path, "hermes", "cron").deliver_one(client, REFS, "hermes-test")
            client.wrong = False
            self.assertTrue(EvidenceOutbox(box.path, "hermes", "cron").deliver_one(client, REFS, "hermes-test"))
            self.assertEqual(client.calls, [client.calls[0]] * 3)
            self.assertEqual(client.calls[0][1]["sequence"], 2)
            self.assertEqual(len(box.pending()), 12)

    def test_two_processes_deliver_each_row_once(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            box = EvidenceOutbox(path / "queue.db", "hermes", "cron")
            self.populate(box)
            receiver(path / "oc.db")
            ctx = multiprocessing.get_context("spawn")
            gate, results = ctx.Event(), ctx.Queue()
            workers = [ctx.Process(target=deliver_process, args=(str(box.path), str(path / "oc.db"), gate, results)) for _ in range(2)]
            try:
                for worker in workers:
                    worker.start()
                gate.set()
                values = [results.get(timeout=120) for _ in workers]
                self.assertTrue(all(ok for ok, _ in values), values)
                calls = [call for _, batch in values for call in batch]
                self.assertEqual(len(calls), 17)
                self.assertEqual(len({args["idempotency_key"] for _, args in calls}), 17)
                self.assertEqual(box.pending(), [])
            finally:
                for worker in workers:
                    worker.join(10)
                    if worker.is_alive():
                        worker.terminate()
                        worker.join()