"""Method-first Team projections use the actual native plan and authorization."""

from dataclasses import replace
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import yaml
from contexture.core.graph.errors import GraphError
from contexture.core.graph.events import RevisionState
from contexture.core.graph.model import GraphDefinition
from contexture.core.graph.policy import VerifiedApproval
from contexture.core.graph.references import format_reference
from contexture.core.graph.transactions import admit_transition, prepare, preview

from oc_app.bootstrap.graph_native import NativeGraphProvider
from oc_app.bootstrap.graph_team import BUSINESS_ROLE_EXTENSION, CatalogEvidence, TeamGraphProjection
from oc_app.bootstrap.graph_team_drafts import DraftProposalSources, draft_commands, parse_graph_draft
from oc_app.modules.team.application.service import TeamActor
from oc_app.tests.test_graph_native import GENERATION_ONE, GENERATION_TWO
from oc_app.tests.test_graph_team import fixture


def method_fixture():
    compiled, bridge, original, catalog, evidence, host, team = fixture(team_root=True)
    value = original.plan.definition.as_json()
    root = next(node for node in value["nodes"] if node["node_id"] == "team-id")
    root["members"]["children"].append("business-id")
    root["members"]["skills"].append("management-id")
    value["nodes"].extend([
        {
            "node_id": "business-id", "kind": "role", "name": "研究做法", "description": "Reusable research",
            "mutable": True, "instruction_template": {"parts": [{"kind": "Text", "text": "查证🙂"}]},
            "members": {"skills": ["method-id"]},
            "extensions": {BUSINESS_ROLE_EXTENSION: {
                "schema": "oc.business-role-metadata/v1", "role_id": "research",
                "project": "*", "tags": ["evidence"], "compatible_harnesses": [], "origin": "captured",
            }},
        },
        {
            "node_id": "method-id", "kind": "skill", "name": "check-sources",
            "description": "Check independent evidence",
            "instruction_template": {"parts": [{"kind": "Text", "text": "Open the exact cited sources."}]},
        },
        {
            "node_id": "management-id", "kind": "skill", "name": "manage-team", "description": "Management only",
            "instruction_template": {"parts": [{"kind": "Text", "text": "Not a business method."}]},
        },
    ])
    provider = NativeGraphProvider(graph_id=original.plan.definition.graph_id, bridge=bridge)
    plan = provider.compile(RevisionState(GraphDefinition.from_json(value), "2"))
    projection = TeamGraphProjection.build(plan, revision="2", generation_uuid=GENERATION_TWO,
                                           hands=catalog.hand_types)
    evidence.value = replace(evidence.value, selection=frozenset(plan.index.preorder))
    return compiled, provider, projection, catalog, evidence, host, team


