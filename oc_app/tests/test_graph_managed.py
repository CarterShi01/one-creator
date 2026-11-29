"""Production managed composition (P1): seed -> serve -> change -> hot release.

Uses the real cold-compiled OC Runtime, the reviewed seed
manifest, the production OCHostPolicy and the native bridge. Only request
identities are constructed here (as an authenticated transport would).
No business Tool is invoked.
"""

import os
import tempfile
import json
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

from contexture.core.graph.errors import GraphError
from contexture.core.graph.references import ManagedReference
from contexture.core.principal import Principal, bound

from oc_app.bootstrap.graph_managed import (
    ManagedGraphSettings,
    ManagedOCGraph,
    load_seed_manifest,
)
from oc_app.bootstrap.graph_policy import OCHostPolicy, later, utc_now
from oc_app.platform.invocation.principal import caller_from_principal
from oc_app.tests.test_runtime_instruction_reviews import cold_runtime

FOUNDER = Principal(subject="founder", scopes=frozenset({"oc:founder"}), claims={"founder": True})
AGENT = Principal(subject="agent-dev", claims={"credential_kind": "hand"})
MEMBER = Principal(subject="member", claims={})


def live_caller():
    from contexture.core.principal import current_principal
    principal = current_principal()
    if principal is None:
        raise PermissionError("no principal")
    return caller_from_principal(principal)


def storage_root():
    configured = os.environ.get("OC_RUNTIME_REVIEW_NATIVE_STORAGE")
    if configured:
        return Path(tempfile.mkdtemp(prefix="graph-managed-", dir=configured))
    return Path(tempfile.mkdtemp(prefix="oc-graph-managed-", dir="/tmp"))


