"""Business Profile IDs and material stay on the exact accepted generation."""

import asyncio
import hashlib
import json
import os
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import contexture
from contexture import Contexture, Skill, Tool
from contexture.application.managed import GraphOwner
from contexture.application.managed_releases import (
    PROJECTION_NAME,
    ReleaseIntentCoordinator,
    release_projection,
)
from contexture.application.managed_runtime import ManagedRuntime
from contexture.application.managed_serving import LocalServingCoordinator
from contexture.core.graph.bindings import AppDependencyContract
from contexture.core.graph.errors import GraphError
from contexture.core.graph.events import RevisionState
from contexture.core.graph.model import GraphDefinition, InstructionTemplate
from contexture.core.graph.policy import AdmissionDecision, VerifiedContext
from contexture.core.graph.references import ManagedReference
from contexture.core.principal import Principal
from contexture.server.application import compile_application
from contexture.server.managed_journal import FileJournal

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
    TEAM_EXTENSION,
    AcceptedTeamCatalog,
    CatalogEvidence,
    TeamGraphProjection,
    capture_profile_extensions,
)
from oc_app.capabilities.team.hands import EXTERNAL_AGENT, Hand
from oc_app.capabilities.team.profile import Profile
from oc_app.modules.team.api.types import HandDescriptor
from oc_app.modules.team.application.service import TeamActor, TeamApplication
from oc_app.tests.test_graph_bootstrap import LATER, Host
from oc_app.tests.test_graph_native import GENERATION_ONE, GENERATION_TWO


def fixture(reviewed=True, *, team_root=False):
    catalog = AcceptedTeamCatalog(
        (HandDescriptor("fixture-hand", "Fixture", "Test only"),)
    )
    host = Host()
    context = host.current()
    evidence = SimpleNamespace(
        value=NativeTransportEvidence(
            context,
            Principal(subject="actor", issuer="fixture"),
            frozenset({"profile-id", "skill-id", "tool-id"}),
        )
    )
    evidence.current = lambda: evidence.value

    class Drafts:
        def rows(self) -> list[dict]:
            return []

        def save(self, rows: list[dict]) -> None:
            raise AssertionError("Profile reads must not write drafts")

    team = TeamApplication(
        catalog,
        Drafts(),
        actor=lambda: TeamActor("actor", founder=True),
        clock=lambda: "2026-11-06T00:00:00Z",
    )

    class Inspect(Tool):
        def __init__(self):
            super().__init__(
                name="inspect", description="Inspect actual Team DTO", read_only=True
            )

        async def invoke(self):
            body = catalog.profile_body("worker")
            assert body is not None
            return {
                "roster": team.list_roster(),
                "types": team.resolve_project_types(["worker"]),
                "assignment": team.resolve_assignment("project", "worker"),
                "body": body.decode(),
            }

    class Worker(Profile):
        hand = Hand("fixture-hand", "Fixture", "Test only")

        def __init__(self):
            super().__init__(
                name="worker",
                description="Business Profile",
                instructions="Use worker/procedure",
                mutable=True,
                skills=[
                    Skill(
                        name="procedure",
                        description="Procedure",
                        instructions="Original skill",
                    )
                ],
                tools=[Inspect()],
            )

    from contexture import Role

    from oc_app.capabilities.team.role import Team

    class FixtureTeam(Team):
        def __init__(self):
            Role.__init__(self, name="accepted-group", description="Actual Team root",
                          instructions="Choose worker", mutable=True, children=(Worker(),))

    compiled = compile_application(Contexture(
        name="team-fixture", roots=(FixtureTeam,) if team_root else (Worker,)))
    prefix = "accepted-group/" if team_root else ""
    manifest = SeedManifest(
        "runtime",
        "oc.runtime.team-fixture",
        "team-fixture",
        (
            *((("accepted-group", "team-id"),) if team_root else ()),
            (prefix + "worker", "profile-id"),
            (prefix + "worker/procedure", "skill-id"),
            (prefix + "worker/inspect", "tool-id"),
        ),
    )
    bridge = capture_native_bindings(
        compiled,
        manifest,
        artifact_digest="sha256:" + "a" * 64,
        dependency=AppDependencyContract("fixture", "1"),
        evidence=evidence,
        compiler_build="fixture",
        team_catalog=catalog,
    )
    if reviewed:

        def review(source, parts):
            return InstructionReview(
                "sha256:" + hashlib.sha256(source.encode()).hexdigest(),
                InstructionTemplate.from_json({"parts": parts}),
            )

        contracts = replace(
            bridge.contracts,
            instruction_reviews={
                **({"team-id": review("Choose worker", [
                    {"kind": "Text", "text": "Choose "},
                    {"kind": "NodeRef", "target_id": "profile-id"},
                ])} if team_root else {}),
                "profile-id": review(
                    "Use worker/procedure",
                    [
                        {"kind": "Text", "text": "Use "},
                        {"kind": "NodeRef", "target_id": "skill-id"},
                    ],
                ),
                "skill-id": review(
                    "Original skill", [{"kind": "Text", "text": "Original skill"}]
                ),
            },
        )
        bridge = replace(bridge, contracts=contracts)
    shadow = bootstrap_graph(
        compiled,
        dataset="runtime",
        config=GraphRuntimeConfig("shadow"),
        manifest=manifest,
        contracts=bridge.contracts,
    )
    projection = TeamGraphProjection.build(
        shadow.plan,
        revision="1",
        generation_uuid=GENERATION_ONE,
        hands=catalog.hand_types,
    )
    return compiled, bridge, projection, catalog, evidence, host, team