class TeamMethodTests(unittest.IsolatedAsyncioTestCase):
    async def test_native_business_roles_preserve_profiles_and_never_allocate_generic_roles(self):
        _, _, projection, catalog, evidence, _, team = method_fixture()
        current = lambda: CatalogEvidence(evidence.value.context, evidence.value.selection)
        with catalog.bind(projection, evidence=current(), current=current):
            self.assertEqual([row.name for row in team.profile_descriptors()], ["worker"])
            self.assertEqual({row.name for row in team.business_role_descriptors()}, {"worker", "research"})
            self.assertEqual({row.name for row in projection.business_roles}, {"worker", "research"})
            self.assertEqual(team.list_roster()["count"], 2)
            generic = team.get_role("research")
            self.assertFalse(generic["assignable"])
            self.assertEqual(generic["hand"], "")
            self.assertTrue(team.get_role("worker")["assignable"])
            self.assertTrue(team.resolve_project_types(["research", "worker"])["complete"])
            self.assertFalse(team.resolve_project_types(["research"])["required_roles"][0]["assignable"])
            with self.assertRaisesRegex(ValueError, "not a declared Team Profile"):
                team.resolve_assignment(None, "research")

    async def test_authorized_index_has_versions_and_origin_but_no_bodies_or_management(self):
        _, _, projection, catalog, evidence, _, team = method_fixture()
        current = lambda: CatalogEvidence(evidence.value.context, evidence.value.selection)
        with catalog.bind(projection, evidence=current(), current=current):
            with patch.object(TeamGraphProjection, "program", side_effect=AssertionError("eager body")):
                methods = team.context_candidates(limit=32)
            self.assertEqual({row["kind"] for row in methods["candidates"]}, {"role", "skill"})
            self.assertFalse(methods["truncated"])
            self.assertNotIn("manage-team", [row["name"] for row in methods["candidates"]])
            self.assertTrue(all(row["graph_version"]["reference"] == row["ref"]
                                and row["origin"] and "content" not in row for row in methods["candidates"]))
            self.assertEqual(team.list_methods(query="research evidence")["count"], 1)
            self.assertTrue(team.context_candidates(limit=1)["truncated"])
            with self.assertRaises(ValueError):
                team.context_candidates(limit=0)

    async def test_exact_on_demand_reads_are_utf8_bounded_and_never_silently_latest(self):
        _, _, projection, catalog, evidence, _, team = method_fixture()
        current = lambda: CatalogEvidence(evidence.value.context, evidence.value.selection)
        with catalog.bind(projection, evidence=current(), current=current):
            role = next(row for row in team.context_candidates()["candidates"] if row["name"] == "研究做法")
            self.assertEqual(team.read_method(role["ref"], graph_version=role["graph_version"])["content"], "查证🙂")
            self.assertTrue(team.read_method(role["ref"])["text_only"])
            worker = next(row for row in team.context_candidates()["candidates"] if row["name"] == "worker")
            self.assertFalse(team.read_method(worker["ref"])["text_only"])
            short = team.read_method(role["ref"], byte_budget=4)
            self.assertEqual((short["content"], short["bytes"], short["total_bytes"], short["truncated"]),
                             ("查", 3, 10, True))
            zero = team.read_method(role["ref"], byte_budget=0)
            self.assertEqual((zero["content"], zero["bytes"], zero["truncated"]), ("", 0, True))
            old_ref = format_reference(projection.plan.definition.graph_id, GENERATION_ONE, "business-id")
            with self.assertRaises(GraphError) as failure:
                team.read_method(old_ref)
            self.assertEqual(failure.exception.code, "source_version_unavailable")
            changed = {**role["graph_version"], "revision": "1"}
            with self.assertRaises(GraphError) as failure:
                team.read_method(role["ref"], graph_version=changed)
            self.assertEqual(failure.exception.code, "source_changed")

    async def test_current_authorization_hides_titles_and_refuses_explicit_method_reads(self):
        _, _, projection, catalog, evidence, _, team = method_fixture()
        current = lambda: CatalogEvidence(evidence.value.context, evidence.value.selection)
        with catalog.bind(projection, evidence=current(), current=current):
            ref = next(row["ref"] for row in team.context_candidates()["candidates"] if row["name"] == "check-sources")
            evidence.value = replace(evidence.value, selection=evidence.value.selection - {"method-id"})
            self.assertNotIn("research", [row["role"] for row in team.context_candidates()["candidates"]])
            with self.assertRaises(GraphError) as failure:
                team.read_method(ref)
            self.assertEqual(failure.exception.code, "permission_denied")
        with self.assertRaises(GraphError):
            team.context_candidates()

    async def test_tree_joins_all_business_roles_without_granting_execution(self):
        _, _, projection, catalog, evidence, _, _ = method_fixture()
        current = lambda: CatalogEvidence(evidence.value.context, evidence.value.selection)
        with catalog.bind(projection, evidence=current(), current=current):
            tree = catalog.tree()
        self.assertEqual({row["name"] for row in tree["roster"]}, {"worker", "research"})
        self.assertFalse(next(row for row in tree["roster"] if row["name"] == "research")["execution_profile"])
        self.assertTrue(all(not row["assignable"] for row in tree["roster"]))
        self.assertEqual(next(row for row in tree["identities"] if row["node_id"] == "business-id")["role_id"],
                         "research")

    async def test_conflicting_business_identity_is_refused_before_projection(self):
        _, provider, projection, catalog, _, _, _ = method_fixture()
        value = projection.plan.definition.as_json()
        role = next(node for node in value["nodes"] if node["node_id"] == "business-id")
        role["extensions"][BUSINESS_ROLE_EXTENSION]["role_id"] = "worker"
        plan = provider.compile(RevisionState(GraphDefinition.from_json(value), "3"))
        with self.assertRaises(GraphError) as failure:
            TeamGraphProjection.build(plan, revision="3", generation_uuid=GENERATION_TWO, hands=catalog.hand_types)
        self.assertEqual(failure.exception.code, "business_role_contract_invalid")

    async def test_business_extension_requires_the_native_team_owner_ancestor(self):
        _, provider, projection, catalog, _, _, _ = method_fixture()
        value = projection.plan.definition.as_json()
        root = next(node for node in value["nodes"] if node["node_id"] == "team-id")
        root["extensions"].clear()
        plan = provider.compile(RevisionState(GraphDefinition.from_json(value), "3"))
        with self.assertRaises(GraphError) as failure:
            TeamGraphProjection.build(plan, revision="3", generation_uuid=GENERATION_TWO, hands=catalog.hand_types)
        self.assertEqual(failure.exception.code, "business_role_contract_invalid")

    async def test_new_role_candidates_are_not_accepted_methods_and_store_failure_is_explicit(self):
        _, _, projection, catalog, evidence, _, team = method_fixture()
        body = yaml.safe_dump({
            "schema": "oc.team-graph-draft/2", "base_revision": "2", "operations": [
                {"op": "add_role", "role": "candidate-role", "description": "Pending", "instructions": "Not accepted."},
            ],
        })
        team.actor = lambda: TeamActor("actor", permissions=frozenset({"team.govern"}))
        team.drafts = SimpleNamespace(rows=lambda: [{
            "draft_id": "pending-role", "status": "pending", "body": body,
            "title": "Add a candidate reviewer",
        }])
        current = lambda: CatalogEvidence(evidence.value.context, evidence.value.selection)
        with catalog.bind(projection, evidence=current(), current=current):
            candidate = team.list_roster()["candidates"][0]
            self.assertEqual((candidate["name"], candidate["hand"], candidate["assignable"]),
                             ("candidate-role", "", False))
            self.assertEqual((candidate["title"], candidate["draft_title"]),
                             ("candidate-role", "Add a candidate reviewer"))
            self.assertNotIn("candidate-role", [row["role"] for row in team.context_candidates()["candidates"]])

            def unavailable():
                raise RuntimeError("draft_owner_unavailable")

            team.drafts = SimpleNamespace(rows=unavailable)
            with self.assertRaisesRegex(RuntimeError, "draft_owner_unavailable"):
                team.list_roster()


