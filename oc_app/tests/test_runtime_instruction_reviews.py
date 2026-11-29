"""Real cold Runtime review; native Journal gates live in a separate test module."""

import hashlib
import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from contexture import Role, Skill, Tool
from contexture.core.graph.bindings import AppDependencyContract
from contexture.core.graph.disclosure import ManagedDisclosure
from contexture.core.graph.errors import GraphError
from contexture.core.graph.model import InstructionTemplate
from contexture.core.graph.presentation_format import candidate_process_instruction
from contexture.core.graph.references import format_reference
from contexture.server.application import compile_application

from oc_app.bootstrap.application import app
from oc_app.bootstrap.graph_native import capture_native_bindings
from oc_app.bootstrap.graph_runtime import (
    GraphRuntimeConfig,
    InstructionReview,
    SeedManifest,
    bootstrap_graph,
)
from oc_app.bootstrap.graph_team import AcceptedTeamCatalog
from oc_app.bootstrap.presentation import RUNTIME_PRESENTATION
from oc_app.bootstrap.runtime import OcApplicationRuntime
from oc_app.bootstrap.runtime_instruction_reviews import (
    _NAVIGATION,
    _OPERATION_NAVIGATION,
    _OPERATION_PROGRAMS,
    _PINS,
    _UNRESOLVED,
    IncompleteRuntimeInstructionReview,
    review_inventory,
    reviewed_contracts,
    reviewed_instructions,
)
from oc_app.capabilities.team.declarations import hand_descriptors
from oc_app.capabilities.change_operation_guidance import CHANGE_OPERATION_GUIDANCE

