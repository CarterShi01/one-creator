"""Offline loopback HTTP: real Hermes client, compiled OC roles and Account auth."""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from contexture import Channels, Contexture
from contexture.server import Auth, ContextureOptions, compile_application
import uvicorn

from oc_app.bootstrap.services import ApplicationServices
from oc_app.capabilities.account import AccountRole
from oc_app.capabilities.resident import ResidentRole
from oc_app.hosts.service.mcp import build_mcp_surface
from oc_app.modules.account.adapters import credentials, users
from oc_app.modules.account.adapters.credentials import AccountCredentialTokenVerifier
from oc_app.modules.authorization.adapters import LegacyAccountImporter, SqlAuthorizationRepository
from oc_app.tests.account_sql_fixture import account_store, bind

NOW = "2026-11-05T10:00:00Z"


@contextmanager
def public_server(declarations=True, *, json_response=True):
    """No patched client, capability, auth verifier or schema in this fixture."""
    with tempfile.TemporaryDirectory(prefix="resident-public-mcp-", dir="/tmp") as directory:
        root = Path(directory)
        from storage.api import StorageCatalog
        store = account_store(StorageCatalog(storage_root=root).location("oc.object-db").path)
        with bind(store):
            users.ensure_owner("fixture-owner")
            users.invite_identity("reporter", "reporter@example.test")
            users.authenticate_identity("https://fixture.test", "reporter-subject", "reporter@example.test")
            users.invite_identity("stranger", "stranger@example.test")
            users.authenticate_identity("https://fixture.test", "stranger-subject", "stranger@example.test")
            tokens = {who: credentials.issue(who, owner=who, engine="mcp")["token"]
                      for who in ("reporter", "stranger")}
            accounts = users.list_users()["users"]
        repository = SqlAuthorizationRepository(factory=store.factory)
        importer = LegacyAccountImporter(repository)
        plan = importer.plan(tenant_id="fixture", accounts=accounts, now=NOW)
        importer.apply(plan, approved_digest=plan.source_digest, activated_at=NOW)
        raw = [{"id": name, "display_name": name, "offers": ["native.cron"],
                "reporter_principal_ids": [who], "ttl_seconds": 300}
               for name, who in (("hermes", "reporter"), ("other", "stranger"))]
        with patch.dict("os.environ", {"OC_RESIDENT_REPORTED_PROVIDERS_JSON": json.dumps(raw if declarations else [])}):
            services = ApplicationServices(storage_root=root, tenant_id="fixture",
                authorization_enforced=True, clock=lambda: NOW,
                account_session_secret="offline-fixture-" + "x" * 32)
        class Runtime(Channels):
            def __init__(self):
                self.services = services
        compiled = compile_application(Contexture(name="resident-public-fixture",
            roots=(ResidentRole, AccountRole), channels=Runtime))
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
        auth = Auth(verifier=AccountCredentialTokenVerifier(store=store),
                    issuer="https://fixture.test", resource=url)
        surface = build_mcp_surface(compiled, ContextureOptions(transport="streamable-http",
            auth=auth, sdk_overrides={"json_response": json_response}))
        trace = []
        async def traced(scope, receive, send):
            if scope["type"] == "http":
                trace.append(dict(scope["headers"]))
            await surface.application(scope, receive, send)
        server = uvicorn.Server(uvicorn.Config(traced, log_level="critical", lifespan="on"))
        ready = threading.Event()
        original = server.startup
        async def startup(*args, **kwargs):
            await original(*args, **kwargs)
            ready.set()
        server.startup = startup
        thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
        thread.start()
        try:
            if not ready.wait(30):
                raise AssertionError("local MCP HTTP server failed startup")
            yield services, store, tokens, url, trace
        finally:
            server.should_exit = True
            thread.join(10)
            sock.close()
            if thread.is_alive():
                raise AssertionError("local MCP HTTP server did not stop")


