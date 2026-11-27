"""Opt-in real native Team -> signed Node center -> another native Team."""

from pathlib import Path
import tempfile
import unittest

from contexture.core.principal import bound

from oc_app.bootstrap.graph_managed import ManagedGraphSettings, ManagedOCGraph
from oc_app.bootstrap.graph_policy import OCHostPolicy
from oc_app.bootstrap.space import ManagedTeamSpace
from oc_app.modules.team.application.expert_catalog import ExpertCatalog
from oc_app.modules.team.application.portability import TeamPortability
from oc_app.modules.account.domain.sharing import utc_now
from oc_app.tests.test_sharing_center_integration import ENABLED, SharingCenterFixture
from oc_app.tests.test_team_portability import FOUNDER, HeadTeam, caller
from tools.architecture.generate_graph_seed import compile_runtime


@unittest.skipUnless(ENABLED, "Set OC_SHARING_CENTER_INTEGRATION=1 after building official/identity.")
class TeamSharingCenterIntegrationTests(SharingCenterFixture, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.native_temp = tempfile.TemporaryDirectory(
            prefix="oc-team-center-", dir=str(Path(tempfile.gettempdir()).resolve()),
        )
        self.addCleanup(self.native_temp.cleanup)
        root = Path(self.native_temp.name).resolve()
        self.compiled = compile_runtime()
        self.addCleanup(self.compiled.index.channels.services.relational.close_pooled)
        self.graphs = {}
        self.ports = {}
        for name in ("sender", "recipient"):
            graph = ManagedOCGraph(
                self.compiled, ManagedGraphSettings("managed", root / name), OCHostPolicy(caller),
                build="sha256:" + "5" * 64,
                team_catalog=self.compiled.index.channels.services.team_api.catalog,
            )
            context = graph.administration()
            await context.__aenter__()
            self.addAsyncCleanup(context.__aexit__, None, None, None)
            graph.seed()
            port = TeamPortability(
                team=HeadTeam(graph), directory=lambda value=graph: ManagedTeamSpace(value), clock=utc_now,
            )
            self.graphs[name] = graph
            self.ports[name] = port
            self.services[name].team = port

    async def test_native_member_survives_private_draft_review_signed_cloud_and_recipient_acceptance(self):
        with bound(FOUNDER):
            source = self.ports["sender"]
            catalog = ExpertCatalog(build=source.starter, installed=lambda name: False)
            initial = catalog.package("oc-project-coach")
            source.commit(initial, source.preview(initial))
            before = self.center_snapshot()
            draft = self.services["sender"].create_draft(
                "team/oc-project-coach", recipients=[self.connection["recipient"]["account_id"]],
                subject="Native Team methods for a friend",
            )["draft"]
            self.assertEqual(self.center_snapshot(), before)
            self.assertEqual(draft["source_kind"], "team")
            self.assertTrue(any("ROLE.md" in row["path"] for row in draft["attachments"][0]["files"]))
            sent = self.send(draft)
            share_id = sent["draft"]["share_id"]
            official = self.clients["recipient"].request(
                "GET", "/api/sharing/preview", query={"share_id": share_id},
            )
            self.assertEqual(official["preview"]["kind"], "team")
            self.assertEqual(official["item"]["share_url"], self.connection["origin"] + "/share/" + share_id)
            self.assertTrue(any("ROLE.md" in row["path"] for row in official["preview"]["files"]))
            inbox = self.services["recipient"].mailbox("inbox")
            self.assertIn(share_id, [item["id"] for item in inbox["items"]])
            preview = self.services["recipient"].import_preview(share_id)["preview"]
            self.assertEqual(preview["kind"], "team")
            self.assertTrue(preview["can_commit"], preview)
            result = self.services["recipient"].import_commit(preview["id"], preview["digest"])["result"]
            self.assertEqual(result["status"], "imported")
            received = self.ports["recipient"].team.get_role("oc-project-coach")
            self.assertEqual(received["title"], "\u9879\u76ee\u63a8\u8fdb\u987e\u95ee")
            exported = self.ports["recipient"].snapshot("oc-project-coach")
            self.assertTrue(any(b"make a Project actionable" in data for data in exported.files.values()))
            resumed = self.services["recipient"].import_preview(share_id)["preview"]
            self.assertEqual(resumed["id"], preview["id"])
            self.assertFalse(resumed["can_commit"])
            with self.graphs["recipient"].policy.deployment("verify no duplicate native acceptance"):
                self.assertEqual(self.graphs["recipient"].owner.read(self.graphs["recipient"].graph_id).revision, "2")


if __name__ == "__main__":
    unittest.main()