# Committed baseline of the authored Runtime programs (regenerated from source;
# every body is also pinned by its SHA256 in runtime_instruction_reviews._PINS).
PROOF = Path(__file__).resolve().parent / "fixtures"
INVENTORY = PROOF / "runtime-authored-inventory.json"
# A configuration-only path that is never created (asserted below).
COMPLETION_PROOF = Path(tempfile.gettempdir()) / ("oc-runtime-review-never-opened-" + uuid4().hex)
RESOLVED_REFS = {
    "team/architect", "team/architect/architecture-review-rubric",
    "team/security/owasp-asvs-review", "team/social-media",
}
REVISED_PROGRAM_SHA256 = {
    "team/govern-team-change": "6bd87c35aa60760a14ad4e0ca9a3798cfe266ed563bacc218ec71fd3b3fe92f4",
    "project/resource": "353e206cfc5a449b425164987599a50e1d814c6d33b5847c7acd000e40b68b72",
    "work": "ca40aca7b1ed3c20773c9e7bbc597c59c009c67452bc310e8aa1519dd70024ae",
    "work/task-execution": "140923380ff86eebb14662a295ffb12988c898256f5379c223350f36ed9170eb",
    "work/root-task-execution": "1be114827a14b0106647216f1a9c6f44ddca443ae67956283c2cb72fd70b38f4",
    "work/root-task-execution/root-task-result/project-knowledge": "29e710d6e909482bf406c92e1711bfaea9df8c571b42f678a3559681abc113ee",
}
NEW_FIXTURE_IDS = {
    "team/architect/write-adr-from-decision": "review-fixture-added-adr",
    "team/architect/threat-modeling": "review-fixture-added-threat-model",
    "team/security/secret-scan": "review-fixture-added-secret-scan",
    "automation/reports/definitions/record-automation": "review-fixture-added-record-automation",
    # Actions of the five first-level resources (capabilities/<module>/actions).
    "agent/inventory": "review-fixture-action-agent-inventory",
    "project/save": "review-fixture-action-project-save",
    "project/organize": "review-fixture-action-project-organize",
    "project/merge": "review-fixture-action-project-merge",
    "project/distill": "review-fixture-action-project-distill",
    "project/create": "review-fixture-action-project-create",
    "team/consult": "review-fixture-action-team-consult",
    "team/capture": "review-fixture-action-team-capture",
    "work/plan": "review-fixture-action-work-plan",
    "work/explain": "review-fixture-action-work-explain",
    "work/tidy": "review-fixture-action-work-tidy",
    "automation/review": "review-fixture-action-automation-review",
    "project/create-sub": "review-fixture-action-project-create-sub",
    "project/use": "review-fixture-action-project-use",
    "project/plan": "review-fixture-action-project-plan",
    "project/organize-all": "review-fixture-action-project-organize-all",
    "work/take": "review-fixture-action-work-take",
    "work/take-task": "review-fixture-action-work-take-task",
    "work/split": "review-fixture-action-work-split",
    "work/save-results": "review-fixture-action-work-save-results",
    "agent/archive-session": "review-fixture-action-agent-archive-session",
    "agent/resume": "review-fixture-action-agent-resume",
    "agent/organize-sessions": "review-fixture-action-agent-organize-sessions",
    "agent/prepare-scanned-session": "review-fixture-action-agent-prepare-scanned-session",
    "agent/archive-selected-sessions": "review-fixture-action-agent-archive-selected-sessions",
    "agent/overview": "review-fixture-action-agent-overview",
    "agent/review-sessions": "review-fixture-action-agent-review-sessions",
    "team/hire": "review-fixture-action-team-hire",
    "team/assign": "review-fixture-action-team-assign",
    "team/organize": "review-fixture-action-team-organize",
    "team/gaps": "review-fixture-action-team-gaps",
    # Round two (R1-S6-2): an object-level capture on one member.
    "team/capture-member": "review-fixture-action-team-capture-member",
    "team/discuss": "review-fixture-action-team-discuss",
    "project/review-portfolio": "review-fixture-action-project-review-portfolio",
    # Module consolidation P12: the procedure that replaced the personal-assistant member.
    "automation/personal-assistant": "review-fixture-added-personal-assistant",
}
# Roles added after the committed baseline (their bodies are pinned in _PINS).
NEW_ROLE_FIXTURE_IDS = {
    "account/sharing": "review-fixture-added-account-sharing",
    "work/claim": "review-fixture-added-work-claim",
    "agent": "review-fixture-added-agent",
    "automation": "review-fixture-added-automation",
    "automation/router": "review-fixture-added-automation-router",
    "automation/inbox": "review-fixture-added-automation-inbox",
    # Round two (02-16): the one home of the five Task Context Tools.
    "work/task-context": "review-fixture-added-work-task-context",
}
NEW_TOOL_FIXTURE_IDS = {
    "work/set-context-bindings": "review-fixture-work-set-inputs",
    "work/read-inputs": "review-fixture-work-read-inputs",
    "work/prepare-task": "review-fixture-work-prepare-task",
    "project/resource/propose-knowledge": "review-fixture-project-propose-knowledge",
    "project/resource/context-candidates": "review-fixture-project-candidates",
    "project/resource/read-version": "review-fixture-project-read-version",
    "project/resource/read-metadata": "review-fixture-project-read-metadata",
    "project/resource/update-metadata": "review-fixture-project-update-metadata",
    "project/resource/mkdir": "review-fixture-project-mkdir",
    "project/resource/move": "review-fixture-project-move",
    "project/resource/trash": "review-fixture-project-trash",
    "project/resource/recovery-status": "review-fixture-project-recovery-status",
    "project/resource/repair-mutation": "review-fixture-project-repair-mutation",
    "project/resource/preview-layout-migration": "review-fixture-project-preview-layout",
    "project/resource/apply-layout-migration": "review-fixture-project-apply-layout",
    "account/sharing/list-drafts": "review-fixture-sharing-list-drafts",
    "account/sharing/get-draft": "review-fixture-sharing-get-draft",
    "account/sharing/create-draft": "review-fixture-sharing-create-draft",
    "account/sharing/update-draft": "review-fixture-sharing-update-draft",
    "account/sharing/read-draft-file": "review-fixture-sharing-read-file",
    "account/sharing/edit-draft-file": "review-fixture-sharing-edit-file",
    "account/begin-change-operation": "review-fixture-operation-begin",
    "account/apply-change-operation": "review-fixture-operation-apply",
    "account/finish-change-operation": "review-fixture-operation-finish",
    "account/resume-change-operation": "review-fixture-operation-resume",
    "account/list-change-operations": "review-fixture-operation-list",
    "account/read-change-operation": "review-fixture-operation-read",
    "account/diff-change-operation": "review-fixture-operation-diff",
    "account/change-operations-index": "review-fixture-operation-index",
    "work/task-context/list-context": "review-fixture-task-context-list",
    "work/task-context/read-context": "review-fixture-task-context-read",
    "work/task-context/append-notes": "review-fixture-task-context-notes",
    "work/task-context/write-result": "review-fixture-task-context-write-result",
    "work/task-context/append-result": "review-fixture-task-context-append-result",
    # Action prompts: what a live conversation produced, recorded after the writes.
    "agent/record-session": "review-fixture-agent-record-session",
    "work/task-lease": "review-fixture-lease-read",
    "work/control-task": "review-fixture-lease-control",
    "work/answer-task-question": "review-fixture-lease-answer",
    "work/dispatch-status": "review-fixture-dispatch-status",
    "work/set-dispatch-pause": "review-fixture-dispatch-pause",
    "work/claim/register-agent": "review-fixture-claim-register",
    "work/claim/next-task": "review-fixture-claim-next",
    "work/claim/claim-task": "review-fixture-claim-named",
    "work/claim/report-progress": "review-fixture-claim-report",
    "work/claim/check-lease": "review-fixture-claim-check",
    "work/claim/ask-human": "review-fixture-claim-ask",
    "work/claim/submit-task": "review-fixture-claim-submit",
    "work/claim/release-task": "review-fixture-claim-release",
    "team/review-draft-graph": "review-fixture-authoring-review",
    "team/dispatch-draft-graph": "review-fixture-authoring-dispatch",
    "team/draft-graph-status": "review-fixture-authoring-status",
    "automation/inbox/list-messages": "review-fixture-automation-list-messages",
    "automation/inbox/get-message": "review-fixture-automation-get-message",
    "automation/inbox/mark-message-read": "review-fixture-automation-mark-message-read",
    "automation/inbox/snooze-message": "review-fixture-automation-snooze-message",
    "automation/inbox/acknowledge-message": "review-fixture-automation-acknowledge-message",
    "automation/router/check-in": "review-fixture-router-check-in",
    "automation/router/inbox": "review-fixture-router-inbox",
    "automation/router/decide": "review-fixture-router-decide",
    "automation/router/open-work": "review-fixture-router-open-work",
    "automation/router/status": "review-fixture-router-status",
    "automation/router/relay-answer": "review-fixture-router-relay-answer",
    "automation/router/control": "review-fixture-router-control",
    "automation/router/recall": "review-fixture-router-recall",
    "automation/router/definition": "review-fixture-router-definition",
    "automation/router/schedules": "review-fixture-router-schedules",
    "automation/router/set-schedule": "review-fixture-router-set-schedule",
    "automation/router/start-schedule": "review-fixture-router-start-schedule",
    "agent/read-self-description": "review-fixture-agent-read-self-description",
    "agent/write-self-description": "review-fixture-agent-write-self-description",
    "agent/list-sessions": "review-fixture-reconciliation-list-sessions",
    "agent/report-session-scan": "review-fixture-agent-report-session-scan",
    "agent/prepare-session-archive": "review-fixture-agent-prepare-session-archive",
}