class PublicResidentMcpTests(unittest.TestCase):
    def setUp(self):
        # Do not contaminate the product cold-import source-boundary checks.
        existing = set(sys.modules)
        from hermes.mcp_client import MCPClient as client_type, MCPError as error_type
        from hermes.resident_sender import report as translate
        global MCPClient, MCPError, report
        MCPClient, MCPError, report = client_type, error_type, translate
        self.addCleanup(lambda: [sys.modules.pop(name, None) for name in tuple(sys.modules)
            if name not in existing and (name == "hermes" or name.startswith("hermes."))])

    def rejected(self, client, ref, args, services, kind, target):
        before = services.resident_report_repository.latest(kind, target)
        with self.assertRaises(MCPError):
            client.content(client.invoke(ref, args))
        self.assertEqual(services.resident_report_repository.latest(kind, target), before)

    def test_durable_mock_outbox_interleaving_and_lost_ack_restart(self):
        from hermes.reported import EvidenceOutbox
        with public_server() as (services, store, tokens, url, trace), tempfile.TemporaryDirectory(dir="/tmp") as directory:
            path = Path(directory) / "outbox.sqlite3"
            box = EvidenceOutbox(path, "hermes-mock", "cron")
            events = (("capability", "cron", {"state": "ready"}),
                ("definition", "daily", {}), ("definition", "weekly", {}),
                ("run", "run-1", {"definition_id": "daily", "state": "running"}),
                ("connection", "oc-mcp", {"state": "ready"}),
                ("capability", "cron", {"state": "ready"}),
                ("run", "run-1", {"definition_id": "daily", "state": "completed"}),
                ("connection", "oc-mcp", {"state": "degraded"}))
            for number, (kind, subject, facts) in enumerate(events):
                box.put(f"event-{number}", kind, subject, facts)
            client = MCPClient(url, tokens["reporter"])
            refs = client.report_refs()
            # Receiver commits successfully but local acknowledgement persistence fails.
            import sqlite3
            with box.connect() as db:
                db.execute("CREATE TRIGGER lose_ack BEFORE UPDATE OF acknowledged ON evidence "
                           "BEGIN SELECT RAISE(ABORT, 'fixture lost local ack'); END")
            with self.assertRaises(sqlite3.IntegrityError):
                box.deliver_one(client, refs, "hermes")
            self.assertEqual(len(box.pending()), len(events))
            self.assertEqual(services.resident_report_repository.latest("provider", "resident-provider://hermes")["sequence"], 1)
            with box.connect() as db:
                db.execute("DROP TRIGGER lose_ack")
            restarted = EvidenceOutbox(path, "hermes-mock", "cron")
            delivered = 0
            while restarted.deliver_one(client, refs, "hermes"):
                delivered += 1
            self.assertEqual(delivered, len(events))
            self.assertEqual(restarted.pending(), [])
            expected = {("provider", "resident-provider://hermes"): 2,
                ("definition", "resident-automation://hermes/daily"): 1,
                ("definition", "resident-automation://hermes/weekly"): 1,
                ("run", "resident-run://hermes/daily/run-1"): 2,
                ("connection", "resident-connection://hermes/oc-mcp"): 2}
            for (kind, target), sequence in expected.items():
                stored = services.resident_report_repository.latest(kind, target)
                self.assertEqual(stored["sequence"], sequence)
            with services.relational.connect() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM oc_resident_report").fetchone()[0], len(events))

    def test_real_sender_disclosure_schema_and_receipts(self):
        with public_server() as (services, store, tokens, url, trace):
            client = MCPClient(url, tokens["reporter"])
            refs = client.report_refs()
            tools = client._rpc("tools/list", {})
            self.assertIn("contexture_invoke", {tool["name"] for tool in tools["tools"]})
            self.assertEqual(set(refs), {"capability", "definition", "run", "connection"})
            schemas = {}
            for kind, ref in refs.items():
                opened = client.content(client.call("contexture_open", {"ref": ref}))
                schemas[kind] = opened["input_schema"]
                self.assertIn("generation" if kind != "run" else "sequence",
                              opened["input_schema"]["properties"])
                number = opened["input_schema"]["properties"]["sequence" if kind == "run" else "generation"]
                self.assertEqual(number["type"], "integer")
                self.assertEqual(number["exclusiveMinimum"], 0)
            for kind, subject, facts in (("capability", "cron", {"state": "ready"}),
                    ("definition", "daily", {}), ("run", "run-1", {"definition_id": "daily", "state": "running"}),
                    ("connection", "oc-mcp", {"state": "ready"})):
                row = {"kind": kind, "subject": subject, "facts": facts, "sequence": 1,
                       "instance": "cron", "observed_at": NOW, "digest": "a" * 64, "event_id": kind + "-1"}
                args, stored_kind, target, payload_digest = report(row, "hermes")
                from jsonschema import validate
                validate(args, schemas[kind])
                result = client.content(client.invoke(refs[kind], args))
                self.assertTrue(result["created"], result)
                self.assertFalse(client.content(client.invoke(refs[kind], args))["created"])
                stored = services.resident_report_repository.latest(stored_kind, target)
                self.assertEqual(stored["reporter_principal_id"], "reporter")
                self.assertEqual(stored["payload_digest"], payload_digest)
                self.assertEqual(result["receipt"]["payload_digest"], payload_digest)
                sequence_key = "sequence" if kind == "run" else "generation"
                self.rejected(client, refs[kind], {**args, sequence_key: True,
                    "idempotency_key": kind + "-bool"}, services, stored_kind, target)
                next_args = {**args, sequence_key: 2, "idempotency_key": kind + "-2"}
                self.assertTrue(client.content(client.invoke(refs[kind], next_args))["created"])
                self.assertFalse(client.content(client.invoke(refs[kind], next_args))["created"])
                self.assertEqual(services.resident_report_repository.latest(stored_kind, target)["sequence"], 2)
            # Report facts do not gain account administration via an ordinary Hand.
            principal = asyncio.run(AccountCredentialTokenVerifier(store=store).verify(tokens["reporter"]))
            self.assertNotIn("oc:founder", principal.scopes)
            from contexture.core.principal import bound
            with bound(principal):
                self.assertFalse(services.caller().founder)
                self.assertNotIn("account.manage", services.caller().permissions)
            self.assertIsNone(client._session_id)  # Contexture deliberately serves stateless HTTP.
            self.assertIn(b"text/event-stream", trace[0][b"accept"])
            self.assertNotIn(b"mcp-protocol-version", trace[0])
            self.assertTrue(all(h[b"contexture-select"] == b"resident" for h in trace))
            self.assertTrue(all(b"mcp-protocol-version" in h for h in trace[1:]))
            self.assertTrue(all(b"mcp-session-id" not in h for h in trace))

    def test_sse_sequence_terminal_time_offers_refs_and_cross_provider(self):
        with public_server(json_response=False) as (services, store, tokens, url, trace):
            client = MCPClient(url, tokens["reporter"])
            refs = client.report_refs()
            row = {"kind": "capability", "subject": "cron", "facts": {"state": "ready"},
                   "sequence": 1, "instance": "cron", "observed_at": NOW,
                   "digest": "a" * 64, "event_id": "provider-1"}
            provider, kind, target, _ = report(row, "hermes")
            client.content(client.invoke(refs["capability"], provider))
            variants = [
                {"generation": 3, "idempotency_key": "gap"},
                {"generation": 0, "idempotency_key": "zero"},
                {"generation": True, "idempotency_key": "bool"},
                {"generation": 2, "observed_at": "not-a-time", "idempotency_key": "time"},
                {"generation": 2, "offers": ["account.manage"], "idempotency_key": "ceiling"},
                {"generation": 1, "evidence_digest": "b" * 64, "idempotency_key": "conflict"},
                {"generation": 2, "evidence_digest": "b" * 64},
            ]
            for change in variants:
                with self.subTest(change=change):
                    self.rejected(client, refs["capability"], {**provider, **change}, services, kind, target)
            second = {**provider, "generation": 2, "state": "degraded", "idempotency_key": "provider-2"}
            self.assertTrue(client.content(client.invoke(refs["capability"], second))["created"])
            self.rejected(client, refs["capability"], {**provider, "idempotency_key": "stale"}, services, kind, target)
            other, other_kind, other_target, _ = report(row, "other")
            self.rejected(client, refs["capability"], other, services, other_kind, other_target)
            stranger = MCPClient(url, tokens["stranger"])
            self.rejected(stranger, refs["capability"], provider, services, kind, target)

            # Use real owner authorization and Project repository, not a ref callback stub.
            from oc_app.modules.project.application import ProjectApplication
            project_writer = ProjectApplication(services.project_repository,
                type_role_resolver=lambda _: {"required_roles": [], "unresolved_types": [], "complete": True})
            for slug, owner in (("visible", "reporter"), ("private", "stranger")):
                project_writer.upsert_project(slug=slug, title=slug, description="fixture", types=[])
                services.authorization_api.create_project_scope("fixture", slug, owner, now=NOW)
            run_row = {**row, "kind": "run", "subject": "run-1", "event_id": "run-1",
                       "facts": {"state": "running", "definition_id": "daily"}}
            run_args, kind, target, _ = report(run_row, "hermes")
            self.assertTrue(client.content(client.invoke(refs["run"],
                {**run_args, "result_refs": ["project://visible"]}))["created"])
            for ref in ("unknown://secret", "project://private", "project://missing"):
                self.rejected(client, refs["run"], {**run_args, "sequence": 2,
                    "idempotency_key": "denied-" + ref, "result_refs": [ref]}, services, kind, target)
            self.rejected(client, refs["run"], {**run_args, "sequence": 2,
                "idempotency_key": "cross-run", "automation_ref": "resident-automation://other/daily"},
                services, kind, target)
            done = {**run_args, "sequence": 2, "state": "succeeded", "idempotency_key": "done",
                    "result_refs": ["project://visible"], "usage": {"output_tokens": 20}}
            self.assertTrue(client.content(client.invoke(refs["run"], done))["created"])
            self.assertFalse(client.content(client.invoke(refs["run"], done))["created"])
            self.rejected(client, refs["run"], {**run_args, "sequence": 3,
                "idempotency_key": "rollback"}, services, kind, target)
            services.resident_api.registrations[0].descriptor.clock = lambda: "2026-11-05T11:00:00Z"
            view = client.content(client.call("contexture_invoke_read_only", {
                "ref": "resident/providers/get", "arguments": {"provider_ref": provider["provider_ref"]}}))
            self.assertNotEqual(view["provider"]["state"], "ready")
            self.assertEqual(view["provider"]["freshness"]["state"], "stale")

    def test_header_selection_revocation_expiry_and_no_provider(self):
        with public_server() as (services, store, tokens, url, trace):
            client = MCPClient(url, tokens["reporter"])
            refs = client.report_refs()
            root = client.content(client.call("contexture_discover", {}))
            self.assertEqual([r["name"] for r in root["roles"]], ["resident"])
            with self.assertRaises(MCPError):
                client.content(client.call("contexture_open", {"ref": "account"}))
            narrowed = MCPClient(url, tokens["reporter"], selection="resident/providers")
            visible = narrowed.content(narrowed.call("contexture_discover", {}))
            self.assertTrue(visible["roles"])
            with self.assertRaises(MCPError):
                narrowed.content(narrowed.call("contexture_open", {"ref": "resident/connections"}))
            row = {"kind": "capability", "subject": "cron", "facts": {"state": "ready"},
                   "sequence": 1, "instance": "cron", "observed_at": NOW,
                   "digest": "a" * 64, "event_id": "revoked"}
            args, kind, target, _ = report(row, "hermes")
            # Revocation must affect an already initialized stateless client.
            with bind(store):
                credentials.revoke("reporter", owner="reporter")
            self.rejected(client, refs["capability"], args, services, kind, target)
            with bind(store):
                token = credentials.issue("expiring", owner="reporter", engine="mcp")["token"]
            expired = MCPClient(url, token)
            expired.report_refs()
            with store.transaction() as connection:
                connection.execute("UPDATE oc_account_credential SET expires_at=? WHERE label=?",
                                   ("2000-01-01T00:00:00Z", "expiring"))
            self.rejected(expired, refs["capability"], args, services, kind, target)
        with public_server(declarations=False) as (services, store, tokens, url, trace):
            client = MCPClient(url, tokens["reporter"])
            refs = client.report_refs()
            listed = client.content(client.call("contexture_invoke_read_only", {
                "ref": "resident/providers/list", "arguments": {}}))
            self.assertEqual(listed["providers"], [])
            self.rejected(client, refs["capability"], args, services, kind, target)


if __name__ == "__main__":
    unittest.main(verbosity=2)