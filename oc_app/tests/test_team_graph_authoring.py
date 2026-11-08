"""Parent-run native Journal/registered Team SQL authoring journeys.

Source/reviewer/value ports below are explicit test fixtures, not deployed
policy. SQL and journals use the existing native isolated fixture lifecycle.
"""

from __future__ import annotations

import hashlib
import json
import unittest
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch

import contexture
from contexture import Channels, Contexture, Skill, Tool
from contexture.application.managed import GraphOwner
from contexture.application.managed_releases import (
    PROJECTION_NAME,
    ReleaseIntentCoordinator,
    release_projection,
)
from contexture.application.managed_runtime import ManagedRuntime
from contexture.application.managed_serving import LocalServingCoordinator
from contexture.core.graph.bindings import AppDependencyContract, RegistryGeneration
from contexture.core.graph.canonical import thaw_json
from contexture.core.graph.errors import GraphError
from contexture.core.graph.model import InstructionTemplate
from contexture.core.graph.policy import (
    AdmissionDecision,
    VerifiedApproval,
    VerifiedContext,
)
from contexture.core.graph.references import ManagedReference
from contexture.core.graph.releases import ReleaseRequest
from contexture.core.principal import Principal
from contexture.server.application import compile_application
from contexture.server.managed_journal import FileJournal

from oc_app.bootstrap.graph_authoring import (
    AuthoringFence,
    GraphProposal,
    NativeTeamAuthoring,
    digest,
    draft_subject,
)
from oc_app.bootstrap.graph_native import (
    NativeGraphProvider,
    NativeTransportEvidence,
    capture_native_bindings,
)
from oc_app.bootstrap.graph_runtime import (
    GraphRuntimeConfig,
    InstructionReview,
    SeedManifest,
    bootstrap_graph,
)
from oc_app.bootstrap.graph_team import (
    PROFILE_EXTENSION,
    AcceptedTeamCatalog,
    CatalogEvidence,
)
from oc_app.capabilities.team.hands import Hand
from oc_app.capabilities.team.ops import (
    CreateDraft,
    DecideDraft,
    DispatchDraftGraph,
    DraftGraphStatus,
    ReviewDraftGraph,
)
from oc_app.capabilities.team.profile import Profile
from oc_app.http_api.routes import HUMAN_ROUTES
from oc_app.http_api.routing import ModuleRouteHttpApplication
from oc_app.modules.team.adapters.sql_state import SqlDraftRepository
from oc_app.modules.team.api.types import HandDescriptor
from oc_app.modules.team.application import TeamActor, TeamApplication
from oc_app.modules.team.application.ports import ExpertComposeWriter
from oc_app.platform.http import BearerAuthenticator
from oc_app.tests.team_sql_fixture import fixture as sql_fixture
from oc_app.tests.test_graph_native import GENERATION_ONE, GENERATION_TWO

NOW = "2026-11-06T00:00:00Z"
LATER = "2026-11-06T01:00:00Z"
THIRD = "00000000-0000-4000-8000-000000000003"
GRAPH = "oc.runtime.team-authoring-fixture"


def wire(value: object) -> dict:
    if not isinstance(value, dict):
        raise TypeError("Native Tool must return the real public API object")
    return value


class PinnedHost:
    """Only references explicitly granted by a test may approve that subject."""

    def __init__(self):
        self.epoch = "1"
        self.allowed = True
        self.seed = True
        self.now = NOW
        self.grants = {}
        self.revoked = set()

    def current(self):
        return VerifiedContext("actor", "tenant", self.epoch,
                               frozenset({"graph.bootstrap", "graph.roots"}))

    def actor_ref(self, context):
        return "tenant:" + context.actor_id

    @contextmanager
    def hold(self, context):
        if context != self.current() or not self.allowed:
            raise GraphError("permission_denied", "Fixture current policy revoked")
        yield
        if context != self.current() or not self.allowed:
            raise GraphError("permission_denied", "Fixture authority drift")

    def decide(self, request):
        permitted = self.allowed and (
            request.operation != "graph.commit" or request.approval is not None)
        return AdmissionDecision(permitted, self.epoch,
            frozenset((*request.impact, *request.reference_targets)))

    def verify(self, context, reference, subject_digest, now):
        seed = self.seed and reference == "seed-approval"
        if reference in self.revoked or (not seed and self.grants.get(reference) != subject_digest):
            raise GraphError("approval_stale", "Fixture exact approval missing")
        return VerifiedApproval(context.actor_id, context.tenant_id,
                                context.authority_revision, subject_digest, LATER)