def cold_runtime(*, storage_root=None, plan_lease_refresher=None, observed_effects=None):
    """Actual application/services, an unused explicit path, and test-only IDs.

    The path is configuration only, never created or opened. Native persistence
    tests separately supply their parent-runner-owned native Storage root.
    """
    catalog = AcceptedTeamCatalog(hand_descriptors())

    class ColdRuntime(OcApplicationRuntime):
        def __init__(self):
            super().__init__(storage_root=storage_root or str(COMPLETION_PROOF / "never-opened-storage"),
                             team_catalog=catalog,
                             plan_lease_refresher=plan_lease_refresher)

    with patch.dict(os.environ, {
        "OC_RUNTIME_PROFILE": "personal",
        "OC_ACCOUNT_SESSION_SECRET": "runtime-review-test-session-secret-32-bytes",
    }, clear=False), patch("sqlite3.connect", side_effect=AssertionError("No business SQL")) as sql:
        compiled = compile_application(replace(app, channels=ColdRuntime))
    if observed_effects is not None:
        observed_effects["cold_compile_sql_connect_calls"] = sql.call_count
    entries = tuple(compiled.index.walk())
    original = json.loads(INVENTORY.read_text())
    identities = {
        row["ref"]: f"review-fixture-node-{ordinal}"
        for ordinal, row in enumerate(original["index"])
    }
    identities.update(NEW_FIXTURE_IDS)
    identities.update(NEW_ROLE_FIXTURE_IDS)
    identities.update(NEW_TOOL_FIXTURE_IDS)
    manifest = SeedManifest(
        "runtime", "oc.runtime.semantic-review-fixture", compiled.name,
        tuple((ref, identities[ref]) for ref, _ in entries),
        tuple(f"review-fixture-publication-{ordinal}" for ordinal in range(
            len(compiled.prompts) + len(compiled.resources),
        )),
    )
    return compiled, manifest, catalog


