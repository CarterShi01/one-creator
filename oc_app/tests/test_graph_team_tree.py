"""Accepted human metadata; native Journal journeys require the parent runner."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import socket
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import httpx
import uvicorn
from contexture.core.graph.errors import GraphError

from oc_app.bootstrap.graph_team import TEAM_EXTENSION, CatalogEvidence
from oc_app.tests.test_graph_bootstrap import LATER
from oc_app.tests.test_graph_http import journey, request
from oc_app.tests.test_graph_native import GENERATION_ONE, GENERATION_TWO
from oc_app.tests.test_graph_team import fixture


def record_wire(name: str, value: dict) -> None:
    destination = os.environ.get("OC_TEAM_TREE_WIRE_EVIDENCE_DIR")
    if destination:
        (Path(destination) / f"{name}.json").write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class AcceptedTeamTreeTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_compiled_team_root_and_profile_metadata_without_name_identity(self):
        _, _, projection, catalog, evidence, _, team = fixture(team_root=True)
        evidence.value = replace(evidence.value, selection=evidence.value.selection | {"team-id"})
        current = lambda evidence=evidence: CatalogEvidence(evidence.value.context, evidence.value.selection)
        with catalog.bind(projection, evidence=current(), current=current):
            team.list_roster()
            value = json.loads(json.dumps(catalog.tree()))
            self.assertEqual(value["schema"], "oc.team-tree/2")
            self.assertEqual(value["catalog"]["nodes"][0]["name"], "accepted-group")
            self.assertEqual(value["identities"][0]["node_id"], "team-id")
            self.assertEqual(value["roster"][0]["graph_version"]["node_id"], "profile-id")
            self.assertFalse(value["roster"][0]["assignable"])
            self.assertNotIn("definition_digest", json.dumps(value))
            self.assertNotIn("instruction_template", json.dumps(value))
            self.assertEqual(dict(projection.plan.definition.nodes["team-id"].extensions)[TEAM_EXTENSION], {"schema": "oc.team-root/v1"})

    async def test_tree_refuses_missing_root_and_partial_authorized_profile(self):
        for selected, expected in [
            ({"profile-id", "skill-id", "tool-id"}, "permission_denied"),
            ({"team-id", "profile-id", "skill-id"}, "team_tree_partial"),
            ({"team-id", "skill-id"}, "team_tree_partial"),
        ]:
            _, _, projection, catalog, evidence, _, _ = fixture(team_root=True)
            evidence.value = replace(evidence.value, selection=frozenset(selected))
            current = lambda evidence=evidence: CatalogEvidence(evidence.value.context, evidence.value.selection)
            with catalog.bind(projection, evidence=current(), current=current):
                with self.assertRaises(GraphError) as failure:
                    catalog.tree()
                self.assertEqual(failure.exception.code, expected)

    async def test_filtered_empty_team_has_no_hidden_structure_digest_or_profile(self):
        _, _, projection, catalog, evidence, _, _ = fixture(team_root=True)
        evidence.value = replace(evidence.value, selection=frozenset({"team-id"}))
        current = lambda: CatalogEvidence(evidence.value.context, evidence.value.selection)
        with catalog.bind(projection, evidence=current(), current=current):
            value = json.loads(json.dumps(catalog.tree()))
            self.assertEqual(value["roster"], [])
            self.assertEqual(value["catalog"]["counts"], {"role": 1, "skill": 0, "tool": 0})
            self.assertNotIn("profile-id", json.dumps(value))

    async def test_old_accepted_graph_without_typed_team_root_is_honestly_unsupported(self):
        _, _, projection, catalog, evidence, _, _ = fixture()
        current = lambda: CatalogEvidence(evidence.value.context, evidence.value.selection)
        with catalog.bind(projection, evidence=current(), current=current):
            with self.assertRaises(GraphError) as failure:
                catalog.tree()
            self.assertEqual(failure.exception.code, "team_tree_unsupported")


class NativeTeamTreeJourneyTests(unittest.IsolatedAsyncioTestCase):
    async def test_journal_rename_attach_release_retains_old_pin_and_fresh_tree_roster(self):
        async with journey(team_root=True) as j:
            status, before = await request(j.app, token=j.token, path="/v1/team/tree")
            self.assertEqual(status, 200)
            record_wire("before", before)
            entered, finish = threading.Event(), threading.Event()
            original = j.catalog.tree

            def held():
                value = original()
                entered.set()
                if not finish.wait(10):
                    raise RuntimeError("fixture_worker_timeout")
                return value

            with patch.object(j.catalog, "tree", held):
                old = asyncio.create_task(request(j.app, token=j.token, path="/v1/team/tree"))
                try:
                    self.assertTrue(await asyncio.to_thread(entered.wait, 10))
                    transaction = {
                        "schema": "contexture.transaction/v1",
                        "graph_id": "oc.runtime.team-fixture", "base_revision": "1",
                        "idempotency_key": "tree-rename", "reason": "Approved Team upgrade",
                        "approval_ref": "approved", "correlation_id": "tree-upgrade",
                        "commands": [
                            {"op": "rename_node", "node_id": "profile-id", "new_name": "renamed"},
                            {"op": "create_node", "node": {
                                "node_id": "extra-id", "kind": "skill", "name": "extra",
                                "description": "New accepted skill",
                                "instruction_template": {
                                    "parts": [{"kind": "Text", "text": "New accepted skill"}],
                                },
                            }},
                            {"op": "attach_node", "node_id": "extra-id", "target": {
                                "parent_id": "profile-id", "slot": "skills", "position": 1}},
                        ],
                    }
                    j.owner.commit(j.owner.preview(transaction, expires_at=LATER))
                    j.release(1)
                    await j.coordinator.prepare(attempt_id=GENERATION_TWO, generation_id=GENERATION_TWO)
                    j.state.selection |= {"extra-id"}
                    self.assertFalse(old.done())
                finally:
                    finish.set()
                status, retained = await old
            self.assertEqual(status, 200)
            self.assertEqual(retained["view"]["generation_uuid"], GENERATION_ONE)
            self.assertEqual(retained["roster"][0]["graph_version"]["skill_node_ids"], ["skill-id"])
            record_wire("retained", retained)
            status, after = await request(j.app, token=j.token, path="/v1/team/tree")
            self.assertEqual(status, 200)
            self.assertEqual(after["view"]["generation_uuid"], GENERATION_TWO)
            self.assertEqual(after["roster"][0]["graph_version"]["revision"], "2")
            self.assertEqual(after["catalog"]["nodes"][1]["name"], "renamed")
            self.assertEqual(after["roster"][0]["name"], "worker")
            self.assertEqual(after["roster"][0]["graph_version"]["skill_node_ids"], ["extra-id", "skill-id"])
            self.assertEqual(after["catalog"]["counts"], {"role": 2, "skill": 2, "tool": 1})
            record_wire("after", after)
            j.state.selection -= {"tool-id"}
            status, partial = await request(j.app, token=j.token, path="/v1/team/tree")
            self.assertEqual(status, 503)
            self.assertEqual(partial["detail"], "team_tree_partial")

    async def test_current_actor_permission_revocation_and_unsupported_are_not_empty_success(self):
        async with journey(team_root=True) as j:
            status, _ = await request(j.app, path="/v1/team/tree")
            self.assertEqual(status, 401)
            j.state.alternate = True
            status, _ = await request(j.app, token=j.token, path="/v1/team/tree")
            self.assertEqual(status, 403)
            j.state.alternate = False
            j.state.authority_denied = True
            status, _ = await request(j.app, token=j.token, path="/v1/team/tree")
            self.assertEqual(status, 403)
            j.state.authority_denied = False
            original = j.catalog.tree

            def revoked():
                result = original()
                j.state.revoked = True
                return result

            with patch.object(j.catalog, "tree", revoked):
                messages = []
                status, _ = await request(j.app, token=j.token, path="/v1/team/tree", messages=messages)
            self.assertEqual(status, 403)
            self.assertEqual(len([item for item in messages if item["type"] == "http.response.start"]), 1)
        async with journey() as j:
            status, value = await request(j.app, token=j.token, path="/v1/team/tree")
            self.assertEqual(status, 503)
            self.assertEqual(value["detail"], "team_tree_unsupported")

    async def test_actual_loopback_team_metadata_has_no_native_tool_execution(self):
        async with journey(team_root=True) as j:
            from oc_app.bootstrap.graph_native import NativeToolAdapter

            async def application(scope, receive, send):
                await j.app.try_handle(scope, receive, send)

            listener = socket.socket()
            listener.bind(("127.0.0.1", 0))
            listener.listen(16)
            port = listener.getsockname()[1]
            server = uvicorn.Server(uvicorn.Config(application, lifespan="off", log_level="error"))
            task = asyncio.create_task(server.serve(sockets=[listener]))
            try:
                for _ in range(100):
                    if server.started:
                        break
                    await asyncio.sleep(0.02)
                self.assertTrue(server.started)
                with patch.object(NativeToolAdapter, "call", side_effect=AssertionError("Metadata must not execute")) as execute:
                    async with httpx.AsyncClient() as client:
                        response = await client.get(f"http://127.0.0.1:{port}/v1/team/tree",
                            headers={"authorization": f"Bearer {j.token}"})
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(response.json()["source"], "accepted-graph")
                        self.assertEqual(execute.call_count, 0)
                        panel_listener = socket.socket()
                        panel_listener.bind(("127.0.0.1", 0))
                        panel_port = panel_listener.getsockname()[1]
                        panel_listener.close()
                        node_path = os.environ.get("OC_NODE") or shutil.which("node")
                        panel = Path.cwd() / "cockpit/panel"
                        if node_path is None or not (panel / "dist/panel/src/server.js").is_file():
                            # Explicit precondition, never a silent skip: this journey runs
                            # the real built Panel (cd cockpit/panel && npm ci && npm run build).
                            self.fail("Actual Panel journey needs node (OC_NODE or PATH) and a built Panel")
                        node = Path(node_path)
                        environment = dict(os.environ)
                        environment.update({
                            "OC_PANEL_HOST": "127.0.0.1", "OC_PANEL_PORT": str(panel_port),
                            "OC_APP_BASE_URL": f"http://127.0.0.1:{port}",
                            "OC_LOGIN_BYPASS": "1", "OC_LOGIN_BYPASS_PRINCIPAL_TOKEN": j.token,
                            "OC_HOME_ENABLED": "0", "OC_IDENTITY_PROVIDER": "", "OC_OIDC_PROVIDER_ENABLED": "0",
                            "OC_ROLE_MAP_PATH": "must-not-read-static-artifact.json",
                        })
                        process = await asyncio.create_subprocess_exec(
                            str(node), "dist/panel/src/server.js", cwd=panel, env=environment,
                            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                        )
                        try:
                            for _ in range(100):
                                try:
                                    health = await client.get(f"http://127.0.0.1:{panel_port}/api/health")
                                    if health.status_code == 200:
                                        break
                                except httpx.ConnectError:
                                    pass
                                await asyncio.sleep(0.05)
                            else:
                                self.fail("Actual Panel server did not become ready")
                            bff = await client.get(f"http://127.0.0.1:{panel_port}/api/team/tree")
                            self.assertEqual(bff.status_code, 200, bff.text)
                            self.assertEqual(bff.headers["cache-control"], "private, no-store")
                            self.assertEqual(bff.json()["view"]["generation_uuid"], GENERATION_ONE)
                            again = await client.get(f"http://127.0.0.1:{panel_port}/api/team/tree",
                                headers={"if-none-match": bff.headers["etag"]})
                            self.assertEqual(again.status_code, 200)
                            record_wire("actual-bff", bff.json())
                            j.state.revoked = True
                            denied = await client.get(f"http://127.0.0.1:{panel_port}/api/team/tree")
                            self.assertEqual(denied.status_code, 403)
                            self.assertEqual(execute.call_count, 0)
                        finally:
                            if process.returncode is None:
                                process.terminate()
                            logs, _ = await process.communicate()
                            destination = os.environ.get("OC_TEAM_TREE_WIRE_EVIDENCE_DIR")
                            if destination:
                                (Path(destination) / "actual-bff-server.log").write_bytes(logs or b"")
            finally:
                server.should_exit = True
                await task
                listener.close()
