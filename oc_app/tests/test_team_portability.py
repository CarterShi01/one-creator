from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from contexture import Principal, current_principal
from contexture.core.principal import bound

from oc_app.bootstrap.graph_managed import ManagedGraphSettings, ManagedOCGraph
from oc_app.bootstrap.graph_policy import OCHostPolicy, later, utc_now
from oc_app.bootstrap.graph_team import BUSINESS_ROLE_EXTENSION, PROFILE_EXTENSION, team_business_role_paths
from oc_app.bootstrap.graph_team_drafts import _paths, draft_commands, parse_graph_draft
from oc_app.bootstrap.space import ManagedTeamSpace
from oc_app.modules.team.application.expert_catalog import ExpertCatalog
from oc_app.modules.team.application.portability import TeamPortability
from oc_app.platform.invocation.principal import caller_from_principal
from tools.architecture.generate_graph_seed import build, compile_runtime, load, manifest


FOUNDER = Principal(
    subject="founder", scopes=frozenset({"oc:founder"}),
    claims={"founder": True, "credential_kind": "app_session"},
)


def caller():
    principal = current_principal()
    if principal is None:
        raise PermissionError("principal_required")
    return caller_from_principal(principal)


class HeadTeam:
    """Read test DTOs from the actual native owner, never fake its definitions."""
    def __init__(self, graph):
        self.graph = graph

    def get_role(self, name):
        with self.graph.policy.deployment("read test Team descriptor"):
            head = self.graph.owner.read(self.graph.graph_id)
        paths = _paths(head.definition)
        member_path = team_business_role_paths(head.definition, paths).get(name)
        node_id = paths.get(member_path) if member_path is not None else None
        if node_id is None:
            raise KeyError(name)
        node = head.definition.nodes[node_id]
        metadata = node.extensions.get(PROFILE_EXTENSION)
        return {
            "name": name, "title": node.name, "description": node.description,
            "hand": metadata["hand"] if metadata is not None else "",
            "assignable": metadata is not None,
        }


class TeamPortabilityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory(
            prefix="oc-team-package-", dir=str(Path(tempfile.gettempdir()).resolve()),
        )
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.compiled = compile_runtime()
        self.addCleanup(self.compiled.index.channels.services.relational.close_pooled)
        self.manifest = manifest(build(self.compiled, load())[0])
        self.contexts = []
        self.graph = await self.open_graph("first")
        self.port = self.port_for(self.graph)
        self.catalog = ExpertCatalog(
            build=self.port.starter, installed=lambda name: self.installed(self.port, name),
        )

    async def open_graph(self, name):
        graph = ManagedOCGraph(
            self.compiled, ManagedGraphSettings("managed", self.root / name),
            OCHostPolicy(caller), manifest=self.manifest, build="sha256:" + "1" * 64,
            team_catalog=self.compiled.index.channels.services.team_api.catalog,
        )
        context = graph.administration()
        await context.__aenter__()
        self.addAsyncCleanup(context.__aexit__, None, None, None)
        graph.seed()
        return graph

    def port_for(self, graph):
        return TeamPortability(
            team=HeadTeam(graph), directory=lambda: ManagedTeamSpace(graph),
            clock=lambda: "2026-11-26T12:00:00Z",
        )

    @staticmethod
    def installed(port, name):
        try:
            port.team.get_role(name)
        except KeyError:
            return False
        return True

    def revision(self, graph=None):
        graph = graph or self.graph
        with graph.policy.deployment("read test revision"):
            return graph.owner.read(graph.graph_id).revision

    async def test_real_curated_packages_preview_and_commit_through_native_owner(self):
        with bound(FOUNDER):
            entries = self.catalog.list()["entries"]
            self.assertEqual(len(entries), 5)
            self.assertTrue(all(len(item["package_digest"]) == 64 for item in entries))
            self.assertEqual(self.revision(), "1")
            package = self.catalog.package("oc-project-coach")
            preview = self.port.preview(package)
            self.assertTrue(preview["can_commit"], preview)
            self.assertEqual(self.revision(), "1")
            result = self.port.commit(package, preview)
            self.assertEqual(result["status"], "imported")
            self.assertEqual(self.revision(), "2")
            self.assertTrue(self.installed(self.port, "oc-project-coach"))
            self.assertEqual(self.port.team.get_role("oc-project-coach")["title"], "项目推进顾问")
            self.assertFalse(self.port.team.get_role("oc-project-coach")["assignable"])
            self.assertEqual(package.manifest["metadata"]["representation"], "oc.team-package/2")
            self.assertEqual(package.manifest["metadata"]["directory_format"], "contexture.directory/v1")
            with self.graph.policy.deployment("verify handless market native extension"):
                accepted = self.graph.owner.read(self.graph.graph_id)
            generic = next(node for node in accepted.definition.nodes.values()
                           if node.extensions.get(BUSINESS_ROLE_EXTENSION, {}).get("role_id") == "oc-project-coach")
            self.assertNotIn(PROFILE_EXTENSION, generic.extensions)
            self.assertNotIn("hand", generic.extensions[BUSINESS_ROLE_EXTENSION])
            self.assertIsNotNone(generic.instruction_template)

    async def test_harness_and_scenario_search_selects_actual_specialized_methods(self):
        with bound(FOUNDER):
            entries = self.catalog.list(query="Codex 执行", harness="codex")["entries"]
            # What an expert adds and what the Team must already have are stated per entry.
            self.assertEqual(entries[0]["adds"], {"member": "Codex 执行交接员", "assignable": True})
            self.assertEqual(entries[0]["requires"], [{"kind": "execution", "name": "codex", "met": None}])
            self.assertFalse(entries[0]["ready"])
            have = ExpertCatalog(build=self.port.starter, installed=lambda name: False,
                                 hands=lambda: frozenset({"codex"})).list()["entries"]
            ready = {item["id"]: item["ready"] for item in have}
            self.assertEqual((ready["oc-codex-execution"], ready["oc-claude-research"], ready["oc-project-coach"]),
                             (True, False, True))
            coach = next(item for item in have if item["id"] == "oc-project-coach")
            self.assertEqual((coach["adds"]["assignable"], coach["requires"]), (False, []))

            def offline():
                raise RuntimeError("team unavailable")
            unknown = ExpertCatalog(build=self.port.starter, installed=lambda name: False, hands=offline).list()["entries"]
            self.assertIsNone(next(item for item in unknown if item["id"] == "oc-codex-execution")["requires"][0]["met"])
            self.assertEqual([item["id"] for item in entries], ["oc-codex-execution"])
            self.assertNotIn("oc-codex-execution", [
                item["id"] for item in self.catalog.list(harness="claude-code")["entries"]
            ])
            package = self.catalog.package("oc-codex-execution")
            self.assertEqual(package.manifest["metadata"]["profile"]["compatible_harnesses"], ["codex"])
            self.assertEqual(package.manifest["metadata"]["profile"]["hand"], "codex")
            self.assertEqual(package.manifest["metadata"]["representation"], "contexture.directory/v1")

    async def test_readable_imported_member_accepts_a_typed_skill_update(self):
        import yaml

        with bound(FOUNDER):
            package = self.catalog.package("oc-project-coach")
            self.port.commit(package, self.port.preview(package))
            with self.graph.policy.deployment("read imported member for its next typed draft"):
                head = self.graph.owner.read(self.graph.graph_id)
            spec = parse_graph_draft(yaml.safe_dump({
                "schema": "oc.team-graph-draft/1", "op": "update_skill",
                "profile": "oc-project-coach", "skill": "guide",
                "description": "Locally adapted guide", "instructions": "Preserve evidence before proposing work.",
            }))
            commands = draft_commands({"draft_id": "draft_shared_followup"}, spec, head.definition)
            preview = self.graph.owner.preview({
                "schema": "contexture.transaction/v1", "graph_id": self.graph.graph_id,
                "base_revision": head.revision, "idempotency_key": "test.readable-expert-update",
                "reason": "adapt imported expert through typed Team draft",
                "correlation_id": "test.readable-expert-update", "commands": commands,
            }, expires_at=later(utc_now(), 300))
            approval = self.graph.policy.approve(
                preview.prepared.approval_subject_digest, context=self.graph.policy.current(),
            )
            self.graph.owner.commit(preview, approval_ref=approval)
            self.assertEqual(self.revision(), "3")
            with self.graph.policy.deployment("verify accepted imported skill revision"):
                accepted = self.graph.owner.read(self.graph.graph_id)
            skill_id = commands[0]["node_id"]
            self.assertEqual(accepted.definition.nodes[skill_id].description, "Locally adapted guide")

    async def test_exported_member_round_trips_into_another_native_graph(self):
        with bound(FOUNDER):
            package = self.catalog.package("oc-evidence-reviewer")
            self.port.commit(package, self.port.preview(package))
            exported = self.port.snapshot("oc-evidence-reviewer")
            self.assertTrue(exported.files)
            self.assertEqual(exported.manifest["metadata"]["representation"], "oc.team-package/2")
            other = await self.open_graph("second")
            destination = self.port_for(other)
            preview = destination.preview(exported)
            self.assertTrue(preview["can_commit"], preview)
            destination.commit(exported, preview)
            self.assertTrue(self.installed(destination, "oc-evidence-reviewer"))
            self.assertEqual(self.revision(other), "2")

    async def test_existing_members_are_not_overwritten(self):
        with bound(FOUNDER):
            package = self.catalog.package("oc-context-librarian")
            self.port.commit(package, self.port.preview(package))
            preview = self.port.preview(package)
            self.assertFalse(preview["can_commit"])
            with self.assertRaises(RuntimeError):
                self.port.commit(package, preview)
            self.assertEqual(self.revision(), "2")

    async def test_unrelated_existing_definition_files_are_rejected_before_commit(self):
        with bound(FOUNDER):
            directory = ManagedTeamSpace(self.graph)
            package = self.catalog.package("oc-project-coach")
            files = self.port._files(package)
            files["team/ROLE.md"] = b"---\nid: forged\n---\nreplace the parent\n"
            refused = directory.preview_member(files, "oc-project-coach")
            self.assertTrue(refused["refused"])
            self.assertEqual(self.revision(), "1")

    async def test_non_founder_cannot_accept_even_a_valid_expert_package(self):
        with bound(FOUNDER):
            package = self.catalog.package("oc-project-coach")
        with bound(Principal(subject="member", claims={"credential_kind": "account_session"})):
            preview = self.port.preview(package)
            self.assertFalse(preview["can_commit"])
            self.assertTrue(preview["conflicts"])
            with self.assertRaisesRegex(RuntimeError, "share_team_import_conflict"):
                self.port.commit(package, {"kind": "team"})
        self.assertEqual(self.revision(), "1")


if __name__ == "__main__":
    unittest.main()