def cold_shadow(compiled, manifest, catalog, reviews, *, observed_effects=None):
    evidence_calls = 0

    def no_evidence():
        nonlocal evidence_calls
        evidence_calls += 1
        raise AssertionError("No transport callback during cold review")

    with (
        patch("sqlite3.connect", side_effect=AssertionError("No business SQL")) as sql,
        patch.object(OcApplicationRuntime, "open", side_effect=AssertionError("No Channels")) as channels,
        patch("contexture.server.binding.TypeHintBinding.call",
              side_effect=AssertionError("No native Tool callback")) as native,
        patch("contexture.server.binding.ExplicitSchemaBinding.call",
              side_effect=AssertionError("No native proxy callback")) as proxy,
        patch("contexture.server.managed_journal.FileJournal.open",
              side_effect=AssertionError("No Journal during review")) as journal,
        patch("contexture.application.managed.GraphOwner.commit_bootstrap",
              side_effect=AssertionError("No seed approval during review")) as seed,
        patch("contexture.application.managed.GraphOwner.commit",
              side_effect=AssertionError("No graph write during review")) as write,
    ):
        bridge = capture_native_bindings(
            compiled, manifest,
            artifact_digest="sha256:" + "b" * 64,
            dependency=AppDependencyContract("runtime-review-test-closure", "1"),
            evidence=SimpleNamespace(current=no_evidence),
            compiler_build="runtime-review-test-closure",
            locale=RUNTIME_PRESENTATION.default_locale,
            team_catalog=catalog,
        )
        result = bootstrap_graph(
            compiled, dataset="runtime", config=GraphRuntimeConfig("shadow"),
            manifest=manifest, contracts=replace(bridge.contracts, instruction_reviews=reviews),
        )
    if observed_effects is not None:
        observed_effects.update(
            review_sql_connect_calls=sql.call_count,
            channels_open_calls=channels.call_count,
            native_handler_calls=native.call_count,
            proxy_handler_calls=proxy.call_count,
            journal_open_calls=journal.call_count,
            seed_commit_calls=seed.call_count,
            graph_commit_calls=write.call_count,
            transport_evidence_calls=evidence_calls,
        )
    return result, bridge