class ManagedSettingsTests(unittest.TestCase):
    def test_managed_is_the_only_mode_and_needs_a_store(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OC_STORAGE_ROOT", None)
            with self.assertRaises(ValueError):  # no store and no storage root
                ManagedGraphSettings.from_env({})
        with self.assertRaisesRegex(ValueError, "static Team mode was removed"):
            ManagedGraphSettings.from_env({"OC_GRAPH_MODE": "static", "OC_GRAPH_STORE": "/srv/g"})
        with self.assertRaises(ValueError):
            ManagedGraphSettings.from_env({"OC_GRAPH_MODE": "managed", "OC_GRAPH_STORE": "relative"})
        with self.assertRaises(ValueError):
            ManagedGraphSettings.from_env({"OC_GRAPH_MODE": "shadow"})
        managed = ManagedGraphSettings.from_env({"OC_GRAPH_MODE": "managed", "OC_GRAPH_STORE": "/srv/g"})
        self.assertEqual((managed.mode, str(managed.store)), ("managed", "/srv/g"))
        with patch.dict(os.environ, {"OC_STORAGE_ROOT": "/srv/oc"}):
            cataloged = ManagedGraphSettings.from_env({"OC_GRAPH_MODE": "managed"})
        self.assertEqual(str(cataloged.store), "/srv/oc/state/graph/runtime")

    def test_committed_seed_covers_the_runtime(self):
        compiled, _, _ = cold_runtime()
        manifest = load_seed_manifest()
        manifest.validate(compiled, "runtime")
        self.assertEqual(manifest.graph_id, "oc.runtime.main")

    def test_seed_generator_keeps_the_old_id_for_a_renamed_ref(self):
        from tools.architecture import generate_graph_seed as seed

        def compiled(*refs):
            return SimpleNamespace(name="oc", prompts=(), resources=(),
                                   index=SimpleNamespace(walk=lambda: [(ref, None) for ref in refs]))

        previous, *_ = seed.build(compiled("team", "team/ops", "team/ops/get-role", "audit"), None,
                                  renamed_refs={})
        old = dict(previous["node_ids"])
        moved = compiled("team", "team/get-role")
        written, added, removed, moves = seed.build(
            moved, previous, renamed_refs={"team/ops/get-role": "team/get-role"})
        self.assertEqual(dict(written["node_ids"]), {"team": old["team"],
                                                   "team/get-role": old["team/ops/get-role"]})
        self.assertEqual((added, removed, moves),
                         ([], ["audit", "team/ops"], [("team/ops/get-role", "team/get-role")]))
        # Without the table the move is a retirement plus a fresh ID.
        fresh, added, removed, _ = seed.build(moved, previous, renamed_refs={})
        self.assertNotEqual(dict(fresh["node_ids"])["team/get-role"], old["team/ops/get-role"])
        self.assertEqual((added, removed), (["team/get-role"], ["audit", "team/ops", "team/ops/get-role"]))
        # Once written, the entry is inert; an entry whose old ref still exists is refused.
        again, _, removed, moves = seed.build(
            moved, written, renamed_refs={"team/ops/get-role": "team/get-role"})
        self.assertEqual((again, removed, moves), (written, [], []))
        with self.assertRaises(SystemExit):
            seed.build(compiled("team", "team/ops/get-role", "team/get-role"), previous,
                       renamed_refs={"team/ops/get-role": "team/get-role"})


    def test_old_selectors_in_tokens_and_headers_name_the_moved_paths(self):
        from oc_app.bootstrap.graph_selection import alias_selector, alias_selectors
        for old, new in (
                ("information", "automation/sources"),
                ("information/get-event", "automation/sources/get-event"),
                ("resident", "automation/reports"),
                ("resident/providers/list", "automation/reports/providers/list"),
                ("resident/automations/definitions", "automation/reports/definitions"),
                ("resident/*", "automation/reports/*"),
                ("automation/get-message", "automation/inbox/get-message"),
                ("automation", "automation"),
                ("automation/router", "automation/router"),
                ("reconciliation", "agent"),
                ("reconciliation/get-reconciliation", "agent/get-session"),
                ("team/ops", "team"),
                ("team/ops/inspect/get-role", "team/get-role"),
                ("team/opsx", "team/opsx"),
                ("audit", None), ("audit/append", None)):
            self.assertEqual(alias_selector(old), new, old)
        self.assertEqual(alias_selectors(["audit", "information", "automation/sources"]),
                         ["automation/sources"])
        with self.assertRaises(GraphError):
            alias_selectors(["audit"])

    def test_an_edited_retired_node_is_kept_as_the_owners_node(self):
        from oc_app.bootstrap.graph_managed import keep_edited_retirements

        def role(node_id, description="", children=(), skills=(), refs=()):
            node = {"node_id": node_id, "kind": "role", "name": node_id, "description": description,
                    "uses": [], "members": {"children": list(children), "skills": list(skills)}}
            if refs:
                node["instruction_template"] = {"parts": [
                    {"kind": "Text", "text": "ask "}, *({"kind": "NodeRef", "target_id": ref} for ref in refs)]}
            return node
        skill = {"node_id": "s-seed", "kind": "skill", "name": "s-seed", "description": "", "uses": []}

        def graph(*nodes):
            return {"nodes": list(nodes), "presentations": {"catalogs": [{"locale": "zh-CN", "entries": [
                {"node_id": node["node_id"]} for node in nodes if node["kind"] == "role"]}]}}
        base = graph(role("team", children=("cto", "consult", "discuss", "learner")), role("cto"),
                     role("consult", skills=("s-seed",), refs=("discuss",)), skill, role("discuss"),
                     role("learner"))
        # The new build retires consult (and its Skill), discuss and learner.
        ours = graph(role("team", children=("cto",)), role("cto"))
        added = {"node_id": "s-user", "kind": "skill", "name": "s-user", "description": "", "uses": []}
        theirs = graph(role("team", children=("cto", "consult", "discuss", "learner")), role("cto"),
                       role("consult", skills=("s-seed", "s-user"), refs=("discuss",)), skill, added,
                       role("discuss"), role("learner"))
        rewritten, kept = keep_edited_retirements(base, ours, theirs)
        # consult got a Skill: it stays with its seeded subtree; discuss and learner were never
        # touched and retire as planned, so consult's link to discuss becomes plain text.
        self.assertEqual(kept, ["consult", "s-seed"])
        nodes = {node["node_id"]: node for node in rewritten["nodes"]}
        self.assertEqual(sorted(nodes), ["consult", "cto", "s-seed", "team"])
        self.assertEqual(nodes["team"]["members"]["children"], ["cto", "consult"])
        self.assertEqual(nodes["consult"]["instruction_template"]["parts"], [{"kind": "Text", "text": "ask discuss"}])
        self.assertEqual([entry["node_id"] for entry in rewritten["presentations"]["catalogs"][0]["entries"]],
                         ["team", "cto", "consult"])
        self.assertEqual(ours["nodes"][0]["members"]["children"], ["cto"])  # inputs untouched
        self.assertEqual(keep_edited_retirements(base, ours, base), (ours, []))


class ManagedCompositionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = storage_root()
        compiled, _, catalog = cold_runtime(storage_root=str(self.root / "storage"),
                                            plan_lease_refresher=object())
        self.compiled, self.team_catalog = compiled, catalog
        self.settings = ManagedGraphSettings("managed", self.root / "graph")
        self.policy = OCHostPolicy(live_caller)
        self.graph = ManagedOCGraph(compiled, self.settings, self.policy, build="sha256:" + "1" * 64)
        self.ids = dict(self.graph.manifest.node_ids)

    def preview(self, commands, key):
        return self.graph.owner.preview({
            "schema": "contexture.transaction/v1", "graph_id": self.graph.graph_id,
            "base_revision": self.graph.owner.read(self.graph.graph_id).revision,
            "idempotency_key": key, "reason": "P1 managed composition test",
            "correlation_id": key, "commands": commands,
        }, expires_at=later(utc_now(), 300))

    def new_skill(self, node_id, parent_ref):
        return [
            {"op": "create_node", "node": {
                "node_id": node_id, "kind": "skill", "name": node_id.rsplit(".", 1)[-1],
                "description": "Runtime-authored Skill",
                "instruction_template": {"parts": [{"kind": "Text", "text": "Review the diff."}]},
            }},
            {"op": "attach_node", "node_id": node_id, "target": {
                "parent_id": self.ids[parent_ref], "slot": "skills", "position": 0}},
        ]

    async def test_seed_once_layering_and_restart_never_reseeds(self):
        with patch("sqlite3.connect", side_effect=AssertionError("No business SQL")):
            async with self.graph.administration():
                self.assertFalse(self.graph.initialized())
                self.graph.seed()
                head = self.graph.head()
                self.assertEqual(head.revision, "1")
                nodes = head.definition.nodes
                self.assertEqual(len(nodes), len(self.graph.manifest.node_ids))
                self.assertIs(nodes[self.ids["work"]].mutable, False)
                self.assertIs(nodes[self.ids["account"]].mutable, False)
                self.assertIs(nodes[self.ids["team/security"]].mutable, False)
                self.assertIs(nodes[self.ids["team/dev"]].mutable, True)
                self.assertEqual(nodes[self.ids["team"]].mutable, "inherit")
                digest = head.definition_digest
            async with self.graph.administration():
                self.assertTrue(self.graph.initialized())
                with patch.object(self.graph.owner, "preview_bootstrap", side_effect=AssertionError("reseed")):
                    self.graph.seed()
                self.assertEqual(self.graph.head().definition_digest, digest)

    async def test_first_start_seeds_an_empty_store_once(self):
        async with self.graph.serving():
            first = self.graph.head()
            self.assertEqual((first.revision, len(first.definition.nodes)),
                             ("1", len(self.graph.manifest.node_ids)))
        with patch.object(ManagedOCGraph, "seed", side_effect=AssertionError("re-seed")):
            async with self.graph.serving():
                self.assertEqual(self.graph.head().definition_digest, first.definition_digest)

    async def test_serve_change_approve_and_hot_release(self):
        async with self.graph.administration():
            self.graph.seed()
        async with self.graph.serving():
            first = self.graph.status()
            self.assertEqual(first.readiness, "ready")
            with bound(FOUNDER):
                async with self.graph.runtime.request() as old:
                    dev_v1 = str(ManagedReference(self.graph.graph_id, first.generation_id, self.ids["team/dev"]))
                    before = await old.open(dev_v1)
                    self.assertNotIn("review", [skill["name"] for skill in before["skills"]])
                    # C7: an Agent may propose, never commit or approve.
                    with bound(AGENT):
                        proposal = self.preview(self.new_skill("oc.rt.skill.agent", "team/dev"), "agent-1")
                        with self.assertRaises(GraphError) as denied:
                            self.graph.owner.commit(proposal)
                        self.assertEqual(denied.exception.code, "permission_denied")
                        with self.assertRaises(GraphError):
                            self.policy.approve(proposal.prepared.approval_subject_digest)
                    # A member (non-founder human) cannot even propose.
                    with bound(MEMBER), self.assertRaises(GraphError):
                        self.preview(self.new_skill("oc.rt.skill.member", "team/dev"), "member-1")
                    # C2: barriers refuse creation regardless of authority.
                    with self.assertRaises(GraphError) as barrier:
                        self.preview(self.new_skill("oc.rt.skill.work", "work/planning"), "work-1")
                    self.assertEqual(barrier.exception.code, "mutation_protected")
                    # Decision 2: one explicit approval, then commit and release.
                    receipt = self.preview(self.new_skill("oc.rt.skill.review", "team/dev"), "founder-1")
                    with self.assertRaises(GraphError) as unapproved:
                        self.graph.owner.commit(receipt)
                    self.assertEqual(unapproved.exception.code, "approval_stale")
                    approval = self.policy.approve(receipt.prepared.approval_subject_digest)
                    self.graph.owner.commit(receipt, approval_ref=approval)
                    await self.graph.publish_head(reason="publish approved Skill")
                    second = self.graph.status()
                    self.assertNotEqual(second.generation_id, first.generation_id)
                    # The in-flight request keeps its pinned generation.
                    self.assertEqual(await old.open(dev_v1), before)
                async with self.graph.runtime.request() as new:
                    dev_v2 = str(ManagedReference(self.graph.graph_id, second.generation_id, self.ids["team/dev"]))
                    opened = await new.open(dev_v2)
                    self.assertEqual(opened["skills"][0]["name"], "review")
        # Restart serves the accepted head again (deploy release), not the seed.
        async with self.graph.serving():
            self.assertIn("oc.rt.skill.review", self.graph.head().definition.nodes)

    async def test_service_host_managed_lifespan_serves_the_graph(self):
        import asyncio

        from contexture.server import ContextureOptions

        from oc_app.bootstrap import service
        from oc_app.bootstrap.graph_runtime import GraphRuntimeConfig
        # The managed-only Host shares one accepted Team catalog with its graph.
        self.graph = ManagedOCGraph(self.compiled, self.settings, self.policy, build="sha256:" + "1" * 64,
                                    team_catalog=self.team_catalog)
        async with self.graph.administration():
            self.graph.seed()
        options = ContextureOptions(transport="streamable-http", host="127.0.0.1", port=18932,
                                    allow_anonymous=True)
        with patch.object(service, "content_store_from_env"), \
             patch("oc_app.bootstrap.storage.configure_storage", return_value=(SimpleNamespace(instance_root="/tmp/oc-unused-root"), object())), \
             patch.object(service, "compile_application", return_value=self.compiled), \
             patch.object(service, "transport_security", return_value=object()):
            host = service.build_service_host(options, graph_config=GraphRuntimeConfig("managed"),
                                              team_catalog=self.team_catalog,
                                              managed_graph_factory=lambda compiled: self.graph)
            with self.assertRaises(ValueError):
                service.build_service_host(options, managed_graph_factory=lambda compiled: self.graph)
        self.assertIsNone(self.graph.runtime.current)
        inbox: asyncio.Queue = asyncio.Queue()
        outbox: asyncio.Queue = asyncio.Queue()
        await inbox.put({"type": "lifespan.startup"})
        lifespan = asyncio.create_task(host.mcp({"type": "lifespan", "asgi": {"version": "3.0"}},
                                                inbox.get, outbox.put))
        started = await asyncio.wait_for(outbox.get(), 120)
        self.assertEqual(started["type"], "lifespan.startup.complete", started)
        self.assertEqual(self.graph.status().readiness, "ready")
        with bound(FOUNDER):
            async with self.graph.runtime.request() as request:
                self.assertTrue(await request.discover())
        await inbox.put({"type": "lifespan.shutdown"})
        stopped = await asyncio.wait_for(outbox.get(), 60)
        self.assertEqual(stopped["type"], "lifespan.shutdown.complete")
        await lifespan
        self.assertIsNone(self.graph.runtime.current)
        self.assertIsNone(self.graph.owner)

    async def test_admin_cli_seed_and_status(self):
        from oc_app.bootstrap import graph_admin
        with patch.object(graph_admin, "_graph", return_value=self.graph):
            status = await graph_admin.run("status", self.settings, compiled=self.compiled)
            self.assertEqual(status, {"ok": False, "graph_id": "oc.runtime.main", "error": "not_seeded"})
            seeded = await graph_admin.run("seed", self.settings, compiled=self.compiled)
            self.assertTrue(seeded["seeded"])
            again = await graph_admin.run("seed", self.settings, compiled=self.compiled)
            self.assertEqual((again["seeded"], again["revision"]), (False, "1"))
            status = await graph_admin.run("status", self.settings, compiled=self.compiled)
            self.assertEqual((status["ok"], status["nodes"]),
                             (True, len(self.graph.manifest.node_ids)))
            compatible = await graph_admin.run(
                "compatibility", self.settings, compiled=self.compiled)
            self.assertTrue(compatible["compatible"], compatible)
            with patch.object(self.graph.provider, "compile",
                              side_effect=GraphError("binding_not_found", "removed Tool")):
                incompatible = await graph_admin.run(
                    "compatibility", self.settings, compiled=self.compiled)
            self.assertEqual(
                (incompatible["ok"], incompatible["compatible"],
                 incompatible["migratable"], incompatible["error"],
                 incompatible["core_nodes_retired"]),
                (True, False, True, "binding_not_found", []),
            )
            checked = await graph_admin.run("doctor", self.settings)
            self.assertEqual((checked["ok"], checked["storage_verified"]), (True, True), checked)

    async def test_offline_admin_enforces_the_same_profile_identity_as_the_service(self):
        from oc_app.bootstrap import graph_admin

        # A journal seeded before the accepted Team catalog became part of the
        # native bridge has no Business Profile identity extensions.  The
        # offline compatibility gate must see exactly what service startup
        # sees, so the normal core-upgrade path can migrate it before serving.
        async with self.graph.administration():
            self.graph.seed()
        administered = graph_admin._graph(self.compiled, self.settings)
        async with administered.administration():
            checked = graph_admin.compatibility(administered)
        self.assertEqual(
            (checked["compatible"], checked["migratable"], checked["error"]),
            (False, True, "profile_identity_migration_required"),
        )

    async def test_seeded_nodes_dropped_by_the_build_require_a_core_migration(self):
        from dataclasses import replace as replace_fields

        from oc_app.bootstrap import graph_admin

        async with self.graph.administration():
            self.graph.seed()
            self.assertTrue(graph_admin.compatibility(self.graph)["compatible"])
            shipped = self.graph.manifest
            dropped = shipped.node_ids[-1][1]
            self.graph.manifest = replace_fields(shipped, node_ids=shipped.node_ids[:-1])
            try:
                self.assertEqual(self.graph.retired_core_ids(), [dropped])
                checked = graph_admin.compatibility(self.graph)
            finally:
                self.graph.manifest = shipped
        self.assertEqual(
            (checked["compatible"], checked["migratable"], checked["error"],
             checked["core_nodes_retired"], checked["bound_to_retired"]),
            (False, True, "core_nodes_retired", [dropped], []),
        )

    async def test_nodes_added_by_the_build_require_a_core_migration(self):
        from dataclasses import replace as replace_fields

        from oc_app.bootstrap import graph_admin

        added = "oc.rt.skill.future-addition"
        async with self.graph.administration():
            self.graph.seed()
            shipped = self.graph.manifest
            self.graph.manifest = replace_fields(
                shipped,
                node_ids=shipped.node_ids + (("agent/future-addition", added),),
            )
            try:
                self.assertEqual(self.graph.missing_core_ids(), [added])
                checked = graph_admin.compatibility(self.graph)
            finally:
                self.graph.manifest = shipped
        self.assertEqual(
            (checked["compatible"], checked["migratable"], checked["error"],
             checked["core_nodes_added"], checked["bound_to_retired"]),
            (False, True, "core_nodes_added", [added], []),
        )

    async def test_serving_refuses_a_build_with_unmigrated_core_additions(self):
        from dataclasses import replace as replace_fields

        async with self.graph.administration():
            self.graph.seed()
        shipped = self.graph.manifest
        self.graph.manifest = replace_fields(
            shipped,
            node_ids=shipped.node_ids + (("agent/future-addition", "oc.rt.skill.future-addition"),),
        )
        try:
            with self.assertRaises(GraphError) as refused:
                async with self.graph.serving():
                    self.fail("an unmigrated graph must never serve")
        finally:
            self.graph.manifest = shipped
        self.assertEqual(refused.exception.code, "core_nodes_added")

    async def test_user_tool_bound_to_a_retired_tool_refuses_the_core_upgrade(self):
        from dataclasses import replace as replace_fields

        import yaml

        from oc_app.bootstrap import graph_admin
        from oc_app.bootstrap.graph_team_drafts import draft_commands, parse_graph_draft

        retired_ref = "team/get-role"
        async with self.graph.administration():
            self.graph.seed()
            spec = parse_graph_draft(yaml.safe_dump({
                "schema": "oc.team-graph-draft/1", "op": "bind_tool", "profile": "qa",
                "tool": "read-team-role", "binding_of": retired_ref,
                "description": "Read one Team Role while testing"}))
            with bound(FOUNDER):
                commands = draft_commands({"draft_id": "trd_bound"}, spec, self.graph.head().definition)
                receipt = self.preview(commands, "bind-retired")
                self.graph.owner.commit(receipt, approval_ref=self.policy.approve(
                    receipt.prepared.approval_subject_digest))
            user_tool = commands[0]["node"]["node_id"]
            self.assertEqual(self.graph.bound_to_retired(), [])
            self.assertTrue(graph_admin.compatibility(self.graph)["compatible"])
            shipped = self.graph.manifest
            self.graph.manifest = replace_fields(shipped, node_ids=tuple(
                pair for pair in shipped.node_ids if pair[0] != retired_ref))
            try:
                bound_tools = self.graph.bound_to_retired()
                checked = graph_admin.compatibility(self.graph)
            finally:
                self.graph.manifest = shipped
        self.assertEqual(bound_tools, [{
            "node_id": user_tool, "ref": "team/qa/read-team-role",
            "binding_id": self.ids[retired_ref], "retired_node_id": self.ids[retired_ref],
            "retired_ref": retired_ref}])
        self.assertEqual(
            (checked["compatible"], checked["migratable"], checked["error"], checked["bound_to_retired"]),
            (False, False, "bound_to_retired", bound_tools),
        )

    async def test_core_upgrade_swaps_journals_and_restores_on_conflict(self):
        from oc_app.bootstrap import graph_admin

        async with self.graph.administration():
            self.graph.seed()
            original_digest = self.graph.head().definition_digest
        incompatible = {"ok": True, "compatible": False, "initialized": True,
                        "migratable": True, "graph_id": self.graph.graph_id,
                        "revision": "1", "error": "binding_not_found"}
        verified = {"ok": True, "compatible": True, "initialized": True,
                    "graph_id": self.graph.graph_id, "revision": "1",
                    "definition_digest": original_digest}
        with patch.object(graph_admin, "compatibility",
                          side_effect=[incompatible, verified]):
            upgraded = await graph_admin.upgrade_core(
                self.settings, self.compiled, release_id="2.0.0-abcdefabcdef")
        self.assertTrue(upgraded["upgraded"], upgraded)
        previous = self.settings.store.with_name(upgraded["previous_store"])
        self.assertTrue(previous.is_dir())
        current = graph_admin._graph(self.compiled, self.settings)
        async with current.administration():
            upgraded_digest = current.head().definition_digest
            self.assertNotEqual(upgraded_digest, original_digest)
            self.assertTrue(graph_admin.compatibility(current)["compatible"])

        # A merge conflict never leaves the fresh journal active.  The exact
        # pre-attempt store is put back and the rejected journal is retained
        # separately for diagnosis.
        with patch.object(graph_admin, "compatibility", return_value=incompatible), \
                patch.object(ManagedOCGraph, "migrate_from", return_value={
                    "ok": False, "migrated": False,
                    "conflicts": [{"path": "/nodes/example"}],
                }):
            refused = await graph_admin.upgrade_core(
                self.settings, self.compiled, release_id="2.0.1-bbbbbbbbbbbb")
        self.assertEqual((refused["ok"], refused["error"]),
                         (False, "migration_conflict"), refused)
        restored = graph_admin._graph(self.compiled, self.settings)
        async with restored.administration():
            self.assertEqual(restored.head().definition_digest, upgraded_digest)
        self.assertTrue(list(self.settings.store.parent.glob(
            "graph.failed-2.0.1-bbbbbbbbbbbb*")))

    async def test_team_draft_one_approval_publishes_automatically(self):
        import asyncio

        import yaml
        governor = Principal(subject="founder", scopes=frozenset({"oc:founder"}),
                             claims={"founder": True, "permissions": ["team.govern"]})
        body = yaml.safe_dump({"schema": "oc.team-graph-draft/1", "op": "add_skill", "profile": "dev",
                               "skill": "review-diff", "description": "Review a diff before merge",
                               "instructions": "Read the whole diff, then list risks first."})
        async with self.graph.administration():
            self.graph.seed()
        services = self.compiled.index.channels.services
        services.storage_runtime.relational.path.parent.mkdir(parents=True, exist_ok=True)
        services.storage_runtime.initialize()
        import sqlite3
        with sqlite3.connect(services.storage_runtime.relational.path) as c:  # explicit Team activation
            c.execute("INSERT INTO oc_team_authority VALUES (1,'active','test',1,'2026-11-08T00:00:00Z')")
        # Test-only: request identity comes from the constructed principal's
        # claims instead of a provisioned Account/Authorization store.
        services._authorization_enforced = False
        async with self.graph.serving():
            team = services.team_api
            self.assertIs(team.managed_authoring, self.graph.team_authoring)
            first = self.graph.status()
            with bound(governor):
                draft = team.create_draft(kind="skill", title="review diff", reason="learned",
                                          name="review-diff", target_scope="resource", body=body)["draft"]
                reviewed = team.review_draft_graph(draft_id=draft["draft_id"], proposal_id="")
                review = reviewed["review"]
                # The locked Team root's agent view changes: one approval covers it.
                self.assertIn(self.ids["team"], review["preview"]["protected_dependents"])
                # Production Team operations execute inside the accepted-catalog
                # worker thread; the exact review and release bridge must work
                # there rather than relying on the host event-loop thread.
                decided = await asyncio.to_thread(
                    team.decide_draft, draft_id=draft["draft_id"], decision="approve",
                    reviewed_digest=review["review_digest"])
                self.assertTrue(decided["ok"], decided)
                self.assertEqual(decided["graph"]["outbox"], "requested")
            for _ in range(600):
                current = self.graph.status()
                if current.generation_id != first.generation_id and current.readiness == "ready":
                    break
                await asyncio.sleep(0.1)
            self.assertNotEqual(current.generation_id, first.generation_id)
            with bound(governor):
                async with self.graph.runtime.request() as request:
                    dev = str(ManagedReference(self.graph.graph_id, current.generation_id, self.ids["team/dev"]))
                    names = [skill["name"] for skill in (await request.open(dev))["skills"]]
            self.assertIn("review-diff", names)
        self.assertIsNone(team.managed_authoring)


    async def test_history_diff_node_history_and_governed_revert_over_http(self):
        import json

        from oc_app.bootstrap.graph_managed import ManagedGraphHttp

        class Inner:
            async def try_handle(self, scope, receive, send):
                return False
        tokens = {"founder": FOUNDER, "agent": AGENT}

        async def authenticate(request):
            value = request.headers.get("authorization", "").removeprefix("Bearer ")
            return tokens.get(value)
        http = ManagedGraphHttp(Inner(), self.graph, authenticate)

        async def call(method, path, token, body=None):
            sent = []
            payload = json.dumps(body or {}).encode()

            async def receive():
                return {"type": "http.request", "body": payload, "more_body": False}

            async def send(message):
                sent.append(message)
            path, _, query = path.partition("?")
            scope = {"type": "http", "method": method, "path": path, "query_string": query.encode(),
                     "headers": [(b"authorization", f"Bearer {token}".encode())]}
            self.assertTrue(await http.try_handle(scope, receive, send))
            status = next(m["status"] for m in sent if m["type"] == "http.response.start")
            return status, json.loads(b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body"))

        async with self.graph.administration():
            self.graph.seed()
        async with self.graph.serving():
            with bound(FOUNDER):
                receipt = self.preview(self.new_skill("oc.rt.skill.review", "team/dev"), "founder-1")
                self.graph.owner.commit(receipt, approval_ref=self.policy.approve(
                    receipt.prepared.approval_subject_digest))
            await self.graph.publish_head(reason="publish Skill")
            status, history = await call("GET", "/v1/graph/history?limit=10", "founder")
            self.assertEqual((status, [row["revision"] for row in history["revisions"]]), (200, ["2", "1"]))
            status, _ = await call("GET", "/v1/graph/diff?from=1&to=2", "agent")
            self.assertEqual(status, 404)  # status and diff left with their unused page wrappers
            status, nodes = await call("GET", "/v1/graph/node-history?node_id=oc.rt.skill.review", "founder")
            self.assertEqual(nodes["revisions"], ["2"])
            status, proposal = await call("POST", "/v1/graph/revert", "agent", {"target_revision": "1"})
            self.assertEqual((status, proposal["committed"]), (200, False))
            self.assertEqual(self.graph.head().revision, "2")
            status, _ = await call("POST", "/v1/graph/revert", "nobody", {"target_revision": "1"})
            self.assertEqual(status, 401)
            status, reverted = await call("POST", "/v1/graph/revert", "founder", {"target_revision": "1"})
            self.assertEqual((status, reverted["committed"]), (200, True), reverted)
            head = self.graph.head()
            self.assertEqual(head.revision, "3")
            self.assertNotIn("oc.rt.skill.review", head.definition.nodes)
            self.assertEqual(reverted["status"]["state"], "active")
            self.assertEqual(reverted["status"]["committed_revision"], "3")
            status, missing = await call("GET", "/v1/graph/node-history", "founder")
            self.assertEqual(status, 400)

    async def test_team_management_tools_on_the_root_are_not_editable_members(self):
        """P5: team/<tool> sits directly under the team root and is no Profile."""
        import yaml

        from oc_app.bootstrap.graph_team_drafts import draft_commands, parse_graph_draft
        async with self.graph.administration():
            self.graph.seed()
            nodes = self.graph.head().definition.nodes
            for ref in ("team/list-roster", "team/create-draft", "team/inspect-team"):
                self.assertNotEqual(nodes[self.ids[ref]].mutable, True, ref)
            spec = parse_graph_draft(yaml.safe_dump({
                "schema": "oc.team-graph-draft/1", "op": "update_profile", "profile": "list-roster",
                "description": "Rewrite the roster Tool"}))
            with bound(FOUNDER):
                commands = draft_commands({"draft_id": "trd_roster"}, spec, self.graph.head().definition)
                self.assertEqual(commands[0]["node_id"], self.ids["team/list-roster"])
                with self.assertRaises(GraphError) as refused:
                    self.preview(commands, "edit-list-roster")
            self.assertEqual(refused.exception.code, "mutation_protected")
            # add_profile cannot shadow a management Tool either.
            with self.assertRaises(GraphError) as taken:
                draft_commands({"draft_id": "trd_shadow"}, parse_graph_draft(yaml.safe_dump({
                    "schema": "oc.team-graph-draft/1", "op": "add_profile", "profile": "get-role",
                    "hand": "codex", "description": "shadow", "instructions": "x"})), self.graph.head().definition)
            self.assertEqual(taken.exception.code, "identity_conflict")

    async def test_runtime_tool_reuses_a_deployed_binding_without_restart(self):
        import yaml

        from oc_app.bootstrap.graph_team_drafts import draft_commands, parse_graph_draft
        async with self.graph.administration():
            self.graph.seed()
        async with self.graph.serving():
            spec = parse_graph_draft(yaml.safe_dump({
                "schema": "oc.team-graph-draft/1", "op": "bind_tool", "profile": "qa",
                # A draft written before P5 names the old path; it resolves to team/get-role.
                "tool": "read-team-role", "binding_of": "team/ops/inspect/get-role",
                "description": "Read one Team Role while testing"}))
            with bound(FOUNDER):
                commands = draft_commands({"draft_id": "trd_tool"}, spec, self.graph.head().definition)
                self.assertEqual(commands[0]["node"]["binding"]["binding_id"], self.ids["team/get-role"])
                receipt = self.preview(commands, "bind-tool")
                self.graph.owner.commit(receipt, approval_ref=self.policy.approve(
                    receipt.prepared.approval_subject_digest))
            await self.graph.publish_head(reason="bind deployed Tool")  # same process, no restart
            current = self.graph.status()
            with bound(FOUNDER):
                async with self.graph.runtime.request() as request:
                    qa = str(ManagedReference(self.graph.graph_id, current.generation_id, self.ids["team/qa"]))
                    tools = {tool["name"]: tool for tool in (await request.open(qa))["tools"]}
            self.assertIn("read-team-role", tools)
            self.assertIn("name", tools["read-team-role"]["input_schema"]["properties"])
            with self.assertRaises(GraphError):
                draft_commands({"draft_id": "x"}, parse_graph_draft(yaml.safe_dump({
                    "schema": "oc.team-graph-draft/1", "op": "bind_tool", "profile": "qa", "tool": "x",
                    "binding_of": "team/qa", "description": "not a Tool"})), self.graph.head().definition)

    async def test_space_team_folder_exports_only_author_changes_and_imports_governed(self):
        from contexture.core.graph.directory import parse_front_matter, render_front_matter

        from oc_app.bootstrap.space import ManagedTeamSpace
        # Production composes the same accepted Team catalog into both the
        # application channels and the managed graph bridge. This lower-level
        # fixture constructs the graph directly, so wire that production
        # dependency explicitly for the Space owner contract under test.
        self.graph = ManagedOCGraph(
            self.compiled, self.settings, self.policy, build="sha256:" + "1" * 64,
            team_catalog=self.team_catalog,
        )
        self.ids = dict(self.graph.manifest.node_ids)
        team = ManagedTeamSpace(self.graph)
        async with self.graph.administration():
            self.graph.seed()
            self.assertEqual([p for p in team.files()], [".contexture/directory.json"])
            with bound(FOUNDER):
                receipt = self.preview(self.new_skill("oc.rt.skill.review", "team/dev"), "space-1")
                self.graph.owner.commit(receipt, approval_ref=self.policy.approve(
                    receipt.prepared.approval_subject_digest))
            files = team.files()
            skill = next(p for p in files if p.endswith("/skills/review/SKILL.md"))
            manifest = json.loads(files[".contexture/directory.json"])
            self.assertEqual(manifest["nodes"], ["oc.rt.skill.review"])
            # Only the author's Skill is written; its system ancestors are bare folders.
            self.assertEqual(sorted(files), sorted([".contexture/directory.json", skill]))
            self.assertIn(self.ids["team/dev"], manifest["placeholders"].values())
            fields, _ = parse_front_matter(files[skill], skill)
            edited = {**files, skill: render_front_matter(fields, "Review the diff carefully.")}
            with bound(FOUNDER):
                preview = team.preview(edited)
                self.assertEqual((preview["changes"], preview["updated"]), (1, ["oc.rt.skill.review"]),
                                 preview)
                with bound(AGENT):
                    with self.assertRaises(PermissionError):
                        team.commit(edited)
                committed = team.commit(edited)
            self.assertEqual(committed["revision"], 3)
            node = self.graph.head().definition.nodes["oc.rt.skill.review"]
            self.assertEqual(node.instruction_template.as_json(),
                             {"parts": [{"kind": "Text", "text": "Review the diff carefully."}]})
            history = team.history(limit=5)
            self.assertEqual([row["revision"] for row in history], [3, 2, 1])
            self.assertEqual(history[0]["actor"], "founder")
            self.assertTrue(history[0]["at"])
            # A locked system node cannot be changed through the folder.
            locked = {**edited, "team/ROLE.md": render_front_matter(
                {"id": self.ids["work"], "description": "hijack"}, "hijack")}
            with bound(FOUNDER):
                refused = team.preview(locked)
            self.assertEqual(refused["changes"], 0)
            self.assertTrue(refused["refused"])

    async def test_promote_team_changes_between_own_instances(self):
        import json

        from oc_app.bootstrap import graph_admin
        prod_settings = ManagedGraphSettings("managed", self.root / "prod-graph")
        prod = ManagedOCGraph(self.compiled, prod_settings, self.policy, build="sha256:" + "1" * 64)

        def commit(graph, commands, key):
            with bound(FOUNDER):
                receipt = graph.owner.preview({
                    "schema": "contexture.transaction/v1", "graph_id": graph.graph_id,
                    "base_revision": graph.owner.read(graph.graph_id).revision, "idempotency_key": key,
                    "reason": "instance change", "correlation_id": key, "commands": commands,
                }, expires_at=later(utc_now(), 300))
                graph.owner.commit(receipt, approval_ref=self.policy.approve(
                    receipt.prepared.approval_subject_digest))
        dev_id = self.ids["team/dev"]
        async with self.graph.administration():
            self.graph.seed()
            commit(self.graph, self.new_skill("oc.rt.skill.review", "team/dev"), "dev-1")
        async with prod.administration():
            prod.seed()
        bundle = str(self.root / "dev.bundle.json")
        with patch.object(graph_admin, "_graph", return_value=self.graph):
            exported = await graph_admin.run("export", self.settings, compiled=self.compiled)
        self.assertEqual((exported["ok"], exported["revision"]), (True, "2"))
        Path(bundle).write_text(json.dumps(exported["bundle"]), encoding="utf-8")
        with patch.object(graph_admin, "_graph", return_value=prod):
            promoted = await graph_admin.run("promote", prod_settings, compiled=self.compiled, bundle_path=bundle)
            self.assertEqual((promoted["ok"], promoted["merged"], promoted["revision"]), (True, True, "2"), promoted)
            again = await graph_admin.run("promote", prod_settings, compiled=self.compiled, bundle_path=bundle)
            self.assertTrue(again.get("noop"), again)
        async with prod.administration():
            self.assertIn("oc.rt.skill.review", prod.head().definition.nodes)
            commit(prod, [{"op": "update_node", "node_id": dev_id,
                           "set_fields": {"description": "prod wording"}, "unset_fields": []}], "prod-2")
        async with self.graph.administration():
            commit(self.graph, [{"op": "update_node", "node_id": dev_id,
                                 "set_fields": {"description": "dev wording"}, "unset_fields": []}], "dev-2")
            conflicting = self.graph.export_bundle()
        async with prod.administration():
            before = prod.head().revision
            result = prod.promote(conflicting, base_revision="1")
            self.assertEqual((result["ok"], result["merged"]), (False, False))
            self.assertIn(f"node:{dev_id}:description", json.dumps(result["conflicts"]))
            self.assertEqual(prod.head().revision, before)

    async def test_reconciliation_owner_writes_hold_an_exact_graph_pin(self):
        async with self.graph.administration():
            self.graph.seed()
        reconciliation = self.compiled.index.channels.services.reconciliation_api
        async with self.graph.serving():
            versions = reconciliation.target_versions
            self.assertIs(versions, self.graph.reconciliation_versions)
            pinned = versions.capture(None)
            self.assertEqual((pinned.graph_pins[0].graph_id, pinned.graph_pins[0].revision),
                             (self.graph.graph_id, "1"))
            async with versions.hold(None, pinned):
                pass
            with bound(FOUNDER):
                receipt = self.preview(self.new_skill("oc.rt.skill.review", "team/dev"), "b9")
                self.graph.owner.commit(receipt, approval_ref=self.policy.approve(
                    receipt.prepared.approval_subject_digest))
            with self.assertRaisesRegex(ValueError, "stale"):
                async with versions.hold(None, pinned):
                    pass
        self.assertIsNone(reconciliation.target_versions)

    async def test_core_migration_carries_team_edits_onto_a_new_core(self):
        old = self.graph
        new = ManagedOCGraph(self.compiled, ManagedGraphSettings("managed", self.root / "new-graph"),
                             self.policy, build="sha256:" + "3" * 64)
        work_id = self.ids["work"]
        async with old.administration():
            old.seed()
            with bound(FOUNDER):
                receipt = self.preview(self.new_skill("oc.rt.skill.review", "team/dev"), "old-1")
                old.owner.commit(receipt, approval_ref=self.policy.approve(
                    receipt.prepared.approval_subject_digest))
            bundle = old.migration_bundle()
        # Simulate the previous build's locked core: its `work` description differed.
        for side in ("seed", "head"):
            for node in bundle[side]["nodes"]:
                if node["node_id"] == work_id:
                    node["description"] = "previous core wording"
        async with new.administration():
            new.seed()
            core = new.head().definition.nodes[work_id].description
            result = new.migrate_from(bundle)
            self.assertEqual((result["ok"], result["migrated"], result["revision"]), (True, True, "2"), result)
            head = new.head().definition
            self.assertIn("oc.rt.skill.review", head.nodes)           # runtime Team edit kept
            self.assertEqual(head.nodes[work_id].description, core)   # new locked core wins
            with self.assertRaises(GraphError):
                new.migrate_from(bundle)                              # only into a fresh store

    async def test_owned_backup_captures_and_restores_the_graph_store(self):
        """C8: the cataloged store is a `tree` resource of the owned backup."""
        from storage.owned_backup import create_owned_backup, restore_owned_backup, verify_owned_backup

        from oc_app.bootstrap import graph_admin
        storage = self.root / "storage-root"
        store = storage / "state/graph/runtime"
        with patch.dict(os.environ, {"OC_STORAGE_ROOT": str(storage)}):
            settings = ManagedGraphSettings.from_env({"OC_GRAPH_MODE": "managed"})
        self.assertEqual(settings.store, store)
        graph = ManagedOCGraph(self.compiled, settings, self.policy, build="sha256:" + "1" * 64)
        async with graph.administration():
            graph.seed()
            digest = graph.head().definition_digest
        sources = {"schema": "oc.owned-backup-sources/1", "code_version": "oc-graph-test",
                   "resources": [{"id": "runtime-graph", "kind": "tree", "path": "state/graph/runtime",
                                  "datasets": ["graph.runtime"], "format_version": "contexture-file-journal-1",
                                  "sensitivity": "private",
                                  "exclusions": [{"path": "writer.lock", "reason": "single-owner lock, recreated on open"}]}],
                   "uncovered": []}
        bundle = self.root / "backup"
        created = create_owned_backup(storage, sources, bundle, apply=True, source_stopped=True)
        self.assertTrue(created["ok"], created)
        self.assertTrue(verify_owned_backup(bundle, sources)["ok"])
        restored_root = self.root / "restored-root"
        self.assertTrue(restore_owned_backup(bundle, sources, restored_root, apply=True)["ok"])
        with patch.dict(os.environ, {"OC_STORAGE_ROOT": str(restored_root)}):
            restored = ManagedGraphSettings.from_env({"OC_GRAPH_MODE": "managed"})
        checked = await graph_admin.run("doctor", restored)
        self.assertTrue(checked["ok"], checked)
        again = ManagedOCGraph(self.compiled, restored, self.policy, build="sha256:" + "1" * 64)
        async with again.administration():
            self.assertEqual(again.head().definition_digest, digest)

    def assert_role_map_accepts(self, served):
        """OC App's /v1/system/role-map composes the served surface over the static map."""
        import json

        from oc_app.http_api.server_info import ROLE_MAP_FILE, role_map_digest, with_served_runtime
        merged = with_served_runtime(json.loads(ROLE_MAP_FILE.read_text(encoding="utf-8")), served)
        self.assertEqual([surface["id"] for surface in merged["surfaces"]], ["runtime", "architecture"])
        self.assertEqual(len(merged["surfaces"][0]["catalog"]["nodes"]),
                         len(served["surface"]["catalog"]["nodes"]))
        body = {key: value for key, value in merged.items() if key != "content_digest"}
        self.assertEqual(merged["content_digest"], role_map_digest(body))

    async def test_served_runtime_role_map_surface_matches_the_reviewed_map(self):
        import json

        from oc_app.bootstrap.graph_role_map import runtime_surface
        offline = json.loads((Path(__file__).resolve().parents[2]
                              / "oc_app/architecture/mcp-role-map.v2.json").read_text(encoding="utf-8"))
        expected = next(item for item in offline["surfaces"] if item["id"] == "runtime")["catalog"]
        async with self.graph.administration():
            self.graph.seed()
        async with self.graph.serving():
            with bound(FOUNDER):
                served = await runtime_surface(self.graph, locale="zh-CN")
                catalog = served["surface"]["catalog"]
                self.assertEqual((catalog["counts"], catalog["roots"]), (expected["counts"], expected["roots"]))
                fields = ("ref", "kind", "name", "description", "parent_ref", "ordinal", "members",
                          "uses", "dependents", "plane", "presentation", "tool")
                mismatched = [node["ref"] for node, want in zip(catalog["nodes"], expected["nodes"])
                              if {k: node[k] for k in fields} != {k: want[k] for k in fields}]
                self.assertEqual(mismatched, [])
                self.assertEqual(served["generation_id"], self.graph.status().generation_id)
                receipt = self.preview(self.new_skill("oc.rt.skill.review", "team/dev"), "role-map")
                self.graph.owner.commit(receipt, approval_ref=self.policy.approve(
                    receipt.prepared.approval_subject_digest))
            await self.graph.publish_head(reason="publish")
            with bound(FOUNDER):
                served = await runtime_surface(self.graph, locale="zh-CN")
            refs = {node["ref"] for node in served["surface"]["catalog"]["nodes"]}
            self.assertIn("team/dev/review", refs)
            self.assert_role_map_accepts(served)
            self.assertEqual(served["surface"]["catalog"]["counts"]["skill"], expected["counts"]["skill"] + 1)

    async def test_project_navigation_is_read_only_and_filtered_per_caller(self):
        """C4: one disclosure-only navigation graph; every read shows only the caller's Projects."""
        from oc_app.modules.project.application.navigation import navigation_snapshot

        projects = {
            "alpha": {"slug": "alpha", "title": "Alpha", "description": "a", "revision": 1, "types": [],
                      "tags": [], "status": "active", "parent": None},
            "secret": {"slug": "secret", "title": "Secret", "description": "s", "revision": 1, "types": [],
                       "tags": [], "status": "active", "parent": None},
        }

        class ProjectApi:
            visible = {"alpha", "secret"}

            def list_projects(inner):
                return {"projects": [dict(projects[slug]) for slug in sorted(inner.visible)]}

            def get_project(inner, slug):
                return dict(projects[slug])

            def list_resources(inner, subject_ref, *, path="", limit=200):
                return {"entries": []}

            def navigation_snapshot(inner):
                return navigation_snapshot(inner)
        api = ProjectApi()
        async with self.graph.administration():
            self.graph.seed()
        async with self.graph.serving():
            with patch.object(self.graph, "_project_api", return_value=api), bound(FOUNDER):
                founder = self.policy.current()
                first = self.graph.refresh_project_navigation(context=founder)
                self.assertTrue(first["seeded"])
                projects["alpha"]["title"] = "Alpha v2"
                second = self.graph.refresh_project_navigation(context=founder)
                self.assertEqual((second["seeded"], second["revision"]), (False, "2"))
                self.assertEqual({row["slug"] for row in self.graph.project_navigation_view()["projects"]},
                                 {"alpha", "secret"})
            with patch.object(self.graph, "_project_api", return_value=api), bound(AGENT):
                api.visible = {"alpha"}        # the Agent's own Project visibility
                view = self.graph.project_navigation_view()
                self.assertEqual([row["slug"] for row in view["projects"]], ["alpha"])
                self.assertEqual(view["projects"][0]["title"], "Alpha v2")
                with self.assertRaises(GraphError):  # read-only for Agents
                    self.graph.refresh_project_navigation(context=self.policy.current())

    async def test_expertcompose_blueprint_imports_into_the_managed_team(self):
        """Decision 1: ExpertCompose is an import source; locks and barriers still apply."""
        import json

        from oc_app.bootstrap import graph_admin

        def role(name, hand, description, skills):
            return {"name": name, "description": description, "instructions": f"{name} instructions",
                    "annotations": {"oc.profile_name": name, "oc.hand": hand},
                    "skills": [{"name": skill, "instructions": f"{skill} body"} for skill in skills]}
        blueprint = {"schema_version": 1, "blueprint_id": "bp_test", "roots": [{
            "name": "team", "children": [
                role("dev", "codex", "Backend implementation (ExpertCompose)", ["review-diff"]),
                role("writer-bot", "codex", "Writes release notes", ["release-notes"]),
                role("security", "codex", "Should not change: security is a barrier", []),
            ]}]}
        path = self.root / "blueprint.json"
        path.write_text(json.dumps(blueprint), encoding="utf-8")
        async with self.graph.administration():
            self.graph.seed()
        with patch.object(graph_admin, "_graph", return_value=self.graph):
            result = await graph_admin.run("import-expertcompose", self.settings, compiled=self.compiled,
                                           bundle_path=str(path))
        applied = {(row["op"], row["profile"], row.get("skill")) for row in result["applied"]}
        self.assertIn(("update_profile", "dev", None), applied)
        self.assertIn(("add_skill", "dev", "review-diff"), applied)
        self.assertIn(("add_profile", "writer-bot", None), applied)
        self.assertIn(("add_skill", "writer-bot", "release-notes"), applied)
        self.assertEqual([(row["profile"], row["reason"]) for row in result["skipped"]],
                         [("security", "mutation_protected")])
        async with self.graph.administration():
            nodes = self.graph.head().definition.nodes
            dev = nodes[self.ids["team/dev"]]
            self.assertEqual(dev.description, "Backend implementation (ExpertCompose)")
            self.assertIn("writer-bot", {node.name for node in nodes.values()})


class _Tokens:
    def __init__(self, principals):
        self.principals = principals

    async def verify(self, token):
        return self.principals.get(token)


class ManagedTeamAuthorityTests(unittest.IsolatedAsyncioTestCase):
    """B1: in managed mode Team reads come from the served generation only."""

    async def test_http_team_roster_follows_the_served_generation(self):
        import asyncio
        import json
        import sqlite3

        import yaml
        from contexture.server import Auth, ContextureOptions

        from oc_app.bootstrap import service
        from oc_app.bootstrap.graph_runtime import GraphRuntimeConfig

        root = storage_root()
        compiled, _, catalog = cold_runtime(storage_root=str(root / "storage"),
                                            plan_lease_refresher=object())
        services = compiled.index.channels.services
        services.storage_runtime.relational.path.parent.mkdir(parents=True, exist_ok=True)
        services.storage_runtime.initialize()
        with sqlite3.connect(services.storage_runtime.relational.path) as c:
            c.execute("INSERT INTO oc_team_authority VALUES (1,'active','test',1,'2026-11-08T00:00:00Z')")
        services._authorization_enforced = False  # identity from constructed principal claims
        governor = Principal(subject="founder", scopes=frozenset({"oc:founder"}),
                             claims={"founder": True, "permissions": ["team.govern", "team.read"]})
        graph = ManagedOCGraph(compiled, ManagedGraphSettings("managed", root / "graph"),
                               OCHostPolicy(live_caller), build="sha256:" + "2" * 64, team_catalog=catalog)
        async with graph.administration():
            graph.seed()
        auth = Auth(verifier=_Tokens({"founder-token": governor}), issuer="https://issuer.test",
                    resource="https://oc.test/mcp")
        options = ContextureOptions(transport="streamable-http", host="127.0.0.1", port=18933, auth=auth)
        with patch.object(service, "content_store_from_env"), \
             patch("oc_app.bootstrap.storage.configure_storage", return_value=(SimpleNamespace(instance_root="/tmp/oc-unused-root"), object())), \
             patch.object(service, "compile_application", return_value=compiled), \
             patch.object(service, "transport_security", return_value=object()):
            host = service.build_service_host(options, graph_config=GraphRuntimeConfig("managed"),
                                              team_catalog=catalog, managed_graph_factory=lambda c: graph)

        async def get(path):
            sent = []

            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(message):
                sent.append(message)
            scope = {"type": "http", "method": "GET", "path": path, "query_string": b"",
                     "headers": [(b"authorization", b"Bearer founder-token"), (b"host", b"127.0.0.1")]}
            self.assertTrue(await host.http.try_handle(scope, receive, send))
            status = next(m["status"] for m in sent if m["type"] == "http.response.start")
            body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
            return status, json.loads(body or b"null")

        status, _ = await get("/v1/team/roster")
        self.assertEqual(status, 503)  # not serving yet: never a static fallback
        status, view = 200, graph.status_view()
        self.assertEqual((status, view["state"]), (200, "not_serving"))
        inbox: asyncio.Queue = asyncio.Queue()
        outbox: asyncio.Queue = asyncio.Queue()
        await inbox.put({"type": "lifespan.startup"})
        lifespan = asyncio.create_task(host.mcp({"type": "lifespan", "asgi": {"version": "3.0"}},
                                                inbox.get, outbox.put))
        self.assertEqual((await asyncio.wait_for(outbox.get(), 120))["type"], "lifespan.startup.complete")
        try:
            status, view = 200, graph.status_view()
            self.assertEqual((status, view["state"], view["committed_revision"]), (200, "active", "1"))
            status, roster = await get("/v1/team/roster")
            self.assertEqual(status, 200, roster)
            self.assertTrue(all(role["graph_version"]["generation_uuid"] for role in roster["roles"]))
            names = {role["name"] for role in roster["roles"]}
            self.assertIn("dev", names)
            self.assertNotIn("reviewer-bot", names)
            first = graph.status().generation_id
            dev = next(role for role in roster["roles"] if role["name"] == "dev")
            self.assertEqual(dev["graph_version"]["generation_uuid"], first)
            dev_pin = dev["graph_version"]
            self.assertTrue(dev_pin["profile_digest"].startswith("sha256:"))
            body = yaml.safe_dump({"schema": "oc.team-graph-draft/1", "op": "add_profile",
                                   "profile": "reviewer-bot", "hand": "codex",
                                   "description": "Reviews pull requests",
                                   "instructions": "Review every PR for risk before merge."})
            team = services.team_api
            with bound(governor):
                # A free-form draft could never be approved here, so it is refused up front.
                with self.assertRaisesRegex(ValueError, "oc.team-graph-draft/1"):
                    team.create_draft(kind="role", title="free", reason="free-form",
                                      name="reviewer-bot", target_scope="role",
                                      body="Please add a reviewer bot.")
                # The knowledge-sync landing (reconciliation source) is the same entry
                # and its draft is approvable like a person's.
                draft = team.create_draft(kind="role", title="reviewer", reason="new profile",
                                          name="reviewer-bot", target_scope="role", body=body,
                                          source="reconciliation:graph-check",
                                          idempotency_key="op-1")["draft"]
                again = team.create_draft(kind="role", title="reviewer", reason="new profile",
                                          name="reviewer-bot", target_scope="role", body=body,
                                          source="reconciliation:graph-check",
                                          idempotency_key="op-1")
                self.assertEqual((again["deduped"], again["draft"]["draft_id"]),
                                 (True, draft["draft_id"]))
            # Until it is decided, the new member is a candidate (培养中) on the roster.
            status, listed = await get("/v1/team/roster")
            self.assertEqual(status, 200, listed)
            self.assertEqual([(row["name"], row["group"], row["draft_id"])
                              for row in listed["candidates"]],
                             [("reviewer-bot", "培养中", draft["draft_id"])])
            self.assertEqual((listed["groups"]["培养中"], listed["groups"]["我沉淀的"]), (1, 0))
            self.assertNotIn("reviewer-bot", {role["name"] for role in listed["roles"]})
            with bound(governor):
                # One approval path: deciding without a prior review reviews and approves
                # (what the phone and the page do).
                decided = team.decide_draft(draft_id=draft["draft_id"], decision="approve")
                self.assertTrue(decided["ok"], decided)
                self.assertEqual(decided["draft"]["graph"]["approved_digest"],
                                 decided["draft"]["graph"]["review"]["review_digest"])
            for _ in range(600):
                if graph.status().generation_id != first and graph.status().readiness == "ready":
                    break
                await asyncio.sleep(0.1)
            status, roster = await get("/v1/team/roster")
            self.assertEqual(status, 200, roster)
            self.assertEqual(roster["candidates"], [])
            status, view = 200, graph.status_view()
            self.assertEqual((view["state"], view["committed_revision"]), ("active", "2"))
            self.assertEqual(view["generation_id"], graph.status().generation_id)
            # B5/B6: the Panel's Team tree comes from the served generation.
            status, tree = await get("/v1/team/tree")
            self.assertEqual((status, tree.get("schema")), (200, "oc.team-tree/2"), tree)
            self.assertIn("reviewer-bot", json.dumps(tree, ensure_ascii=False))
            from oc_app.modules.team.api.types import same_profile_version
            dev_now = next(role for role in roster["roles"] if role["name"] == "dev")["graph_version"]
            # B3 / decision 3: an unrelated release keeps a pinned dev Task valid.
            self.assertNotEqual(dev_now["generation_uuid"], dev_pin["generation_uuid"])
            self.assertTrue(same_profile_version(dev_pin, dev_now))
            bot = next(role for role in roster["roles"] if role["name"] == "reviewer-bot")
            self.assertEqual(bot["hand"], "codex")
            # R1-S6-1: the member's origin comes from the accepted graph.
            self.assertEqual((bot["origin"], bot["project"]), ("captured", "*"))
            self.assertEqual(next(role for role in roster["roles"] if role["name"] == "dev")["origin"],
                             "builtin")
            self.assertEqual(roster["groups"]["我沉淀的"], 1)
            # R1-S6-3: the Team history row of the approved draft names its member.
            with bound(governor):
                history = services.space_api.history_entries("team")["entries"]
            row = next(row for row in history if row.get("draft_id") == draft["draft_id"])
            self.assertEqual((row["profile"], row["reason"]), ("reviewer-bot", "reviewer"))
            self.assertNotEqual(bot["graph_version"]["generation_uuid"], first)
            # B7: renaming a Profile node keeps its business identity (profile_id),
            # so Project Types and assignments that name "dev" still resolve.
            dev_id = dict(graph.manifest.node_ids)["team/dev"]
            with bound(governor):
                receipt = graph.owner.preview({
                    "schema": "contexture.transaction/v1", "graph_id": graph.graph_id,
                    "base_revision": graph.head().revision, "idempotency_key": "rename-dev",
                    "reason": "rename the dev Profile node", "correlation_id": "rename-dev",
                    "commands": [{"op": "rename_node", "node_id": dev_id, "new_name": "backend"}],
                }, expires_at=later(utc_now(), 300))
                approval = graph.policy.approve(receipt.prepared.approval_subject_digest)
                graph.owner.commit(receipt, approval_ref=approval)
            await graph.publish_head(reason="publish rename")
            status, roster = await get("/v1/team/roster")
            dev = next(role for role in roster["roles"] if role["name"] == "dev")
            self.assertEqual(dev["graph_version"]["node_id"], dev_id)
            self.assertEqual(dev["origin"], "builtin")  # a change keeps a built-in member built in
            # A change to the dev Profile itself needs an explicit upgrade.
            self.assertFalse(same_profile_version(dev_pin, dev["graph_version"]))
            self.assertNotIn("backend", {role["name"] for role in roster["roles"]})
        finally:
            await inbox.put({"type": "lifespan.shutdown"})
            await asyncio.wait_for(outbox.get(), 60)
            await lifespan


if __name__ == "__main__":
    unittest.main(verbosity=2)
