"""Native codec/version-gate tests without a journal outside the source tree."""

from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest

from contexture.core.graph.directory import overlay_directory
from contexture.core.graph.errors import GraphError
from contexture.core.graph.events import RevisionState
from contexture.core.graph.model import GraphDefinition

from oc_app.bootstrap.graph_team import BUSINESS_ROLE_EXTENSION, PROFILE_EXTENSION, CatalogEvidence, TeamGraphProjection
from oc_app.bootstrap.space import ManagedTeamSpace
from oc_app.modules.team.application.expert_catalog import ExpertCatalog
from oc_app.modules.team.application.portability import TeamPortability
from oc_app.tests.test_graph_native import GENERATION_TWO
from oc_app.tests.test_team_methods import method_fixture


class TeamMethodPortabilityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        _, self.provider, self.projection, self.catalog, self.evidence, _, self.team = method_fixture()
        self.head = RevisionState(self.projection.plan.definition, self.projection.revision)
        self.graph = SimpleNamespace(
            graph_id=self.head.definition.graph_id,
            owner=SimpleNamespace(read=lambda graph_id, revision=None: self.head),
            policy=SimpleNamespace(deployment=lambda reason: nullcontext(),
                                   principal_context=lambda: self.evidence.value.context),
            bridge=SimpleNamespace(team_catalog=self.catalog),
        )
        self.directory = ManagedTeamSpace(self.graph)
        self.port = TeamPortability(team=self.team, directory=lambda: self.directory,
                                    clock=lambda: "2026-11-27T00:00:00Z")
        self.experts = ExpertCatalog(build=self.port.starter, installed=lambda name: False)

    def scope(self):
        current = lambda: CatalogEvidence(self.evidence.value.context, self.evidence.value.selection)
        return self.catalog.bind(self.projection, evidence=current(), current=current)

    async def test_generic_market_package_is_handless_typed_native_directory(self):
        package = self.experts.package("oc-project-coach")
        metadata = package.manifest["metadata"]
        self.assertEqual(metadata["representation"], "oc.team-package/2")
        self.assertEqual(metadata["directory_format"], "contexture.directory/v1")
        self.assertFalse(metadata["profile"]["assignable"])
        overlaid = overlay_directory(self.head.definition, self.port._files(package))
        plan = self.provider.compile(RevisionState(overlaid.candidate, "3"))
        projected = TeamGraphProjection.build(plan, revision="3", generation_uuid=GENERATION_TWO,
                                              hands=self.catalog.hand_types)
        generic = next(role for role in projected.roles if role.name == "oc-project-coach")
        self.assertEqual(generic.origin, "market")
        node = plan.definition.nodes[generic.graph_version.node_id]
        self.assertNotIn(PROFILE_EXTENSION, node.extensions)
        self.assertNotIn("hand", node.extensions[BUSINESS_ROLE_EXTENSION])
        self.assertIsNotNone(node.instruction_template)
        self.assertTrue(all(plan.definition.nodes[identity].instruction_template is not None
                            for identity in generic.graph_version.skill_node_ids))
        self.assertNotIn("oc-project-coach", [profile.name for profile in projected.profiles])

    async def test_specialized_market_packages_keep_legacy_profile_contract(self):
        package = self.experts.package("oc-codex-execution")
        self.assertEqual(package.manifest["metadata"]["representation"], "contexture.directory/v1")
        overlaid = overlay_directory(self.head.definition, self.port._files(package))
        profile = next(node for node in overlaid.candidate.nodes.values()
                       if node.extensions.get(PROFILE_EXTENSION, {}).get("profile_id") == "oc-codex-execution")
        self.assertEqual(profile.extensions[PROFILE_EXTENSION]["hand"], "codex")
        self.assertEqual(tuple(profile.extensions[PROFILE_EXTENSION]["compatible_harnesses"]), ("codex",))

    async def test_selected_business_role_export_preserves_owner_gate_and_native_metadata(self):
        with self.scope():
            package = self.port.snapshot("research")
        self.assertEqual(package.manifest["metadata"]["representation"], "oc.team-package/2")
        self.assertFalse(package.manifest["metadata"]["profile"]["assignable"])
        self.assertEqual(package.manifest["metadata"]["profile"]["name"], "research")
        files = self.port._files(package)
        self.assertTrue(any("研究做法" in path for path in files))
        same = overlay_directory(self.head.definition, files)
        self.assertFalse(same.changed)

    async def test_selected_export_uses_the_authorized_revision_not_a_newer_owner_head(self):
        calls = []

        def historical(graph_id, revision=None):
            calls.append(revision)
            if revision != self.projection.revision:
                raise AssertionError("export silently switched to the latest owner head")
            return self.head

        self.graph.owner.read = historical
        with self.scope():
            package = self.port.snapshot("research")
        self.assertEqual(calls, ["2"])
        self.assertEqual(package.manifest["source"]["revision"], "2")
        changed = self.head.definition.as_json()
        next(node for node in changed["nodes"] if node["node_id"] == "business-id")["description"] = "Newer body"
        self.graph.owner.read = lambda graph_id, revision=None: RevisionState(GraphDefinition.from_json(changed), "3")
        with self.scope(), self.assertRaisesRegex(ValueError, "share_team_graph_version_mismatch"):
            self.port.snapshot("research")

        def unavailable(graph_id, revision=None):
            raise GraphError("history_unavailable", "No retained source version")

        self.graph.owner.read = unavailable
        with self.scope(), self.assertRaises(GraphError) as failure:
            self.port.snapshot("research")
        self.assertEqual(failure.exception.code, "history_unavailable")

    async def test_new_owner_representation_requires_explicit_native_directory_format(self):
        package = self.experts.package("oc-context-librarian")
        manifest = {**package.manifest, "metadata": {
            **package.manifest["metadata"], "directory_format": "unsupported",
        }}
        with self.assertRaisesRegex(ValueError, "share_native_team_package_required"):
            self.port._files(SimpleNamespace(manifest=manifest, files=package.files))

    async def test_new_business_extensions_cannot_be_smuggled_under_the_old_owner_marker(self):
        package = self.experts.package("oc-project-coach")
        refused = self.directory.preview_member(
            self.port._files(package), "oc-project-coach", allow_business_roles=False,
        )
        self.assertIn("share_team_owner_version_required", refused["refused"][0]["reason"])

    async def test_unknown_profile_hand_is_rejected_before_native_commit(self):
        package = self.experts.package("oc-codex-execution")
        refused = self.directory.preview_member(self.port._files(package), "oc-codex-execution")
        self.assertIn("share_team_profile_hand_unsupported", refused["refused"][0]["reason"])

    @unittest.skipUnless((Path(".git").exists()), "baseline receiver source requires the Git worktree")
    async def test_real_baseline_receiver_process_rejects_new_owner_contract(self):
        baseline = subprocess.run(
            ["git", "--no-pager", "show",
             "ef4ab80c858201f0f814ce6586aa14e48981d377:oc_app/modules/team/application/portability.py"],
            check=True, capture_output=True, text=True, encoding="utf-8",
        ).stdout
        package = self.experts.package("oc-project-coach")
        code = (
            "import json,sys,types\n"
            "request=json.load(sys.stdin)\n"
            "module=types.ModuleType('baseline_team_portability')\n"
            "module.__package__='oc_app.modules.team.application'\n"
            "exec(compile(request['source'],'baseline_team_portability.py','exec'),module.__dict__)\n"
            "package=types.SimpleNamespace(manifest=request['manifest'],files={})\n"
            "try:\n"
            " module.TeamPortability._files(package)\n"
            "except ValueError as error:\n"
            " print(str(error))\n"
            "else:\n"
            " sys.exit('old receiver accepted the incompatible owner contract')\n"
        )
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", "-c", code],
            input=json.dumps({"source": baseline, "manifest": package.manifest}, ensure_ascii=False),
            capture_output=True, text=True, encoding="utf-8", env=os.environ.copy(), check=True,
        )
        self.assertIn("share_native_team_package_required", result.stdout)


if __name__ == "__main__":
    unittest.main()
