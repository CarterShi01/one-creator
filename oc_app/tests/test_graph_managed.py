"""Production managed composition (P1): seed -> serve -> change -> hot release.

Uses the real cold-compiled OC Runtime (480 nodes), the reviewed seed
manifest, the production OCHostPolicy and the native bridge. Only request
identities are constructed here (as an authenticated transport would).
No business Tool is invoked.
"""

import os
import tempfile
import unittest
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
    def test_static_default_and_explicit_managed_store(self):
        self.assertEqual(ManagedGraphSettings.from_env({}).mode, "static")
        with self.assertRaises(ValueError):
            ManagedGraphSettings.from_env({"OC_GRAPH_MODE": "managed"})
        with self.assertRaises(ValueError):
            ManagedGraphSettings.from_env({"OC_GRAPH_MODE": "managed", "OC_GRAPH_STORE": "relative"})
        with self.assertRaises(ValueError):
            ManagedGraphSettings.from_env({"OC_GRAPH_MODE": "shadow"})
        managed = ManagedGraphSettings.from_env({"OC_GRAPH_MODE": "managed", "OC_GRAPH_STORE": "/srv/g"})
        self.assertEqual((managed.mode, str(managed.store)), ("managed", "/srv/g"))

    def test_committed_seed_covers_the_runtime(self):
        compiled, _, _ = cold_runtime()
        manifest = load_seed_manifest()
        manifest.validate(compiled, "runtime")
        self.assertEqual(manifest.graph_id, "oc.runtime.main")


class ManagedCompositionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = storage_root()
        compiled, _, catalog = cold_runtime(storage_root=str(self.root / "storage"),
                                            gateway=object(), plan_lease_refresher=object())
        self.compiled = compiled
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
                self.assertEqual(len(nodes), 480)
                self.assertIs(nodes[self.ids["work"]].mutable, False)
                self.assertIs(nodes[self.ids["account"]].mutable, False)
                self.assertIs(nodes[self.ids["team/ops"]].mutable, False)
                self.assertIs(nodes[self.ids["team/dev"]].mutable, True)
                self.assertEqual(nodes[self.ids["team"]].mutable, "inherit")
                digest = head.definition_digest
            async with self.graph.administration():
                self.assertTrue(self.graph.initialized())
                with patch.object(self.graph.owner, "preview_bootstrap", side_effect=AssertionError("reseed")):
                    self.graph.seed()
                self.assertEqual(self.graph.head().definition_digest, digest)

    async def test_unseeded_store_refuses_to_serve(self):
        with self.assertRaises(GraphError) as refused:
            async with self.graph.serving():
                pass
        self.assertEqual(refused.exception.code, "graph_not_found")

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
        async with self.graph.administration():
            self.graph.seed()
        options = ContextureOptions(transport="streamable-http", host="127.0.0.1", port=18932,
                                    allow_anonymous=True)
        with patch.object(service.OpenVikingConfig, "from_env"), \
             patch.object(service, "OpenVikingStore"), \
             patch("oc_app.bootstrap.storage.configure_storage", return_value=(object(), object())), \
             patch.object(service, "compile_application", return_value=self.compiled), \
             patch.object(service, "build_http_api", return_value=object()), \
             patch.object(service, "transport_security", return_value=object()):
            host = service.build_service_host(options, graph_config=GraphRuntimeConfig("managed"),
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
            self.assertEqual((status["ok"], status["nodes"]), (True, 480))

    async def test_team_draft_one_approval_publishes_automatically(self):
        import asyncio

        import yaml
        governor = Principal(subject="founder", scopes=frozenset({"oc:founder"}),
                             claims={"founder": True, "permissions": ["team.govern", "team.optimize"]})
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
                decided = team.decide_draft(draft_id=draft["draft_id"], decision="approve",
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
                                            gateway=object(), plan_lease_refresher=object())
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
        with patch.object(service.OpenVikingConfig, "from_env"), \
             patch.object(service, "OpenVikingStore"), \
             patch("oc_app.bootstrap.storage.configure_storage", return_value=(object(), object())), \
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
        inbox: asyncio.Queue = asyncio.Queue()
        outbox: asyncio.Queue = asyncio.Queue()
        await inbox.put({"type": "lifespan.startup"})
        lifespan = asyncio.create_task(host.mcp({"type": "lifespan", "asgi": {"version": "3.0"}},
                                                inbox.get, outbox.put))
        self.assertEqual((await asyncio.wait_for(outbox.get(), 120))["type"], "lifespan.startup.complete")
        try:
            status, roster = await get("/v1/team/roster")
            self.assertEqual(status, 200, roster)
            names = {role["name"] for role in roster["roles"]}
            self.assertIn("dev", names)
            self.assertNotIn("reviewer-bot", names)
            first = graph.status().generation_id
            dev = next(role for role in roster["roles"] if role["name"] == "dev")
            self.assertEqual(dev["graph_version"]["generation_uuid"], first)
            body = yaml.safe_dump({"schema": "oc.team-graph-draft/1", "op": "add_profile",
                                   "profile": "reviewer-bot", "hand": "codex",
                                   "description": "Reviews pull requests",
                                   "instructions": "Review every PR for risk before merge."})
            team = services.team_api
            with bound(governor):
                draft = team.create_draft(kind="role", title="reviewer", reason="new profile",
                                          name="reviewer-bot", target_scope="role", body=body)["draft"]
                review = team.review_draft_graph(draft_id=draft["draft_id"], proposal_id="")["review"]
                decided = team.decide_draft(draft_id=draft["draft_id"], decision="approve",
                                            reviewed_digest=review["review_digest"])
                self.assertTrue(decided["ok"], decided)
            for _ in range(600):
                if graph.status().generation_id != first and graph.status().readiness == "ready":
                    break
                await asyncio.sleep(0.1)
            status, roster = await get("/v1/team/roster")
            self.assertEqual(status, 200, roster)
            bot = next(role for role in roster["roles"] if role["name"] == "reviewer-bot")
            self.assertEqual(bot["hand"], "codex")
            self.assertNotEqual(bot["graph_version"]["generation_uuid"], first)
        finally:
            await inbox.put({"type": "lifespan.shutdown"})
            await asyncio.wait_for(outbox.get(), 60)
            await lifespan


if __name__ == "__main__":
    unittest.main(verbosity=2)