class Sources:
    """Explicit fixture-held source/Eval/identity evidence, no source evaluator."""

    def __init__(self, host, identities):
        self.host = host
        self.source = digest({"fixture": "reviewed-source-v1"})
        self.identities = digest(identities)
        self.version = "team-business-v2"
        self.proposals = {}
        self.lock = RLock()

    def current(self):
        return AuthoringFence(self.host.current(), self.source, self.identities, self.version)

    def resolve(self, proposal_id):
        return self.proposals[proposal_id]

    @contextmanager
    def hold(self, expected):
        with self.lock:
            if expected != self.current():
                raise GraphError("approval_stale", "Fixture source fence changed")
            yield
            if expected != self.current():
                raise GraphError("approval_stale", "Fixture source changed while fenced")


class TeamGraphAuthoringTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.sql = self.enterContext(sql_fixture())
        self.host = PinnedHost()
        self.permissions = {"team.govern", "team.optimize"}
        self.catalog = AcceptedTeamCatalog((HandDescriptor("fixture-hand", "Fixture", "Test"),))
        self.holder = SimpleNamespace(team_api=None)
        holder, catalog = self.holder, self.catalog
        self.counter = []
        counter = self.counter

        class Runtime(Channels):
            def __init__(self):
                self.services = holder

        class Reader(Tool):
            def __init__(self):
                super().__init__(name="reader", read_only=True, mutable=True,
                                 description="Actual Team Skill reader")

            async def invoke(self):
                counter.append("reader")
                profiles = holder.team_api.list_roster()
                programs = {}
                for profile in profiles["roles"]:
                    for identity in profile["graph_version"]["skill_node_ids"]:
                        body = catalog.skill_body(identity)
                        assert body is not None
                        programs[identity] = body.decode()
                return {"roster": profiles, "programs": programs}

        class Worker(Profile):
            hand = Hand("fixture-hand", "Fixture", "Test")

            def __init__(self):
                super().__init__(name="worker", description="Stable business Profile",
                    instructions="Use worker/procedure", mutable=True,
                    skills=[Skill(name="procedure", description="Original", instructions="Original skill")],
                    tools=[Reader(), CreateDraft(), ReviewDraftGraph(), DecideDraft(),
                           DispatchDraftGraph(), DraftGraphStatus()])

        self.compiled = compile_application(Contexture(
            name="team-authoring-fixture", roots=(Worker,), channels=Runtime))
        paths = (
            ("worker", "profile-id"), ("worker/procedure", "skill-id"),
            ("worker/reader", "reader-id"), ("worker/create-draft", "create-id"),
            ("worker/review-draft-graph", "review-id"), ("worker/decide-draft", "decide-id"),
            ("worker/dispatch-draft-graph", "dispatch-id"), ("worker/draft-graph-status", "status-id"),
        )
        self.evidence = SimpleNamespace(value=NativeTransportEvidence(
            self.host.current(), Principal(subject="actor", issuer="fixture"),
            frozenset(identity for _, identity in paths)))
        self.evidence.current = lambda: self.evidence.value
        manifest = SeedManifest("runtime", GRAPH, self.compiled.name, paths)
        bridge = capture_native_bindings(self.compiled, manifest,
            artifact_digest=digest({"fixture": "native-artifact"}),
            dependency=AppDependencyContract("fixture", "1"), evidence=self.evidence,
            compiler_build="fixture", team_catalog=self.catalog)

        def reviewed(source, parts):
            return InstructionReview(
                "sha256:" + hashlib.sha256(source.encode()).hexdigest(),
                InstructionTemplate.from_json({"parts": parts}))

        self.bridge = replace(bridge, contracts=replace(bridge.contracts, instruction_reviews={
            "profile-id": reviewed("Use worker/procedure", [
                {"kind": "Text", "text": "Use "}, {"kind": "NodeRef", "target_id": "skill-id"}]),
            "skill-id": reviewed("Original skill", [{"kind": "Text", "text": "Original skill"}]),
        }))
        initial = bootstrap_graph(self.compiled, dataset="runtime",
            config=GraphRuntimeConfig("shadow"), manifest=manifest, contracts=self.bridge.contracts)
        self.schema = json.loads((Path(contexture.__file__).parent.parent /
            "spec/managed/schemas/managed.schema.json").read_text())
        self.journal_path = self.sql.relational.path.parent / "team-graph-journal"
        self.journal = self.enterContext(FileJournal.open(self.journal_path, schema=self.schema))
        self.owner = self.make_owner()
        seed = {"schema": "contexture.bootstrap/v1", "graph_id": GRAPH,
            "expected_revision": "0", "seed": {"inline": initial.plan.definition.as_json()},
            "idempotency_key": "seed", "approval_ref": "seed-approval",
            "reason": "Explicit test seed", "correlation_id": "seed"}
        self.owner.commit_bootstrap(self.owner.preview_bootstrap(seed, expires_at=LATER))
        self.host.seed = False
        self.provider = NativeGraphProvider(graph_id=GRAPH, bridge=self.bridge)
        self.sources = Sources(self.host, self.bridge.contracts.node_extensions)
        self.bind_authoring()
        self.team = TeamApplication(self.catalog, SqlDraftRepository(factory=self.sql.relational),
            actor=lambda: TeamActor("actor", permissions=frozenset(self.permissions)),
            clock=lambda: self.host.now, draft_id=lambda: "draft-test",
            managed_authoring=self.authoring)
        holder.team_api = self.team

    def make_owner(self):
        return GraphOwner(self.journal, identities=self.host, admission=self.host,
            authority_fence=self.host, approvals=self.host, clock=lambda: self.host.now,
            projections={PROJECTION_NAME: release_projection()})

    def bind_authoring(self):
        self.releases = ReleaseIntentCoordinator(self.owner, manifests=self.provider)
        self.authoring = NativeTeamAuthoring(owner=self.owner, provider=self.provider,
            releases=self.releases, sources=self.sources)

    def reopen(self):
        self.owner.close()
        self.journal.close()
        self.journal = self.enterContext(FileJournal.open(self.journal_path, schema=self.schema))
        self.owner = self.make_owner()
        self.bind_authoring()
        self.team.managed_authoring = self.authoring

    def tearDown(self):
        self.owner.close()

    def create(self):
        return self.team.create_draft(kind="skill-change", title="Reviewed Skill", reason="Fixture",
            name="worker", target_scope="resource", body="description: Reviewed Skill\n")

    def proposal(self, *, commands=None, epoch="0"):
        draft = self.team.get_draft("draft-test")["draft"]
        envelope = {"schema": "contexture.transaction/v1", "graph_id": GRAPH,
            "base_revision": "1", "idempotency_key": "team-change",
            "reason": "Explicit reviewed native proposal", "correlation_id": "team-decision",
            "commands": commands or [
                {"op": "create_node", "node": {"node_id": "new-skill-id", "kind": "skill",
                    "name": "new-program", "description": "New accepted Skill",
                    "instruction_template": {"parts": [{"kind": "Text", "text": "New accepted program"}]}}},
                {"op": "attach_node", "node_id": "new-skill-id",
                    "target": {"parent_id": "profile-id", "slot": "skills", "position": 1}},
            ]}
        proposal = GraphProposal("proposal", digest(draft_subject(draft)), envelope,
            self.sources.source, self.sources.identities, self.sources.version,
            "service", epoch, "team-release", LATER,
            {"fixture_only": True, "taskset": "explicit-review", "outcome": "reviewed"})
        self.sources.proposals["proposal"] = proposal
        return proposal

    def review(self, **kwargs):
        self.create()
        self.proposal(**kwargs)
        return self.team.review_draft_graph(draft_id="draft-test", proposal_id="proposal")["review"]

    def approve(self, review):
        self.host.grants["graph-approval"] = review["subject_digest"]
        self.host.grants["release-approval"] = review["release_digest"]
        return self.team.decide_draft(draft_id="draft-test", decision="approve",
            reviewed_digest=review["review_digest"], approval_ref="graph-approval",
            release_approval_ref="release-approval")

    async def serving(self):
        await self.enterAsyncContext(self.bridge.channels.lifespan())
        host = self.host

        class Authority:
            async def verify(self, request):
                return AdmissionDecision(host.allowed, host.epoch,
                                         frozenset(request.current_index.definition.nodes))

        coordinator = LocalServingCoordinator(self.owner, graph_id=GRAPH, target_id="service",
            instance_id="fixture", boot_id=THIRD, provider=self.provider)
        runtime = ManagedRuntime(coordinator, contexts=self.host,
            authority=Authority(), adapters=self.bridge.execution)
        self.addAsyncCleanup(coordinator.shutdown)
        return coordinator, runtime

    def seed_release(self):
        snapshot = self.owner.read(GRAPH)
        plan = self.provider.compile(snapshot)
        request = ReleaseRequest.from_json({"schema": "contexture.release-request/v1",
            "graph_id": GRAPH, "target_id": "service", "revision": snapshot.revision,
            "definition_digest": snapshot.definition_digest,
            "manifest_digest": plan.manifest.manifest_digest,
            "expected_desired_epoch": "0", "idempotency_key": "initial-release",
            "policy": "exact", "reason": "Explicit seed release"})
        self.host.grants["initial-approval"] = request.digest()
        self.releases.request({**request.as_json(), "approval_ref": "initial-approval"})

    def reference(self, generation, identity):
        return str(ManagedReference(GRAPH, generation, identity))

    def current_catalog(self):
        return CatalogEvidence(self.evidence.value.context, self.evidence.value.selection)

    async def test_skill_decision_exact_native_commit_two_generations_and_reader(self):
        coordinator, runtime = await self.serving()
        self.seed_release()
        self.assertEqual((await coordinator.prepare(attempt_id=GENERATION_ONE,
            generation_id=GENERATION_ONE)).status, "local_observed")
        async with runtime.request() as old:
            original = await old.invoke_read_only(self.reference(GENERATION_ONE, "reader-id"))
            created = wire(await old.invoke(self.reference(GENERATION_ONE, "create-id"), {
                "kind": "skill-change", "title": "Reviewed Skill", "reason": "Fixture",
                "name": "worker", "target_scope": "resource", "body": "description: Reviewed Skill\n"}))
            self.assertTrue(created["ok"])
            self.proposal(epoch="1")
            review = wire(await old.invoke(self.reference(GENERATION_ONE, "review-id"),
                {"draft_id": "draft-test", "proposal_id": "proposal"}))
            review = review["review"]
            self.host.grants.update({"graph-approval": review["subject_digest"],
                                     "release-approval": review["release_digest"]})
            approved = wire(await old.invoke(self.reference(GENERATION_ONE, "decide-id"), {
                "draft_id": "draft-test", "decision": "approve",
                "reviewed_digest": review["review_digest"], "approval_ref": "graph-approval",
                "release_approval_ref": "release-approval"}))
            self.assertEqual(approved["draft"]["graph"]["outbox"], "pending")
            self.assertEqual(self.owner.read(GRAPH).revision, "1")
            requested = wire(await old.invoke(self.reference(GENERATION_ONE, "dispatch-id"),
                {"draft_id": "draft-test"}))
            self.assertTrue(requested["native"]["committed"])
            self.assertTrue(requested["native"]["requested"])
            self.assertTrue(requested["native"]["desired"])
            self.assertEqual(requested["native"]["observed_history"], [])
            self.evidence.value = replace(self.evidence.value,
                selection=self.evidence.value.selection | {"new-skill-id"})
            self.assertEqual((await coordinator.prepare(attempt_id=GENERATION_TWO,
                generation_id=GENERATION_TWO)).status, "local_observed")
            self.assertEqual(await old.invoke_read_only(self.reference(GENERATION_ONE, "reader-id")), original)
        async with runtime.request() as current:
            with self.assertRaises(GraphError):
                await current.invoke_read_only(self.reference(GENERATION_ONE, "reader-id"))
            result = wire(await current.invoke_read_only(self.reference(GENERATION_TWO, "reader-id")))
            self.assertEqual(result["programs"]["new-skill-id"], "New accepted program")
            opened = wire(await current.open(self.reference(GENERATION_TWO, "new-skill-id")))
            self.assertEqual(opened["instructions"], "New accepted program")
            status = wire(await current.invoke_read_only(self.reference(GENERATION_TWO, "status-id"),
                {"draft_id": "draft-test"}))
            self.assertEqual(len(status["native"]["observed_history"]), 1)
            self.assertIsNone(status["native"]["worker_adopted"])
            self.assertIsNone(status["native"]["verified"])
        self.assertEqual(self.owner.read(GRAPH).revision, "2")
        self.assertEqual(self.owner.read(GRAPH).definition_digest, review["preview"]["candidate_digest"])

    async def test_role_rename_type_impact_preserves_business_profile_id(self):
        review = self.review(commands=[{"op": "rename_node", "node_id": "profile-id",
                                       "new_name": "renamed-worker"}])
        original = wire(thaw_json(
            self.owner.read(GRAPH).definition.nodes["profile-id"].extensions[PROFILE_EXTENSION]))
        self.approve(review)
        self.team.dispatch_draft_graph(draft_id="draft-test")
        coordinator, runtime = await self.serving()
        self.assertEqual((await coordinator.prepare(attempt_id=GENERATION_TWO,
            generation_id=GENERATION_TWO)).status, "local_observed")
        async with self.catalog.request(runtime, current=self.current_catalog):
            unresolved = self.team.resolve_project_types(["renamed-worker"])
            resolved = self.team.resolve_project_types(["worker"])
            self.assertFalse(unresolved["complete"])
            self.assertTrue(resolved["complete"])
            profile = self.catalog.profiles()[0]
            self.assertEqual(profile.name, original["profile_id"])
            assert profile.graph_version is not None
            self.assertEqual(profile.graph_version.node_id, "profile-id")

    async def test_duplicate_dispatch_and_process_restart_use_original_receipts(self):
        review = self.review()
        self.approve(review)
        first = self.team.dispatch_draft_graph(draft_id="draft-test")
        watermark = self.journal.watermark
        self.reopen()
        self.host.now = "2026-11-06T02:00:00Z"
        second = self.team.dispatch_draft_graph(draft_id="draft-test")
        self.assertEqual(first, second)
        self.assertEqual(self.journal.watermark, watermark)
        self.assertNotIn("prepared", json.dumps(self.team.get_draft("draft-test")))

    async def test_unknown_commit_reopens_queries_receipt_without_duplicate_facts(self):
        review = self.review()
        self.approve(review)
        commit = self.authoring.commit

        def unknown(*args, **kwargs):
            commit(*args, **kwargs)
            raise GraphError("commit_unknown", "Fixture response lost after durable append")

        with patch.object(self.authoring, "commit", side_effect=unknown), self.assertRaises(GraphError):
            self.team.dispatch_draft_graph(draft_id="draft-test")
        self.assertEqual(self.team.get_draft("draft-test")["draft"]["graph"]["outbox"], "pending")
        self.assertEqual(self.owner.read(GRAPH).revision, "2")
        watermark = int(self.journal.watermark)
        self.reopen()
        result = self.team.dispatch_draft_graph(draft_id="draft-test")
        self.assertEqual(result["outbox"], "requested")
        self.assertEqual(int(self.journal.watermark), watermark + 1)
        self.assertEqual(self.owner.read(GRAPH).revision, "2")

    async def test_crash_after_commit_before_team_sql_receipt_recovers(self):
        review = self.review()
        self.approve(review)
        with (patch.object(self.team.drafts, "save", side_effect=OSError("Fixture process crash")),
              self.assertRaises(OSError)):
            self.team.dispatch_draft_graph(draft_id="draft-test")
        self.assertEqual(self.owner.read(GRAPH).revision, "2")
        self.assertEqual(self.team.get_draft("draft-test")["draft"]["graph"]["outbox"], "pending")
        self.reopen()
        self.assertEqual(self.team.dispatch_draft_graph(draft_id="draft-test")["outbox"], "requested")
        self.assertEqual(self.owner.read(GRAPH).revision, "2")

    async def test_crash_after_release_before_team_sql_receipt_recovers(self):
        review = self.review()
        self.approve(review)
        save = self.team.drafts.save
        calls = []

        def crash(rows):
            calls.append(True)
            if len(calls) == 2:
                raise OSError("Fixture crash after release append")
            save(rows)

        with patch.object(self.team.drafts, "save", side_effect=crash), self.assertRaises(OSError):
            self.team.dispatch_draft_graph(draft_id="draft-test")
        self.assertEqual(self.team.get_draft("draft-test")["draft"]["graph"]["outbox"], "committed")
        watermark = self.journal.watermark
        self.reopen()
        self.host.now = "2026-11-06T02:00:00Z"
        result = self.team.dispatch_draft_graph(draft_id="draft-test")
        self.assertEqual(result["outbox"], "requested")
        self.assertEqual(self.journal.watermark, watermark)

    async def test_no_review_no_authority_no_effects(self):
        self.create()
        before = self.journal.watermark
        with self.assertRaises(ValueError):
            self.team.decide_draft(draft_id="draft-test", decision="approve")
        self.assertEqual(self.journal.watermark, before)
        self.assertEqual(self.counter, [])
        self.assertEqual(self.team.get_draft("draft-test")["draft"]["status"], "pending")

    async def test_wrong_digest_and_absent_approval_refuse_before_effects(self):
        review = self.review()
        before = self.journal.watermark
        with self.assertRaises(GraphError):
            self.team.decide_draft(draft_id="draft-test", decision="approve",
                reviewed_digest=digest("wrong"), approval_ref="missing", release_approval_ref="missing")
        with self.assertRaises(GraphError):
            self.team.decide_draft(draft_id="draft-test", decision="approve",
                reviewed_digest=review["review_digest"], approval_ref="missing",
                release_approval_ref="missing")
        self.assertEqual(self.journal.watermark, before)
        self.assertEqual(self.counter, [])

    async def test_stale_source_registry_identity_policy_and_body_refuse(self):
        review = self.review()
        before = self.journal.watermark
        changes = (
            ("source", lambda: setattr(self.sources, "source", digest("changed"))),
            ("identity", lambda: setattr(self.sources, "identities", digest("changed"))),
            ("version", lambda: setattr(self.sources, "version", "team-business-v3")),
            ("policy", lambda: setattr(self.host, "epoch", "2")),
            ("registry", lambda: setattr(self.provider, "bridge", replace(self.bridge,
                contracts=replace(self.bridge.contracts, registry=RegistryGeneration(
                    build="changed", registrations=self.bridge.contracts.registry.registrations.values()))))),
        )
        for label, change in changes:
            with self.subTest(fence=label):
                source, identity, version, epoch, bridge = (
                    self.sources.source, self.sources.identities, self.sources.version,
                    self.host.epoch, self.provider.bridge)
                change()
                with self.assertRaises(GraphError):
                    self.approve(review)
                self.sources.source, self.sources.identities, self.sources.version = source, identity, version
                self.host.epoch, self.provider.bridge = epoch, bridge
        rows = self.team.drafts.rows()
        rows[0]["body"] += "changed: true\n"
        self.team.drafts.save(rows)
        with self.assertRaises(GraphError):
            self.approve(review)
        self.assertEqual(self.journal.watermark, before)
        self.assertEqual(self.counter, [])

    async def test_current_permission_revoked_before_dispatch(self):
        review = self.review()
        self.approve(review)
        before = self.journal.watermark
        self.permissions.clear()
        with self.assertRaises(PermissionError):
            self.team.dispatch_draft_graph(draft_id="draft-test")
        self.permissions.add("team.govern")
        self.host.allowed = False
        with self.assertRaises(GraphError):
            self.team.dispatch_draft_graph(draft_id="draft-test")
        self.assertEqual(self.journal.watermark, before)
        self.assertEqual(self.counter, [])

    async def test_approval_revoked_or_expired_before_commit_refuses(self):
        review = self.review()
        self.approve(review)
        before = self.journal.watermark
        self.host.revoked.add("graph-approval")
        with self.assertRaises(GraphError):
            self.team.dispatch_draft_graph(draft_id="draft-test")
        self.host.revoked.clear()
        self.host.now = "2026-11-06T02:00:00Z"
        with self.assertRaises(GraphError):
            self.team.dispatch_draft_graph(draft_id="draft-test")
        self.assertEqual(self.journal.watermark, before)
        self.assertEqual(self.counter, [])

    async def test_stale_graph_cas_requires_new_review(self):
        review = self.review()
        self.approve(review)
        envelope = {"schema": "contexture.transaction/v1", "graph_id": GRAPH,
            "base_revision": "1", "idempotency_key": "other-operation", "reason": "Other approved operator",
            "correlation_id": "other", "commands": [{"op": "rename_node", "node_id": "profile-id",
                                                   "new_name": "other-worker"}]}
        preview = self.owner.preview(envelope, expires_at=LATER)
        self.host.grants["other-approval"] = preview.prepared.approval_subject_digest
        self.owner.commit(preview, approval_ref="other-approval")
        before = self.journal.watermark
        with self.assertRaises(GraphError):
            self.team.dispatch_draft_graph(draft_id="draft-test")
        self.assertEqual(self.journal.watermark, before)
        self.assertEqual(self.counter, [])

    async def test_failed_prepare_keeps_last_known_good_serving_generation(self):
        coordinator, runtime = await self.serving()
        self.seed_release()
        await coordinator.prepare(attempt_id=GENERATION_ONE, generation_id=GENERATION_ONE)
        async with runtime.request() as original:
            first = await original.invoke_read_only(self.reference(GENERATION_ONE, "reader-id"))
        review = self.review(epoch="1")
        self.approve(review)
        self.team.dispatch_draft_graph(draft_id="draft-test")
        with patch.object(self.provider, "prepare", side_effect=GraphError("binding_unavailable", "Fixture failure")):
            failed = await coordinator.prepare(attempt_id=GENERATION_TWO, generation_id=GENERATION_TWO)
        self.assertEqual(failed.status, "failed")
        async with runtime.request() as current:
            self.assertEqual(await current.invoke_read_only(self.reference(GENERATION_ONE, "reader-id")), first)
        self.assertEqual(self.team.draft_graph_status(draft_id="draft-test")["native"]["observed_history"], [])

    async def test_tool_retirement_refuses_old_reference_in_new_generation(self):
        coordinator, runtime = await self.serving()
        self.seed_release()
        await coordinator.prepare(attempt_id=GENERATION_ONE, generation_id=GENERATION_ONE)
        review = self.review(epoch="1", commands=[
            {"op": "delete_nodes", "targets": ["reader-id"], "policy": "reject_references",
             "deleted_ids": ["reader-id"], "disconnections": [
                 {"source_id": "profile-id", "target_id": "reader-id", "relation": "containment"}]},
        ])
        self.approve(review)
        self.team.dispatch_draft_graph(draft_id="draft-test")
        self.assertEqual((await coordinator.prepare(attempt_id=GENERATION_TWO,
            generation_id=GENERATION_TWO)).status, "local_observed")
        async with runtime.request() as current:
            with self.assertRaises(GraphError):
                await current.invoke_read_only(self.reference(GENERATION_ONE, "reader-id"))
            with self.assertRaises(GraphError):
                await current.invoke_read_only(self.reference(GENERATION_TWO, "reader-id"))
        self.assertEqual(self.counter, [])

    async def test_release_approval_expiry_does_not_forge_requested_or_observed(self):
        review = self.review()
        self.approve(review)
        self.host.revoked.add("release-approval")
        with self.assertRaises(GraphError):
            self.team.dispatch_draft_graph(draft_id="draft-test")
        status = self.team.draft_graph_status(draft_id="draft-test")
        self.assertEqual(status["outbox"], "committed")
        self.assertTrue(status["native"]["committed"])
        self.assertFalse(status["native"]["requested"])
        self.assertEqual(status["native"]["observed_history"], [])
        self.host.revoked.clear()
        self.assertEqual(self.team.dispatch_draft_graph(draft_id="draft-test")["outbox"], "requested")

    async def test_author_json_cannot_create_uncaptured_executable_tool(self):
        self.create()
        tool = self.owner.read(GRAPH).definition.nodes["reader-id"].as_json()
        tool.update(node_id="uncaptured-tool", name="uncaptured")
        binding = tool["binding"]
        assert isinstance(binding, dict)
        binding["binding_id"] = "not-in-native-registry"
        self.proposal(commands=[
            {"op": "create_node", "node": tool},
            {"op": "attach_node", "node_id": "uncaptured-tool",
             "target": {"parent_id": "profile-id", "slot": "tools", "position": 6}},
        ])
        before = self.journal.watermark
        with self.assertRaises(GraphError):
            self.team.review_draft_graph(draft_id="draft-test", proposal_id="proposal")
        self.assertEqual(self.journal.watermark, before)
        self.assertEqual(self.counter, [])

    async def test_durable_noop_receipt_is_not_replayed_as_a_graph_change(self):
        review = self.review(commands=[
            {"op": "rename_node", "node_id": "profile-id", "new_name": "worker"}])
        self.approve(review)
        first = self.team.dispatch_draft_graph(draft_id="draft-test")
        self.assertEqual(first["native"]["commit_receipt"]["status"], "noop")
        self.assertEqual(self.owner.read(GRAPH).revision, "1")
        watermark = self.journal.watermark
        self.reopen()
        self.assertEqual(first, self.team.dispatch_draft_graph(draft_id="draft-test"))
        self.assertEqual(self.journal.watermark, watermark)

    async def test_human_http_uses_same_team_public_api_and_refuses_extra_inputs(self):
        review = self.review()
        self.host.grants.update({"graph-approval": review["subject_digest"],
                                 "release-approval": review["release_digest"]})
        principal = Principal(subject="actor", issuer="fixture")

        async def authenticate(request):
            return principal

        surface = ModuleRouteHttpApplication(cast(BearerAuthenticator, authenticate), self.holder,
            tuple(route for route in HUMAN_ROUTES if route.channel == "team_api"))

        async def request(path, body):
            messages = []

            async def receive():
                return {"type": "http.request", "body": json.dumps(body).encode(), "more_body": False}

            async def send(message):
                messages.append(message)

            self.assertTrue(await surface.try_handle({"method": "POST", "path": path,
                "headers": [], "query_string": b""}, receive, send))
            return messages[0]["status"], json.loads(messages[1]["body"])

        status, _ = await request("/v1/team/draft-graph/dispatch",
                                 {"draft_id": "draft-test", "commands": []})
        self.assertEqual(status, 422)
        status, decision = await request("/v1/team/draft-decision", {
            "draft_id": "draft-test", "decision": "approve",
            "reviewed_digest": review["review_digest"], "approval_ref": "graph-approval",
            "release_approval_ref": "release-approval"})
        self.assertEqual(status, 200)
        self.assertEqual(decision["draft"]["graph"]["outbox"], "pending")
        status, dispatched = await request("/v1/team/draft-graph/dispatch", {"draft_id": "draft-test"})
        self.assertEqual(status, 200)
        self.assertEqual(dispatched, self.team.draft_graph_status(draft_id="draft-test"))

    async def test_absent_port_and_parallel_expertcompose_writer_refuse(self):
        self.team.managed_authoring = None
        with self.assertRaises(ValueError):
            self.team.review_draft_graph(draft_id="draft-test", proposal_id="proposal")
        with self.assertRaises(ValueError):
            TeamApplication(self.catalog, self.team.drafts, self.team.actor, self.team.clock,
                            expertcompose=cast(ExpertComposeWriter, SimpleNamespace()),
                            managed_authoring=self.authoring)


if __name__ == "__main__":
    unittest.main()
