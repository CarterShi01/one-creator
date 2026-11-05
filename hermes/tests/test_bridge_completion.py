import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from hermes.mcp_client import MCPClient, MCPError
from hermes.native_reporting import observe
from hermes.reported import EvidenceOutbox
from hermes.mock.migrate import plan, copy, canonical


class BridgeTests(unittest.TestCase):
    def test_conversation_native_inventory_only_ids(self):
        from hermes.conversation_reporting import record_inventory
        from hermes.reporting import Reporter
        with tempfile.TemporaryDirectory() as folder:
            reporter=Reporter(Path(folder),"conversation")
            record_inventory(reporter,{"data":[{"id":"old-native-session","title":"private","system_prompt":"secret","messages":["transcript"]}]})
            rows=reporter.outbox.pending()
            self.assertEqual(rows[0]["subject"],"old-native-session")
            self.assertNotIn("secret",json.dumps(rows))
            self.assertNotIn("transcript",json.dumps(rows))

    def test_snapshot_restart_and_state_cycle(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"q.sqlite3"
            box=EvidenceOutbox(path,"hermes-mock","conversation")
            first=box.put("a","run","native",{"status":"running"},snapshot=True)
            self.assertEqual(first,EvidenceOutbox(path,"hermes-mock","conversation").put("b","run","native",{"status":"running"},snapshot=True))
            box.put("c","run","native",{"status":"waiting_for_approval"},snapshot=True)
            last=box.put("d","run","native",{"status":"running"},snapshot=True)
            self.assertGreater(last,first)
            self.assertEqual(len(box.pending()),3)

    def test_all_five_roles_same_model_no_old_home_mutation(self):
        from hermes.mock_bootstrap import prepare
        from hermes.mock_runtime import ROLES
        with tempfile.TemporaryDirectory() as folder:
            for role in ROLES:
                home=Path(folder)/role;home.mkdir()
                (home/"sessions.db").write_bytes(b"existing-private-data")
                env={"OC_"+role.upper()+"_MODEL":"chosen-model", "OC_"+role.upper()+"_MODEL_BASE_URL":"https://router.invalid/v1"}
                with patch.dict(os.environ,env):prepare(role,home)
                import yaml
                config=yaml.safe_load((home/"config.yaml").read_text())
                self.assertEqual(config["model"]["default"],"chosen-model")
                self.assertEqual(config["model"]["provider"], "custom")
                template = Path(__file__).resolve().parents[1]/"instances"/role/"config.example.yaml"
                if template.is_file():
                    original = yaml.safe_load(template.read_text())["mcp_servers"]["oc-app"]
                    self.assertEqual(config["mcp_servers"]["oc-app"]["headers"].get("Contexture-Select"),
                                     original["headers"].get("Contexture-Select"))
                self.assertEqual((home/"sessions.db").read_bytes(),b"existing-private-data")

    def test_source_materialization_normalizes_without_mutating_lock(self):
        from ops import source_manager
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);lockfile=root/"input.patch";lockfile.write_bytes(b"patch\r\n")
            lock=SimpleNamespace(id="fixture",patches=(lockfile,),build_path=root/"build/result",commit="a"*40,
                materialization_key="fixture",checkout=root/"checkout")
            calls=[]
            def run(*args):
                calls.append(args)
                if args[1]=="clone":Path(args[-1]).mkdir()
                if "apply" in args:self.assertEqual(Path(args[-1]).read_bytes(),b"patch\n")
            with patch.multiple(source_manager,ROOT=root,BUILD_ROOT=root/"build"), patch.object(source_manager,"validate_checkout"),patch.object(source_manager,"_run",run):
                self.assertEqual(source_manager.materialize(lock),lock.build_path)
            self.assertEqual(lockfile.read_bytes(),b"patch\r\n")
            self.assertTrue((lock.build_path/".oc-source.json").is_file())

    def test_four_reports_match_actual_resident_schema(self):
        import ast
        import asyncio
        import re
        import runpy
        from hermes.resident_sender import report, digest
        root = Path(__file__).resolve().parents[2]
        source = ast.parse((root/"oc_app/modules/resident/application/service.py").read_text())
        from datetime import datetime, timezone
        namespace = {"re": re, "datetime": datetime, "timezone": timezone,
                 "_SECRET_FIELDS": frozenset({"token", "secret", "api_key"})}
        for name in ("refs.py", "model.py"):
            namespace.update(runpy.run_path(str(root/"oc_app/modules/resident/domain"/name)))
        for node in source.body:
            if isinstance(node, ast.FunctionDef):
                exec(compile(ast.Module(body=[node], type_ignores=[]), "resident-functions", "exec"), namespace)
        cls = next(n for n in source.body if isinstance(n, ast.ClassDef) and n.name == "ResidentApplication")
        methods = {n.name: n for n in cls.body if isinstance(n, ast.AsyncFunctionDef) and n.name.startswith("report_")}
        class Receiver:
            result_ref_authorize = None
            async def _require_reported(self, provider_ref):
                if provider_ref != "resident-provider://hermes-mock-test":
                    raise PermissionError()
                from types import SimpleNamespace
                return SimpleNamespace(descriptor=SimpleNamespace(declared_offers=("native.conversation",)))
            def _append_report(self, **kwargs):
                return {"ok": True, "receipt": {"kind": kwargs["kind"], "target_ref": kwargs["target_ref"],
                    "sequence": kwargs["sequence"], "payload_digest": digest(kwargs["payload"])}}
        names = {"capability": "report_provider_observation", "definition": "report_automation_definition",
                 "run": "report_run_transition", "connection": "report_connection_observation"}
        with tempfile.TemporaryDirectory() as folder:
            box=EvidenceOutbox(Path(folder)/"q.sqlite3","hermes-mock","conversation")
            for kind in names:
                box.put(kind,kind,"native",{"state":"ready", "enabled":True, "definition_id":"native"})
            for row in box.pending():
                args, kind, target, sha=report(row,"hermes-mock-test")
                method=methods[names[row["kind"]]]
                exec(compile(ast.Module(body=[method],type_ignores=[]),"resident-api","exec"),namespace)
                result=asyncio.run(namespace[method.name](Receiver(),**args))
                self.assertEqual(result["receipt"],{"kind":kind,"target_ref":target,"sequence":row["sequence"],"payload_digest":sha})

    def test_refs_only_from_disclosure(self):
        class Client(MCPClient):
            def __init__(self):
                pass
            def call(self, name, args):
                nodes = {
                    "root": {"roles": [{"name": "providers", "ref": "p"}, {"name": "automations", "ref": "a"}, {"name": "connections", "ref": "c"}]},
                    "p": {"tools": [{"name": "report-observation", "ref": "opaque-provider"}]},
                    "c": {"tools": [{"name": "report-observation", "ref": "opaque-connection"}]},
                    "a": {"roles": [{"name": "definitions", "ref": "d"}, {"name": "runs", "ref": "r"}]},
                    "d": {"tools": [{"name": "report", "ref": "opaque-definition"}]},
                    "r": {"tools": [{"name": "report", "ref": "opaque-run"}]},
                }
                return {"structuredContent": ({"roles": [{"name": "resident", "ref": "root"}]}
                    if name == "contexture_discover" else nodes[args["ref"]])}
        self.assertEqual(Client().report_refs(), {k: "opaque-" + v for k, v in {
            "capability": "provider", "connection": "connection", "definition": "definition", "run": "run"}.items()})

    def test_native_status_no_output(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,
                {"HERMES_NATIVE_REPORT_STATE": folder, "HERMES_INSTANCE": "conversation"}):
            row = {"run_id": "run_a", "session_id": "old-session", "status": "running", "updated_at": 1,
                   "output": "private transcript", "error": "secret", "metadata": {"token": "secret"}}
            observe(row)
            observe(row)
            row.update(status="completed", updated_at=2, usage={"total_tokens": 12})
            observe(row)
            rows = EvidenceOutbox(Path(folder)/"provider-evidence.sqlite3", "hermes-mock", "conversation").pending()
            self.assertEqual([r["kind"] for r in rows], ["definition", "run", "run"])
            self.assertNotIn("secret", json.dumps(rows))
            self.assertNotIn("private transcript", json.dumps(rows))

    def test_copy_preserves_old_rejects_reuse(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); src = root/"old"; src.mkdir()
            (src/"jobs.json").write_text('{"old":true}')
            value = plan(src, root/"new")
            sha = hashlib.sha256(canonical(value)).hexdigest()
            with self.assertRaises(ValueError):
                copy(value, sha)
            self.assertFalse((root/"new").exists())
            self.assertTrue(copy(value, sha, writers_stopped=True)["source_preserved"])
            self.assertEqual((src/"jobs.json").read_bytes(), (root/"new/jobs.json").read_bytes())
            with self.assertRaises(ValueError):
                copy(value, sha, writers_stopped=True)

    def test_migration_symlink_and_stale(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); src=root/"old"; src.mkdir(); f=src/"data"; f.write_text("old")
            value=plan(src,root/"new"); f.write_text("changed")
            with self.assertRaises(ValueError):
                copy(value,hashlib.sha256(canonical(value)).hexdigest(),writers_stopped=True)
            self.assertFalse((root/"new").exists())
            (src/"link").symlink_to(f)
            with self.assertRaises(ValueError): plan(src,root/"new")