class GraphTeamTests(unittest.IsolatedAsyncioTestCase):
    async def test_thread_reads_require_explicit_transfer_and_escaped_scope_closes(
        self,
    ):
        from contextvars import copy_context

        _, _, projection, catalog, evidence, _, team = fixture()
        current = lambda: CatalogEvidence(
            evidence.value.context, evidence.value.selection
        )
        escaped = []
        with catalog.bind(projection, evidence=current(), current=current):
            with self.assertRaises(GraphError) as failure:
                await asyncio.to_thread(catalog.profiles)
            self.assertEqual(failure.exception.code, "profile_scope_invalid")

            def read():
                escaped.append(copy_context())
                return team.resolve_assignment("project", "worker")

            value = await catalog.to_thread(read)
            self.assertEqual(value, team.resolve_assignment("project", "worker"))
            with self.assertRaises(GraphError):
                escaped[0].run(catalog.profiles)
            with self.assertRaises(GraphError):
                await asyncio.create_task(catalog.to_thread(read))
        with self.assertRaises(GraphError):
            catalog.profiles()

    async def test_thread_response_revocation_refuses_previously_read_equipment(self):
        _, _, projection, catalog, evidence, _, team = fixture()
        current = lambda: CatalogEvidence(
            evidence.value.context, evidence.value.selection
        )
        with catalog.bind(projection, evidence=current(), current=current):

            def read():
                value = team.resolve_assignment("project", "worker")
                evidence.value = replace(evidence.value, selection=frozenset())
                return value

            with self.assertRaises(GraphError) as failure:
                await catalog.to_thread(read)
            self.assertEqual(failure.exception.code, "permission_denied")

    async def test_cancelled_transfer_waits_for_real_thread_before_closing_scope(self):
        _, _, projection, catalog, evidence, _, team = fixture()
        current = lambda: CatalogEvidence(
            evidence.value.context, evidence.value.selection
        )
        entered, proceed, completed = (
            threading.Event(),
            threading.Event(),
            threading.Event(),
        )

        def read():
            entered.set()
            if not proceed.wait(10):
                raise TimeoutError("Test worker was not released")
            value = team.resolve_assignment("project", "worker")
            completed.set()
            return value

        async def parent():
            with catalog.bind(projection, evidence=current(), current=current):
                return await catalog.to_thread(read)

        task = asyncio.create_task(parent())
        try:
            self.assertTrue(await asyncio.to_thread(entered.wait, 5))
            task.cancel()
            await asyncio.sleep(0)
            task.cancel()
            await asyncio.sleep(0)
            self.assertFalse(task.done())
            self.assertFalse(completed.is_set())
        finally:
            proceed.set()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertTrue(completed.is_set())
        with self.assertRaises(GraphError):
            catalog.profiles()

    async def test_orchestrator_classification_follows_accepted_skill_members_not_seed(
        self,
    ):
        _, bridge, projection, catalog, _, _, _ = fixture()
        value = projection.plan.definition.as_json()
        nodes = value["nodes"]
        assert isinstance(nodes, list)
        skill = next(
            node
            for node in nodes
            if isinstance(node, dict) and node["node_id"] == "skill-id"
        )
        skill["name"] = "kanban-orchestrator"
        provider = NativeGraphProvider(
            graph_id=projection.plan.definition.graph_id, bridge=bridge
        )
        plan = provider.compile(
            RevisionState(GraphDefinition.from_json(value), revision="2")
        )
        projected = TeamGraphProjection.build(
            plan, revision="2", generation_uuid=GENERATION_TWO, hands=catalog.hand_types
        )
        self.assertFalse(projection.profiles[0].is_orchestrator)
        self.assertTrue(projected.profiles[0].is_orchestrator)
        skill["name"] = "ordinary-procedure"
        profile = next(
            node
            for node in nodes
            if isinstance(node, dict) and node["node_id"] == "profile-id"
        )
        profile["extensions"][PROFILE_EXTENSION]["is_orchestrator"] = True
        plan = provider.compile(
            RevisionState(GraphDefinition.from_json(value), revision="3")
        )
        projected = TeamGraphProjection.build(
            plan, revision="3", generation_uuid=GENERATION_TWO, hands=catalog.hand_types
        )
        self.assertFalse(projected.profiles[0].is_orchestrator)

    async def test_full_runtime_compiles_with_real_cold_services_and_one_catalog(self):
        from oc_app.bootstrap.application import app
        from oc_app.bootstrap.presentation import RUNTIME_PRESENTATION
        from oc_app.bootstrap.runtime import OcApplicationRuntime
        from oc_app.capabilities.team.declarations import hand_descriptors

        catalog = AcceptedTeamCatalog(hand_descriptors())
        with (
            tempfile.TemporaryDirectory(
                prefix="oc-real-managed-services-", dir="/tmp"
            ) as directory,
            patch.dict(
                os.environ,
                {
                    "OC_RUNTIME_PROFILE": "personal",
                    "OC_ACCOUNT_SESSION_SECRET": "managed-test-session-secret-32-bytes",
                    "OC_EXPERTCOMPOSE_URL": "",
                    "OC_EXPERTCOMPOSE_RELEASE_MANIFEST": "",
                },
                clear=False,
            ),
        ):

            class ConfiguredRuntime(OcApplicationRuntime):
                def __init__(self):
                    super().__init__(storage_root=directory, team_catalog=catalog)

            compiled = compile_application(replace(app, channels=ConfiguredRuntime))
            entries = tuple(compiled.index.walk())
            manifest = SeedManifest(
                "runtime",
                "oc.runtime.real-services",
                compiled.name,
                tuple(
                    (ref, f"runtime-node-{ordinal}")
                    for ordinal, (ref, _) in enumerate(entries)
                ),
                tuple(
                    f"runtime-publication-{ordinal}"
                    for ordinal in range(
                        len(compiled.prompts) + len(compiled.resources)
                    )
                ),
            )
            evidence = SimpleNamespace(current=lambda: None)
            bridge = capture_native_bindings(
                compiled,
                manifest,
                artifact_digest="sha256:" + "b" * 64,
                dependency=AppDependencyContract("real-services-test", "1"),
                evidence=evidence,
                compiler_build="real-services-test",
                locale=RUNTIME_PRESENTATION.default_locale,
                team_catalog=catalog,
            )
            shadow = bootstrap_graph(
                compiled,
                dataset="runtime",
                config=GraphRuntimeConfig("shadow"),
                manifest=manifest,
                contracts=bridge.contracts,
            )
            projection = TeamGraphProjection.build(
                shadow.plan,
                revision="1",
                generation_uuid=GENERATION_ONE,
                hands=catalog.hand_types,
            )
            self.assertTrue(compiled.index.is_bound)
            self.assertEqual(len(entries), len(shadow.plan.definition.nodes))
            self.assertEqual(len(bridge.execution), len(shadow.plan.bindings))
            self.assertEqual(
                len(projection.profiles),
                sum(isinstance(node, Profile) for _, node in entries),
            )
            self.assertTrue(shadow.pending_instruction_reviews)
            self.assertFalse(bridge.channels.active)
            self.assertEqual(bridge.channels.borrowers, 0)
            runtime_handle = compiled.index.channels
            assert isinstance(runtime_handle, ConfiguredRuntime)
            self.assertIs(runtime_handle.services.team_api.catalog, catalog)
            self.assertFalse(
                runtime_handle.services.storage_runtime.relational.path.exists()
            )

    async def test_external_business_hand_does_not_become_an_installed_runtime(self):
        _, bridge, projection, catalog, _, _, _ = fixture()
        value = projection.plan.definition.as_json()
        nodes = value["nodes"]
        assert isinstance(nodes, list)
        node = next(
            node
            for node in nodes
            if isinstance(node, dict) and node["node_id"] == "profile-id"
        )
        node["extensions"][PROFILE_EXTENSION]["hand"] = EXTERNAL_AGENT.name
        provider = NativeGraphProvider(
            graph_id=projection.plan.definition.graph_id, bridge=bridge
        )
        accepted = GraphDefinition.from_json(value)
        plan = provider.compile(RevisionState(accepted, revision="2"))
        projected = TeamGraphProjection.build(
            plan, revision="2", generation_uuid=GENERATION_TWO, hands=catalog.hand_types
        )
        self.assertEqual(projected.profiles[0].hand, EXTERNAL_AGENT.name)
        self.assertNotIn(EXTERNAL_AGENT.name, {hand.name for hand in projected.hands})
        node["extensions"][PROFILE_EXTENSION]["hand"] = "unregistered-runtime"
        plan = provider.compile(
            RevisionState(GraphDefinition.from_json(value), revision="3")
        )
        with self.assertRaises(GraphError) as failure:
            TeamGraphProjection.build(
                plan,
                revision="3",
                generation_uuid=GENERATION_TWO,
                hands=catalog.hand_types,
            )
        self.assertEqual(failure.exception.code, "profile_contract_invalid")

    async def test_complete_real_declaration_profile_metadata_uses_the_same_index(self):
        from contexture.server.application import compile_disclosure_parts

        from oc_app.bootstrap.application import app
        from oc_app.capabilities.team.declarations import (
            hand_descriptors,
            profile_descriptor,
        )
        from oc_app.capabilities.team.role import Team

        compiled = compile_disclosure_parts(
            name=app.name,
            roots=app.roots,
            prompt_roots=app.prompt_roots,
            prompts=app.prompts,
            presentation=app.presentation,
        )
        entries = tuple(compiled.index.walk())
        manifest = SeedManifest(
            "runtime",
            "oc.runtime.inventory",
            compiled.name,
            tuple(
                (ref, f"inventory-node-{ordinal}")
                for ordinal, (ref, _) in enumerate(entries)
            ),
            tuple(
                f"inventory-prompt-{ordinal}"
                for ordinal in range(len(compiled.prompts))
            ),
        )
        metadata = capture_profile_extensions(compiled, manifest)
        profiles = [(ref, node) for ref, node in entries if isinstance(node, Profile)]
        identity_map = dict(manifest.node_ids)
        profile_metadata = {identity: value for identity, value in metadata.items()
                            if PROFILE_EXTENSION in value}
        team_metadata = {identity: value for identity, value in metadata.items()
                         if TEAM_EXTENSION in value}
        team_roots = [(ref, node) for ref, node in entries if isinstance(node, Team)]
        self.assertEqual(len(profiles), 39)
        self.assertEqual(len(profile_metadata), 39)
        self.assertEqual(set(profile_metadata), {identity_map[ref] for ref, _ in profiles})
        self.assertEqual(len(team_roots), 1)
        self.assertEqual(len(team_metadata), 1)
        self.assertEqual(set(team_metadata), {identity_map[ref] for ref, _ in team_roots})
        self.assertEqual(set(metadata), set(profile_metadata) | set(team_metadata))
        for ref, _ in team_roots:
            self.assertEqual(metadata[identity_map[ref]], {
                TEAM_EXTENSION: {"schema": "oc.team-root/v1"},
            })
        hand_ids = {hand.name for hand in hand_descriptors()}
        external = 0
        for ref, node in profiles:
            descriptor = profile_descriptor(node)
            captured = metadata[identity_map[ref]][PROFILE_EXTENSION]
            self.assertIsInstance(captured, dict)
            assert isinstance(captured, dict)
            self.assertEqual(captured["profile_id"], descriptor.name)
            self.assertEqual(captured["hand"], descriptor.hand)
            self.assertEqual(
                captured["mcp_bindings"],
                [binding.to_dict() for binding in descriptor.mcp_bindings],
            )
            self.assertIn(descriptor.hand, hand_ids | {EXTERNAL_AGENT.name})
            self.assertLessEqual(set(descriptor.fallback_hands), hand_ids)
            self.assertEqual(
                descriptor.skills, tuple(sorted(skill.name for skill in node.skills))
            )
            external += descriptor.hand == EXTERNAL_AGENT.name
        self.assertGreater(external, 0)
        self.assertNotIn(EXTERNAL_AGENT.name, hand_ids)

    async def test_actual_native_profile_metadata_not_second_roster_and_exact_versioned_type_resolution(
        self,
    ):
        compiled, _, projection, catalog, evidence, _, team = fixture()
        current = lambda: CatalogEvidence(
            evidence.value.context, evidence.value.selection
        )
        with catalog.bind(projection, evidence=current(), current=current):
            profile = catalog.profiles()[0]
            assert profile.graph_version is not None
            self.assertEqual(profile.name, "worker")
            self.assertEqual(profile.skills, ("procedure",))
            self.assertEqual(profile.graph_version.node_id, "profile-id")
            self.assertEqual(profile.graph_version.generation_uuid, GENERATION_ONE)
            self.assertEqual(
                profile.graph_version.manifest_digest,
                projection.plan.manifest.manifest_digest,
            )
            self.assertEqual(
                team.resolve_project_types(["worker"])["required_roles"][0][
                    "capability_ref"
                ],
                profile.graph_version.reference,
            )
            self.assertEqual(
                team.resolve_assignment("project", "worker")["profile"][
                    "graph_version"
                ],
                profile.graph_version.to_dict(),
            )
            self.assertEqual(
                catalog.profile_body("worker"),
                (
                    "Use '"
                    + str(
                        ManagedReference(
                            "oc.runtime.team-fixture", GENERATION_ONE, "skill-id"
                        )
                    )
                    + "'"
                ).encode(),
            )
            self.assertEqual(catalog.skill_body("skill-id"), b"Original skill")
        authored = dict(compiled.index.walk())["worker"]
        assert isinstance(authored, Profile)
        self.assertEqual(authored.instructions, "Use worker/procedure")
        with self.assertRaises(GraphError):
            catalog.profiles()

    async def test_scope_is_task_local_closed_current_and_attenuated_not_permission(
        self,
    ):
        _, _, projection, catalog, evidence, _, _ = fixture()
        current = lambda: CatalogEvidence(
            evidence.value.context, evidence.value.selection
        )
        with catalog.bind(projection, evidence=current(), current=current):

            async def child():
                with self.assertRaises(GraphError):
                    catalog.profiles()

            await asyncio.create_task(child())
            evidence.value = replace(
                evidence.value, selection=frozenset({"profile-id", "tool-id"})
            )
            self.assertEqual(catalog.profiles(), ())
            evidence.value = replace(evidence.value, selection=frozenset({"tool-id"}))
            self.assertEqual(catalog.profiles(), ())
            evidence.value = replace(
                evidence.value,
                context=VerifiedContext("actor", "tenant", "2", frozenset()),
            )
            with self.assertRaises(GraphError):
                catalog.profiles()
        with self.assertRaises(GraphError):
            catalog.hands()

    async def test_literal_material_without_explicit_review_refuses_not_source_fallback(
        self,
    ):
        _, _, projection, catalog, evidence, _, _ = fixture(reviewed=False)
        current = lambda: CatalogEvidence(
            evidence.value.context, evidence.value.selection
        )
        with catalog.bind(projection, evidence=current(), current=current):
            with self.assertRaises(GraphError) as failure:
                catalog.profile_body("worker")
            self.assertEqual(failure.exception.code, "instruction_review_required")

    async def test_real_journal_release_two_native_generations_keep_business_id_and_frozen_profile(
        self,
    ):
        _, bridge, initial, catalog, evidence, host, team = fixture()
        current = lambda: CatalogEvidence(
            evidence.value.context, evidence.value.selection
        )
        schema = json.loads(
            (
                Path(contexture.__file__).parent.parent
                / "spec/managed/schemas/managed.schema.json"
            ).read_text()
        )

        class Authority:
            async def verify(self, request):
                return AdmissionDecision(
                    True,
                    host.current().authority_revision,
                    frozenset(request.current_index.definition.nodes),
                )

        with (
            tempfile.TemporaryDirectory(
                prefix="oc-team-generation-", dir="/tmp"
            ) as directory,
            FileJournal.open(Path(directory) / "store", schema=schema) as journal,
        ):
            owner = GraphOwner(
                journal,
                identities=host,
                admission=host,
                authority_fence=host,
                approvals=host,
                clock=lambda: "2026-11-06T00:00:00Z",
                projections={PROJECTION_NAME: release_projection()},
            )
            seed = {
                "schema": "contexture.bootstrap/v1",
                "graph_id": "oc.runtime.team-fixture",
                "expected_revision": "0",
                "seed": {"inline": initial.plan.definition.as_json()},
                "approval_ref": "approved",
                "idempotency_key": "seed",
                "reason": "Explicit approved fixture",
                "correlation_id": "trace",
            }
            owner.commit_bootstrap(owner.preview_bootstrap(seed, expires_at=LATER))
            provider = NativeGraphProvider(
                graph_id="oc.runtime.team-fixture", bridge=bridge
            )
            intents = ReleaseIntentCoordinator(owner, manifests=provider)

            def release(epoch):
                snapshot = owner.read("oc.runtime.team-fixture")
                plan = provider.compile(snapshot)
                return intents.request(
                    {
                        "schema": "contexture.release-request/v1",
                        "graph_id": "oc.runtime.team-fixture",
                        "target_id": "service",
                        "revision": snapshot.revision,
                        "definition_digest": snapshot.definition_digest,
                        "manifest_digest": plan.manifest.manifest_digest,
                        "expected_desired_epoch": str(epoch),
                        "idempotency_key": "release-" + str(epoch),
                        "policy": "exact",
                        "reason": "Fixture release",
                        "approval_ref": "approved",
                    }
                )

            async with bridge.channels.lifespan():
                coordinator = LocalServingCoordinator(
                    owner,
                    graph_id="oc.runtime.team-fixture",
                    target_id="service",
                    instance_id="fixture",
                    boot_id=GENERATION_TWO,
                    provider=provider,
                )
                runtime = ManagedRuntime(
                    coordinator,
                    contexts=host,
                    authority=Authority(),
                    adapters=bridge.execution,
                )
                try:
                    release(0)
                    await coordinator.prepare(
                        attempt_id=GENERATION_ONE, generation_id=GENERATION_ONE
                    )
                    reference = str(
                        ManagedReference(
                            "oc.runtime.team-fixture", GENERATION_ONE, "tool-id"
                        )
                    )
                    async with (
                        runtime.request() as old,
                        catalog.request(runtime, current=current),
                    ):
                        first = await old.invoke_read_only(reference)
                        assert isinstance(first, dict)
                        held = team.resolve_assignment("project", "worker")
                        self.assertEqual(held, first["assignment"])
                        transaction = {
                            "schema": "contexture.transaction/v1",
                            "graph_id": "oc.runtime.team-fixture",
                            "base_revision": "1",
                            "idempotency_key": "rename",
                            "reason": "Approved display rename",
                            "approval_ref": "approved",
                            "correlation_id": "rename-trace",
                            "commands": [
                                {
                                    "op": "rename_node",
                                    "node_id": "profile-id",
                                    "new_name": "renamed-worker",
                                },
                                {
                                    "op": "create_node",
                                    "node": {
                                        "node_id": "extra-id",
                                        "kind": "skill",
                                        "name": "extra",
                                        "description": "Accepted Skill",
                                        "instruction_template": {
                                            "parts": [
                                                {
                                                    "kind": "Text",
                                                    "text": "New accepted Skill program",
                                                }
                                            ]
                                        },
                                    },
                                },
                                {
                                    "op": "attach_node",
                                    "node_id": "extra-id",
                                    "target": {
                                        "parent_id": "profile-id",
                                        "slot": "skills",
                                        "position": 1,
                                    },
                                },
                            ],
                        }
                        owner.commit(owner.preview(transaction, expires_at=LATER))
                        release(1)
                        await coordinator.prepare(
                            attempt_id=GENERATION_TWO, generation_id=GENERATION_TWO
                        )
                        evidence.value = replace(
                            evidence.value,
                            selection=evidence.value.selection | {"extra-id"},
                        )
                        retained = await old.invoke_read_only(reference)
                        self.assertEqual(retained, first)
                        self.assertEqual(
                            team.resolve_assignment("project", "worker"), held
                        )
                    with self.assertRaises(GraphError):
                        catalog.profiles()
                    async with (
                        runtime.request() as new,
                        catalog.request(runtime, current=current),
                    ):
                        second = await new.invoke_read_only(
                            str(
                                ManagedReference(
                                    "oc.runtime.team-fixture", GENERATION_TWO, "tool-id"
                                )
                            )
                        )
                        assert isinstance(second, dict)
                        self.assertEqual(
                            team.resolve_assignment("project", "worker"),
                            second["assignment"],
                        )
                        self.assertEqual(second["roster"]["roles"][0]["name"], "worker")
                        self.assertEqual(
                            second["assignment"]["profile"]["graph_version"][
                                "revision"
                            ],
                            "2",
                        )
                        self.assertEqual(
                            second["assignment"]["profile"]["graph_version"][
                                "generation_uuid"
                            ],
                            GENERATION_TWO,
                        )
                        self.assertEqual(
                            second["assignment"]["profile"]["skills"],
                            ["extra", "procedure"],
                        )
                        self.assertEqual(
                            first["assignment"]["profile"]["skills"], ["procedure"]
                        )
                        opened = await new.open(
                            str(
                                ManagedReference(
                                    "oc.runtime.team-fixture",
                                    GENERATION_TWO,
                                    "extra-id",
                                )
                            )
                        )
                        self.assertEqual(
                            opened["instructions"], "New accepted Skill program"
                        )
                        self.assertNotEqual(second["body"], first["body"])
                        self.assertEqual(
                            first["assignment"]["profile"]["graph_version"]["revision"],
                            "1",
                        )
                        self.assertEqual(
                            owner.read("oc.runtime.team-fixture")
                            .definition.nodes["profile-id"]
                            .name,
                            "renamed-worker",
                        )
                finally:
                    await coordinator.shutdown()
                    owner.close()
        self.assertEqual(bridge.channels.borrowers, 0)
        with self.assertRaises(GraphError):
            catalog.profiles()

    async def test_business_identity_change_cannot_hide_inside_ordinary_graph_metadata(
        self,
    ):
        _, bridge, projection, _, _, _, _ = fixture()
        payload = projection.plan.definition.as_json()
        nodes = payload["nodes"]
        assert isinstance(nodes, list)
        node = next(node for node in nodes if node["node_id"] == "profile-id")
        node["extensions"]["one-creator:profile"]["profile_id"] = (
            "different-business-id"
        )
        snapshot = RevisionState(GraphDefinition.from_json(payload), "2")
        provider = NativeGraphProvider(
            graph_id="oc.runtime.team-fixture", bridge=bridge
        )
        with self.assertRaises(GraphError) as failure:
            provider.compile(snapshot)
        self.assertEqual(failure.exception.code, "profile_identity_migration_required")