class TeamDraftV2Tests(unittest.TestCase):
    def document(self, operations, revision="1"):
        return yaml.safe_dump({"schema": "oc.team-graph-draft/2",
                               "base_revision": revision, "operations": operations}, allow_unicode=True)

    def test_one_native_transaction_adds_a_handless_role_and_its_method(self):
        _, _, projection, _, _, host, _ = fixture(team_root=True)
        body = self.document([
            {"op": "add_role", "role": "research", "title": "研究", "description": "Research",
             "instructions": "Preserve evidence."},
            {"op": "add_skill", "role": "research", "skill": "check-evidence",
             "description": "Check sources", "instructions": "Read both sources."},
        ])
        spec = parse_graph_draft(body)
        commands = draft_commands({"draft_id": "bounded-intent"}, spec, projection.plan.definition)
        self.assertEqual([command["op"] for command in commands],
                         ["create_node", "attach_node", "create_node", "attach_node"])
        self.assertEqual(commands[3]["target"]["parent_id"], commands[0]["node"]["node_id"])
        self.assertNotIn("hand", commands[0]["node"]["extensions"][BUSINESS_ROLE_EXTENSION])
        transaction = prepare(
            RevisionState(projection.plan.definition, "1"),
            {"schema": "contexture.transaction/v1", "graph_id": projection.plan.definition.graph_id,
             "base_revision": "1", "idempotency_key": "one-intent", "reason": "one review",
             "correlation_id": "one-intent", "commands": commands},
            context=host.current(), admission=host,
        )
        candidate = transaction.change.candidate
        role = candidate.nodes[commands[0]["node"]["node_id"]]
        self.assertEqual(role.members.skills, (commands[2]["node"]["node_id"],))
        self.assertEqual(len(candidate.nodes), len(projection.plan.definition.nodes) + 2)
        now, expiry = "2026-11-06T00:00:00Z", "2026-11-06T01:00:00Z"
        reviewed = preview(transaction, context=host.current(), admission=host, now=now, expires_at=expiry)
        proof = VerifiedApproval("actor", "tenant", "1", transaction.approval_subject_digest, expiry)
        admitted = admit_transition(reviewed, transaction.base, context=host.current(),
                                    admission=host, now=now, approval=proof)
        self.assertEqual(admitted.result_revision, "2")
        wrong = replace(proof, subject_digest="sha256:" + "0" * 64)
        with self.assertRaises(GraphError) as failure:
            admit_transition(reviewed, transaction.base, context=host.current(), admission=host,
                             now=now, approval=wrong)
        self.assertEqual(failure.exception.code, "approval_stale")
        with self.assertRaises(GraphError) as failure:
            admit_transition(reviewed, RevisionState(projection.plan.definition, "2"),
                             context=host.current(), admission=host, now=now, approval=proof)
        self.assertEqual(failure.exception.code, "revision_conflict")

    def test_closed_bounded_schema_and_native_target_mismatch(self):
        add = {"op": "add_role", "role": "new-role", "description": "D", "instructions": "I"}
        for operations in ([], [add] * 11, [{**add, "hand": "codex"}],
                           [{**add, "op": "retire_role"}], [add, add],
                           [{"op": "add_skill", "role": "worker", "skill": "new",
                             "description": "D", "instructions": "I"}]):
            with self.assertRaises(ValueError):
                parse_graph_draft(self.document(operations))
        _, _, projection, _, _, _, _ = fixture(team_root=True)
        spec = parse_graph_draft(self.document([{
            "op": "update_role", "role": "worker", "node_id": "skill-id", "description": "Wrong target",
        }]))
        with self.assertRaises(GraphError) as failure:
            draft_commands({"draft_id": "mismatch"}, spec, projection.plan.definition)
        self.assertEqual(failure.exception.code, "reference_mismatch")

    def test_typed_v2_cannot_bypass_a_native_locked_method(self):
        _, _, projection, _, _, host, _ = fixture(team_root=True)
        value = projection.plan.definition.as_json()
        next(node for node in value["nodes"] if node["node_id"] == "skill-id")["mutable"] = False
        definition = GraphDefinition.from_json(value)
        spec = parse_graph_draft(self.document([{
            "op": "update_skill", "role": "worker", "node_id": "skill-id",
            "description": "Unreviewed replacement", "instructions": "Replace the protected method.",
        }]))
        commands = draft_commands({"draft_id": "locked-change"}, spec, definition)
        with self.assertRaises(GraphError) as failure:
            prepare(
                RevisionState(definition, "1"),
                {"schema": "contexture.transaction/v1", "graph_id": definition.graph_id,
                 "base_revision": "1", "idempotency_key": "locked-intent", "reason": "must refuse",
                 "correlation_id": "locked-intent", "commands": commands},
                context=host.current(), admission=host,
            )
        self.assertEqual(failure.exception.code, "mutation_protected")

    def test_proposal_fences_current_base_and_keeps_all_changes_in_one_envelope(self):
        _, _, projection, _, _, host, _ = fixture(team_root=True)
        head = RevisionState(projection.plan.definition, "1")
        graph = SimpleNamespace(
            owner=SimpleNamespace(read=lambda graph_id: head), policy=host,
            graph_id=head.definition.graph_id, build="sha256:" + "a" * 64,
            manifest=SimpleNamespace(node_ids=(("accepted-group", "team-id"),)),
            settings=SimpleNamespace(target_id="fixture-target"),
        )
        releases = SimpleNamespace(status=lambda graph_id, target_id: {
            "desired_releases": [{"release_epoch": "4"}],
        })
        sources = DraftProposalSources(graph, releases)
        operations = [
            {"op": "add_role", "role": "research", "description": "Research", "instructions": "Keep sources."},
            {"op": "add_skill", "role": "research", "skill": "verify",
             "description": "Verify", "instructions": "Check evidence."},
        ]
        draft = {
            "draft_id": "draft-two-changes", "kind": "role", "name": "research", "target_scope": "role",
            "title": "Research methods", "reason": "Reuse", "body": self.document(operations, revision="2"),
            "effect": "Reuse without allocation", "source": "cockpit", "created_by": "actor",
            "project": "", "created_at": "2026-11-06T00:00:00Z",
        }
        with self.assertRaises(GraphError) as failure:
            sources.propose(draft)
        self.assertEqual(failure.exception.code, "revision_conflict")
        draft["body"] = self.document(operations)
        proposal = sources.resolve(sources.propose(draft))
        self.assertEqual(proposal.envelope["base_revision"], "1")
        self.assertEqual(len(proposal.envelope["commands"]), 4)
        self.assertEqual(proposal.expected_desired_epoch, "4")
        self.assertEqual(list(proposal.evaluation["business_roles"]), ["research"])
        self.assertEqual(list(proposal.evaluation["impacts"]["allocation_role_keys"]), [])
        self.assertEqual(len(proposal.evaluation["operations"]), 2)
        self.assertFalse(proposal.evaluation["impacts"]["usage"]["complete"])
        self.assertEqual(proposal.evaluation["impacts"]["usage_lookup"], "owner_integration_required")
        old_fence = sources.current()
        calls = []

        def impacts(*, role_keys, profile_keys, role_nodes):
            calls.append((role_keys, profile_keys))
            # A newly added Role has no identity in the reviewed base and
            # therefore cannot already be referenced by a Work input.
            self.assertEqual(role_nodes, {})
            return {
                "complete": True, "truncated": False,
                "project_types": [{"ref": "type://research", "role": "research", "version": {"revision": "1"}}],
                "allocations": [], "method_inputs": [], "omissions": [],
            }

        sources.set_impact_reader(impacts)
        enriched = sources.resolve(sources.propose(draft))
        self.assertEqual(calls, [(("research",), ())])
        self.assertEqual(enriched.evaluation["impacts"]["usage_lookup"], "owner_port")
        self.assertTrue(enriched.evaluation["impacts"]["usage"]["complete"])
        self.assertNotEqual(proposal.as_json(), enriched.as_json())
        self.assertNotEqual(proposal.business_version, enriched.business_version)
        # The page reads the same usage beside a pending draft, with no proposal prepared.
        self.assertEqual([row["ref"] for row in sources.impacts(draft)["project_types"]], ["type://research"])
        self.assertTrue(sources.impacts(draft)["complete"])
        self.assertIsNone(sources.impacts({"body": "free-form text"}))

        class Authoring:
            impacts = staticmethod(sources.impacts)

        from oc_app.modules.team.application.service import TeamApplication
        listed = TeamApplication._with_impact(
            type("T", (), {"managed_authoring": Authoring()})(), {"draft_id": "d"}, {**draft, "status": "pending"})
        self.assertEqual([row["ref"] for row in listed["impact"]["project_types"]], ["type://research"])
        decided = TeamApplication._with_impact(
            type("T", (), {"managed_authoring": Authoring()})(), {"draft_id": "d"}, {**draft, "status": "approved"})
        self.assertNotIn("impact", decided)
        with self.assertRaises(GraphError) as failure:
            with sources.hold(old_fence):
                self.fail("old review fence survived a changed impact reader")
        self.assertEqual(failure.exception.code, "approval_stale")

        def unavailable(**keys):
            raise RuntimeError("work_impact_owner_unavailable")

        sources.set_impact_reader(unavailable)
        with self.assertRaisesRegex(RuntimeError, "work_impact_owner_unavailable"):
            sources.propose(draft)
        unreadable = TeamApplication._with_impact(
            type("T", (), {"managed_authoring": Authoring()})(), {"draft_id": "d"}, {**draft, "status": "pending"})
        self.assertNotIn("impact", unreadable)

        def malformed(**keys):
            return {
                "complete": True, "truncated": False, "project_types": [], "method_inputs": [], "omissions": [],
                "allocations": [{"ref": "work://task/1", "role": "research"}],
            }

        sources.set_impact_reader(malformed)
        with self.assertRaisesRegex(ValueError, "team_role_impact_readout_invalid"):
            sources.propose(draft)


if __name__ == "__main__":
    unittest.main()
