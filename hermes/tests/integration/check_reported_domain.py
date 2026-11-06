"""Native metadata projects through OC's four public report contracts only."""
import unittest

from hermes.resident_sender import report
from oc_app.tests.test_resident_public_mcp import NOW, MCPClient, public_server


class ReportedDomainTests(unittest.TestCase):
    def test_native_terminal_mapping_and_projection_without_private_plugins(self):
        with public_server() as (services, store, tokens, url, trace):
            client = MCPClient(url, tokens["reporter"])
            refs = client.report_refs()
            events = (("capability", "cron", {"state": "reachable"}),
                ("definition", "daily", {"enabled": True}),
                ("run", "run-1", {"definition_id": "daily", "state": "completed"}),
                ("connection", "oc-mcp", {"state": "reachable"}))
            for kind, subject, facts in events:
                row = dict(kind=kind, subject=subject, facts=facts, sequence=1,
                    instance="cron", observed_at=NOW, digest="a" * 64, event_id=kind)
                args, stored_kind, target, digest = report(row, "hermes")
                receipt = client.content(client.invoke(refs[kind], args))["receipt"]
                self.assertEqual(receipt, dict(kind=stored_kind, target_ref=target,
                    sequence=1, payload_digest=digest))
                stored = services.resident_report_repository.latest(stored_kind, target)
                self.assertEqual(stored["reporter_principal_id"], "reporter")
                if kind == "run":
                    self.assertNotIn("instruction", stored["payload"])
            run = services.resident_report_repository.latest("run", "resident-run://hermes/daily/run-1")
            self.assertEqual(run["state"], "succeeded")
            self.assertEqual(run["payload"]["result_refs"], [])
            self.assertFalse(run["payload"]["output_available"])


if __name__ == "__main__":
    unittest.main(verbosity=2)