class RuntimeInstructionReviewTests(unittest.TestCase):
    def test_all_programs_pinned_with_only_reviewed_common_changes_and_stable_ids(self):
        compiled, manifest, _ = cold_runtime()
        inventory = review_inventory(compiled, manifest)
        nodes = {ref: node for ref, node in compiled.index.walk() if isinstance(node, (Role, Skill))}
        snapshot = json.loads(INVENTORY.read_text())
        self.assertEqual(len(nodes), 143)
        self.assertEqual(len(inventory.source_digests), 143)
        self.assertEqual(len(inventory.reviews), 143)
        self.assertEqual(set(nodes), set(_PINS))
        self.assertEqual(set(nodes) - {row["ref"] for row in snapshot["programs"]},
                         set(NEW_FIXTURE_IDS) | set(NEW_ROLE_FIXTURE_IDS))
        for ref in NEW_ROLE_FIXTURE_IDS:
            self.assertIsInstance(nodes[ref], Role)
            self.assertEqual(hashlib.sha256(nodes[ref].instructions.encode()).hexdigest(), _PINS[ref])
        ids = dict(manifest.node_ids)
        for ordinal, row in enumerate(snapshot["index"]):
            self.assertEqual(ids[row["ref"]], f"review-fixture-node-{ordinal}")
        for ref, identity in NEW_TOOL_FIXTURE_IDS.items():
            self.assertIsInstance(dict(compiled.index.walk())[ref], Tool)
            self.assertEqual(ids[ref], identity)
        for row in snapshot["programs"]:
            source = nodes[row["ref"]].instructions
            expected = row["instructions"]
            if row["ref"] in _OPERATION_PROGRAMS:
                expected += CHANGE_OPERATION_GUIDANCE
            if row["ref"] in REVISED_PROGRAM_SHA256:
                self.assertEqual(hashlib.sha256(source.encode()).hexdigest(), REVISED_PROGRAM_SHA256[row["ref"]])
            else:
                self.assertEqual(source, expected)
            self.assertEqual(hashlib.sha256(source.encode()).hexdigest(), _PINS[row["ref"]])
            self.assertEqual(hashlib.sha256(row["instructions"].encode()).hexdigest(), row["source_sha256"])
            self.assertEqual(inventory.source_digests[row["ref"]], "sha256:" + _PINS[row["ref"]])
        self.assertEqual(inventory.gaps, ())
        self.assertEqual(
            set(inventory.reviews),
            {identity for ref, identity in manifest.node_ids if ref in nodes},
        )

    def test_real_cold_shadow_preserves_source_uses_and_has_zero_pending_inventory(self):
        compiled, manifest, catalog = cold_runtime()
        original = compiled.catalog(view="application", detail="definition").snapshot().as_json()
        inventory = review_inventory(compiled, manifest)
        effects = {}
        result, bridge = cold_shadow(compiled, manifest, catalog, inventory.reviews, observed_effects=effects)
        self.assertTrue(effects)
        self.assertTrue(all(count == 0 for count in effects.values()))
        identities = dict(manifest.node_ids)
        self.assertEqual(result.pending_instruction_reviews, ())
        self.assertEqual(len(result.lowered.literal_inventory), 143)
        self.assertTrue(all(row.status == "unreviewed" for row in result.lowered.literal_inventory))
        self.assertEqual(len(result.plan.definition.nodes), 290)
        self.assertEqual(len(bridge.execution), 147)
        self.assertEqual(result.plan.definition.as_json()["presentations"]["default_locale"], "zh-CN")
        self.assertEqual(bridge.contracts.locale, "zh-CN")
        for ref, node in compiled.index.walk():
            lowered = result.plan.definition.nodes[identities[ref]]
            self.assertEqual(lowered.uses, tuple(identities[target] for target in node.uses))
            if identities[ref] in inventory.reviews:
                self.assertEqual(lowered.instruction_template, inventory.reviews[identities[ref]].template)
        self.assertEqual(
            compiled.catalog(view="application", detail="definition").snapshot().as_json(), original,
        )
        self.assertFalse(bridge.channels.active)
        self.assertEqual(bridge.channels.borrowers, 0)
        self.assertFalse(compiled.index.channels.services.storage_runtime.relational.path.exists())
        self.assertFalse((COMPLETION_PROOF / "never-opened-storage").exists())

    def test_owned_completion_and_exact_content_writer_reuse_without_copy_or_new_tool(self):
        compiled, manifest, catalog = cold_runtime()
        nodes = dict(compiled.index.walk())
        original = json.loads(INVENTORY.read_text())
        for row in original["programs"]:
            expected = ("team/content-writer/creative",) if row["ref"] == "team/social-media" else tuple(row["uses"])
            self.assertEqual(tuple(nodes[row["ref"]].uses), expected)
        architect = nodes["team/architect"]
        security = nodes["team/security"]
        social = nodes["team/social-media"]
        assert isinstance(architect, Role) and isinstance(security, Role) and isinstance(social, Role)
        self.assertTrue({"write-adr-from-decision", "threat-modeling"} <= {node.name for node in architect.skills})
        self.assertIn("secret-scan", {node.name for node in security.skills})
        self.assertEqual(tuple(social.skills), ())
        self.assertEqual(tuple(social.uses), ("team/content-writer/creative",))
        for ref in NEW_FIXTURE_IDS:
            node = nodes[ref]
            assert isinstance(node, Skill)
            self.assertEqual(hashlib.sha256(node.instructions.encode()).hexdigest(), _PINS[ref])
        inventory = review_inventory(compiled, manifest)
        result, bridge = cold_shadow(compiled, manifest, catalog, inventory.reviews)
        self.assertEqual(len(bridge.execution), 147)
        self.assertEqual(result.pending_instruction_reviews, ())
        scan = nodes["team/security/secret-scan"]
        assert isinstance(scan, Skill)
        self.assertIn('gitleaks detect --source "<confirmed Git repository>" --redact', scan.instructions)
        self.assertIn("does not run a scan or approve", scan.instructions)
        self.assertIn("not a Tool", scan.instructions)
        adr = nodes["team/architect/write-adr-from-decision"]
        assert isinstance(adr, Skill)
        self.assertIn("preserve the previously accepted body", adr.instructions)
        self.assertIn("fresh human approval", adr.instructions)

    def test_reviewed_ownership_and_uses_drift_requires_fresh_review(self):
        compiled, manifest, _ = cold_runtime()
        social = dict(compiled.index.walk())["team/social-media"]
        social.uses = ("team/designer/creative",)
        with self.assertRaisesRegex(ValueError, "ownership/uses changed"):
            review_inventory(compiled, manifest)

    def test_only_reviewed_navigation_spans_convert_and_original_text_reconstructs(self):
        compiled, manifest, _ = cold_runtime()
        inventory = review_inventory(compiled, manifest)
        identities = dict(manifest.node_ids)
        converted = 0
        for ref, node in compiled.index.walk():
            if identities[ref] not in inventory.reviews:
                continue
            assert isinstance(node, (Role, Skill))
            parts = inventory.reviews[identities[ref]].template.as_json()["parts"]
            assert isinstance(parts, list)
            expected = sorted(
                (node.instructions.index(context) + context.index(literal), literal, identities[target])
                for context, literal, target in (
                    *_NAVIGATION.get(ref, ()),
                    *(_OPERATION_NAVIGATION if ref in _OPERATION_PROGRAMS else ()),
                )
            )
            targets = [part["target_id"] for part in parts if part["kind"] == "NodeRef"]
            self.assertEqual(targets, [target for _, _, target in expected])
            literals = iter(literal for _, literal, _ in expected)
            rebuilt = "".join(
                part["text"] if part["kind"] == "Text" else next(literals)
                for part in parts
            )
            self.assertEqual(rebuilt, node.instructions)
            self.assertTrue(set(targets) <= set(identities.values()))
            converted += len(targets)
        self.assertEqual(converted, 392)

    def test_every_multiwrite_program_has_explicit_typed_operation_guidance(self):
        compiled, manifest, _ = cold_runtime()
        inventory = review_inventory(compiled, manifest)
        nodes = {ref: node for ref, node in compiled.index.walk() if isinstance(node, (Role, Skill))}
        self.assertEqual({ref for ref, node in nodes.items() if CHANGE_OPERATION_GUIDANCE in node.instructions},
                         _OPERATION_PROGRAMS)
        self.assertEqual(len(_OPERATION_PROGRAMS), 37)
        identities = dict(manifest.node_ids)
        required = {identities[target] for _, _, target in _OPERATION_NAVIGATION}
        for ref in _OPERATION_PROGRAMS:
            parts = inventory.reviews[identities[ref]].template.as_json()["parts"]
            self.assertTrue(required <= {part["target_id"] for part in parts if part["kind"] == "NodeRef"}, ref)
            self.assertEqual(nodes[ref].instructions.count(CHANGE_OPERATION_GUIDANCE), 1)
            self.assertNotIn("Before any write, show the person every item", nodes[ref].instructions)
            self.assertIn("sharing's human final Send", nodes[ref].instructions)
        nodes["project/save"].instructions += "\nchanged shared protocol"
        with self.assertRaisesRegex(ValueError, "source changed"):
            review_inventory(compiled, manifest)

    def test_prompt_business_resource_cli_paths_and_external_hand_names_stay_text(self):
        compiled, manifest, _ = cold_runtime()
        inventory = review_inventory(compiled, manifest)
        ids = dict(manifest.node_ids)

        def text(ref):
            parts = inventory.reviews[ids[ref]].template.as_json()["parts"]
            assert isinstance(parts, list)
            return "".join(
                part["text"] for part in parts
                if part["kind"] == "Text"
            )

        for literal in ("project/organize", "project/resource/write", "You are carrying out the OC action"):
            self.assertIn(literal, text("project/organize"))
        for literal in ("contexture_inspect", "root_key", "plan_digest"):
            self.assertIn(literal, text("work/planning/plan-work"))
        for literal in ("choose-engine", "writing-plans", "CC", "Codex"):
            self.assertIn(literal, text("team/dev"))
        for literal in ("$slides", "$doc", "$pdf", "$spreadsheet", "AppleScript/iwork-mcp"):
            self.assertIn(literal, text("team/office-docs-codex"))
        self.assertIn("team://surface/{project}", text("team/cto"))
        self.assertEqual(list(compiled.prompts), [])
        self.assertEqual(
            [(resource.uri, resource.opens) for resource in compiled.resources],
            [("project://index", "project/list-projects"), ("resident://manifest", "automation/reports/manifest"),
             ("account://sharing/drafts", "account/sharing/list-drafts"),
             ("oc-app://change-operations", "account/change-operations-index")],
        )

    def test_all_templates_render_exact_refs_and_formal_processes_without_execution(self):
        compiled, manifest, catalog = cold_runtime()
        inventory = review_inventory(compiled, manifest)
        result, _ = cold_shadow(compiled, manifest, catalog, inventory.reviews)
        generation = "00000000-0000-4000-8000-000000000001"
        disclosure = ManagedDisclosure(
            plan=result.plan, generation_uuid=generation,
            authorized_ids=frozenset(dict(manifest.node_ids).values()),
            current_view_evidence="1", audience="person",
        )
        for identity, review in inventory.reviews.items():
            parts = review.template.as_json()["parts"]
            assert isinstance(parts, list)
            expected = "".join(
                part["text"] if part["kind"] == "Text" else
                "'" + format_reference(manifest.graph_id, generation, part["target_id"]) + "'"
                for part in parts
            )
            opened = disclosure.open(format_reference(manifest.graph_id, generation, identity))
            if result.plan.definition.nodes[identity].kind == "role":
                process = result.plan.processes[identity]
                if process.pre_process is not None:
                    target = format_reference(manifest.graph_id, generation, process.pre_process)
                    self.assertEqual(opened["pre_process"], target)
                    expected = candidate_process_instruction("PreProcess", target) + "\n\n" + expected
                if process.post_process is not None:
                    target = format_reference(manifest.graph_id, generation, process.post_process)
                    self.assertEqual(opened["post_process"], target)
                    expected += "\n\n" + candidate_process_instruction("PostProcess", target)
            self.assertEqual(opened["instructions"], expected)
        self.assertEqual(result.pending_instruction_reviews, ())

    def test_full_opt_in_uses_existing_contracts_and_refuses_new_gaps_or_parallel_authority(self):
        compiled, manifest, catalog = cold_runtime()
        inventory = review_inventory(compiled, manifest)
        _, bridge = cold_shadow(compiled, manifest, catalog, {})
        complete = reviewed_contracts(compiled, manifest, bridge.contracts)
        self.assertEqual(complete.instruction_reviews, inventory.reviews)
        self.assertEqual(reviewed_instructions(compiled, manifest), inventory.reviews)
        with (
            patch.dict(_UNRESOLVED, {"work/planning/plan-work": (("validate-plan", "Explicit unresolved test evidence"),)}),
            self.assertRaises(IncompleteRuntimeInstructionReview) as failure,
        ):
            reviewed_instructions(compiled, manifest)
        self.assertEqual(failure.exception.gaps[0].program_ref, "work/planning/plan-work")
        with self.assertRaisesRegex(ValueError, "one explicit"):
            reviewed_contracts(
                compiled, manifest, replace(bridge.contracts, instruction_reviews=inventory.reviews),
            )
        self.assertRaises(TypeError, reviewed_contracts, compiled, manifest, None)

    def test_source_drift_partial_review_new_program_and_unknown_target_refuse(self):
        compiled, manifest, _ = cold_runtime()
        nodes = dict(compiled.index.walk())
        node = nodes["work/planning/plan-work"]
        assert isinstance(node, Skill)
        node.instructions += "\nnew unreviewed/target"
        with self.assertRaisesRegex(ValueError, "source changed"):
            review_inventory(compiled, manifest)
        compiled, manifest, _ = cold_runtime()
        with patch.dict(_PINS, {"work/planning/plan-work": "0" * 64}), self.assertRaisesRegex(ValueError, "source changed"):
            review_inventory(compiled, manifest)
        with (
            patch.dict("oc_app.bootstrap.runtime_instruction_reviews._PINS",
                       {key: value for key, value in _PINS.items() if key != "work/planning/plan-work"}, clear=True),
            self.assertRaisesRegex(ValueError, "inventory changed"),
        ):
            review_inventory(compiled, manifest)
        with (
            patch.dict(_NAVIGATION, {"work/planning/plan-work": (("call validate-plan.",
                                               "validate-plan", "unknown/exact-ref"),)}),
            self.assertRaisesRegex(ValueError, "exact seed target"),
        ):
            review_inventory(compiled, manifest)
        with self.assertRaisesRegex(ValueError, "exactly cover"):
            review_inventory(compiled, replace(manifest, node_ids=manifest.node_ids[:-1]))
        with patch.dict(_PINS, {"new-program": "0" * 64}), self.assertRaisesRegex(ValueError, "inventory changed"):
            review_inventory(compiled, manifest)

    def test_downstream_dangling_noderef_and_stale_attestation_never_fall_back(self):
        compiled, manifest, catalog = cold_runtime()
        inventory = review_inventory(compiled, manifest)
        ids = dict(manifest.node_ids)
        review = inventory.reviews[ids["work/planning/plan-work"]]
        dangling = InstructionReview(review.source_digest, InstructionTemplate.from_json({
            "parts": [{"kind": "NodeRef", "target_id": "missing-id"}],
        }))
        with self.assertRaises(GraphError):
            cold_shadow(compiled, manifest, catalog, {**inventory.reviews, ids["work/planning/plan-work"]: dangling})
        node = dict(compiled.index.walk())["work/planning/plan-work"]
        assert isinstance(node, Skill)
        node.instructions += "\nChanged after review"
        with self.assertRaisesRegex(ValueError, "source changed"):
            cold_shadow(compiled, manifest, catalog, inventory.reviews)

    def test_static_default_does_not_review_or_infer_acceptance(self):
        compiled, _, _ = cold_runtime()
        with patch("oc_app.bootstrap.runtime_instruction_reviews.review_inventory",
                   side_effect=AssertionError("Static must not review")):
            result = bootstrap_graph(compiled, dataset="runtime")
        self.assertEqual(result.mode, "static")
        self.assertIsNone(result.lowered)
        self.assertIsNone(result.plan)


if __name__ == "__main__":
    unittest.main()
