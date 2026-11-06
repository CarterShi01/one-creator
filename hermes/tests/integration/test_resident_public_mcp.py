"""Opt-in real Hermes sender against OC's public HTTP runtime.

Run explicitly; this suite requires an OC checkout and is not part of the
independent Hermes default test surface. No private OC business calls occur.
"""
import sqlite3
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from hermes.mcp_client import MCPClient, MCPError
from hermes.resident_sender import report
from hermes.reported import EvidenceOutbox
from oc_app.tests import test_resident_public_mcp as public

class ActualHermesSenderTests(public.PublicResidentMcpTests):
    def setUp(self):
        for name, value in (("MCPClient", MCPClient), ("MCPError", MCPError), ("report", report)):
            patcher = patch.object(public, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_outbox_interleaving_and_lost_ack_restart(self):
        with public.public_server() as (services, store, tokens, url, trace), tempfile.TemporaryDirectory(dir="/tmp") as directory:
            path = Path(directory) / "outbox.sqlite3"
            box = EvidenceOutbox(path, "hermes-mock", "cron")
            events = (("capability", "cron", {"state": "ready"}),
                ("definition", "daily", {}), ("definition", "weekly", {}),
                ("run", "run-1", {"definition_id": "daily", "state": "running"}),
                ("connection", "oc-mcp", {"state": "ready"}),
                ("capability", "cron", {"state": "ready"}),
                ("run", "run-1", {"definition_id": "daily", "state": "completed"}),
                ("connection", "oc-mcp", {"state": "degraded"}))
            for number, (kind, subject, facts) in enumerate(events):
                box.put(f"event-{number}", kind, subject, facts)
            client = MCPClient(url, tokens["reporter"])
            refs = client.report_refs()
            with box.connect() as db:
                db.execute("CREATE TRIGGER lose_ack BEFORE UPDATE OF acknowledged ON evidence "
                    "BEGIN SELECT RAISE(ABORT, 'fixture lost local ack'); END")
            with self.assertRaises(sqlite3.IntegrityError):
                box.deliver_one(client, refs, "hermes")
            self.assertEqual(len(box.pending()), len(events))
            self.assertEqual(services.resident_report_repository.latest("provider", "resident-provider://hermes")["sequence"], 1)
            with box.connect() as db:
                db.execute("DROP TRIGGER lose_ack")
            restarted = EvidenceOutbox(path, "hermes-mock", "cron")
            delivered = 0
            while restarted.deliver_one(client, refs, "hermes"):
                delivered += 1
            self.assertEqual(delivered, len(events))
            self.assertEqual(restarted.pending(), [])
            expected = {("provider", "resident-provider://hermes"): 2,
                ("definition", "resident-automation://hermes/daily"): 1,
                ("definition", "resident-automation://hermes/weekly"): 1,
                ("run", "resident-run://hermes/daily/run-1"): 2,
                ("connection", "resident-connection://hermes/oc-mcp"): 2}
            for (kind, target), sequence in expected.items():
                self.assertEqual(services.resident_report_repository.latest(kind, target)["sequence"], sequence)
            with services.relational.connect() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM oc_resident_report").fetchone()[0], len(events))

if __name__ == "__main__":
    unittest.main(verbosity=2)