class FacadeTests(unittest.IsolatedAsyncioTestCase):
    async def test_mock_ui_login_and_existing_home_turn(self):
        import base64
        from aiohttp import web, CookieJar
        from aiohttp.test_utils import TestClient, TestServer
        from hermes.mock.facade import create_app
        calls=[]
        async def native(request):
            body=await request.json();calls.append(body)
            return web.json_response({"run_id":"run_fixture", "status":"started"},status=202)
        app=web.Application();app.router.add_post("/v1/runs",native)
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder)/"index.html").write_text("mock artifact fixture")
            async with TestServer(app) as server:
                facade=create_app(origin="http://localhost:8788", password="x"*24, upstream=str(server.make_url("")),
                    api_key="private", static=folder,secure=False)
                async with TestClient(TestServer(facade),cookie_jar=CookieJar(unsafe=True)) as client:
                    h={"Host":"localhost:8788"}
                    response=await client.get("/",headers=h);self.assertEqual(response.status,401)
                    h["Authorization"]="Basic "+base64.b64encode(("owner:"+"x"*24).encode()).decode()
                    response=await client.get("/",headers=h);self.assertEqual(response.status,200)
                    h.pop("Authorization");h["Origin"]="http://localhost:8788"
                    response=await client.post("/api/assistant/turns",headers=h,json={"message":"fixture", "session_id":"original-native-home"})
                    self.assertEqual(response.status,200)
                    self.assertEqual((await response.json())["session_id"],"original-native-home")
                    self.assertEqual(calls,[{"input":"fixture","session_id":"original-native-home"}])

    async def test_private_auth_origin_and_native_identity(self):
        from aiohttp import web, CookieJar
        from aiohttp.test_utils import TestClient, TestServer
        from hermes.mock.facade import create_app
        seen=[]
        async def upstream(request):
            seen.append((request.headers.get("Authorization"), request.headers.get("Cookie")))
            return web.json_response({"features": {"run_submission": True}})
        app=web.Application(); app.router.add_get("/v1/capabilities",upstream)
        async with TestServer(app) as server:
            origin="http://localhost:8788"
            facade=create_app(origin=origin,password="x"*24,upstream=str(server.make_url("")),api_key="private-native",secure=False)
            async with TestClient(TestServer(facade),cookie_jar=CookieJar(unsafe=True)) as client:
                h={"Host":"localhost:8788","Origin":origin}
                response=await client.get("/api/assistant/capabilities",headers=h)
                self.assertEqual(response.status,401)
                response=await client.post("/api/auth/login",json={"password":"x"*24},headers=h)
                self.assertEqual(response.status,200)
                self.assertIn("HttpOnly",response.headers["Set-Cookie"])
                response=await client.get("/api/assistant/capabilities",headers=h)
                self.assertEqual(response.status,200)
                self.assertEqual(seen,[("Bearer private-native",None)])
                for headers in ({"Host":"localhost:8788","Origin":"https://oc.invalid"},{"Host":"oc.invalid","Origin":origin}):
                    response=await client.post("/api/assistant/turns",json={"message":"test"},headers=headers)
                    self.assertEqual(response.status,403)
                response=await client.post("/api/assistant/turns",data="{}",headers=h)
                self.assertEqual(response.status,415)
                response=await client.post("/api/assistant/turns",json={"message":"x"*70000},headers=h)
                self.assertEqual(response.status,413)