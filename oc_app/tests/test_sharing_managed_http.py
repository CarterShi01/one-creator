"""Real private HTTP/SQL and managed Team publication; no official network or model."""

from __future__ import annotations

import asyncio
import gc
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from contexture import Principal
from contexture.server import Auth, ContextureOptions

from oc_app.bootstrap import service
from oc_app.bootstrap.graph_managed import ManagedGraphSettings, ManagedOCGraph
from oc_app.bootstrap.graph_policy import OCHostPolicy
from oc_app.bootstrap.graph_runtime import GraphRuntimeConfig
from oc_app.bootstrap.owner_import import initialize_empty
from oc_app.http_api.change_history import ChangeHistoryHttpApplication
from oc_app.modules.account.adapters import users
from oc_app.platform.http.operations import operation_scope
from oc_app.platform.usage import reset_usage_telemetry
from oc_app.tests.account_sql_fixture import bind
from oc_app.tests.test_graph_managed import _Tokens, live_caller
from oc_app.tests.test_runtime_instruction_reviews import cold_runtime


class SharingManagedHttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory(
            prefix="oc-sharing-managed-", dir=str(Path(tempfile.gettempdir()).resolve()),
        )
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        reset_usage_telemetry()
        compiled, _, catalog = cold_runtime(
            storage_root=str(self.root / "storage"), plan_lease_refresher=object(),
        )
        self.services = compiled.index.channels.services
        self.addCleanup(self.close_storage)
        self.addCleanup(reset_usage_telemetry)
        self.services.storage_runtime.initialize()
        self.services._authorization_enforced = False
        for dataset in ("account", "team"):
            initialize_empty(dataset=dataset, factory=self.services.relational)
        with bind(self.services.account_store):
            users.ensure_owner("sharing-owner")
        self.principal = Principal(
            subject="sharing-owner", scopes=frozenset({"oc:founder"}),
            claims={"founder": True, "credential_kind": "app_session"},
        )
        self.graph = ManagedOCGraph(
            compiled, ManagedGraphSettings("managed", self.root / "graph"),
            OCHostPolicy(live_caller), build="sha256:" + "4" * 64, team_catalog=catalog,
        )
        auth = Auth(
            verifier=_Tokens({"managed-human": self.principal}), issuer="https://issuer.test",
            resource="https://fixture.test/mcp",
        )
        options = ContextureOptions(
            transport="streamable-http", host="127.0.0.1", port=18939, auth=auth,
        )
        with (
            patch.object(service, "content_store_from_env"),
            patch("oc_app.bootstrap.storage.configure_storage", return_value=(
                SimpleNamespace(instance_root=self.root), object(),
            )),
            patch.object(service, "compile_application", return_value=compiled),
            patch.object(service, "transport_security", return_value=object()),
        ):
            self.host = service.build_service_host(
                options, graph_config=GraphRuntimeConfig("managed"), team_catalog=catalog,
                managed_graph_factory=lambda app: self.graph,
            )
        self.inbox = asyncio.Queue()
        self.outbox = asyncio.Queue()
        self.lifespan = None
        self.addAsyncCleanup(self.stop)

    def close_storage(self):
        self.services.relational.close_pooled()
        gc.collect()

    async def start(self):
        await self.inbox.put({"type": "lifespan.startup"})
        self.lifespan = asyncio.create_task(self.host.mcp(
            {"type": "lifespan", "asgi": {"version": "3.0"}}, self.inbox.get, self.outbox.put,
        ))
        result = await asyncio.wait_for(self.outbox.get(), 120)
        self.assertEqual(result["type"], "lifespan.startup.complete", result)

    async def stop(self):
        if self.lifespan is not None:
            await self.inbox.put({"type": "lifespan.shutdown"})
            result = await asyncio.wait_for(self.outbox.get(), 30)
            self.assertEqual(result["type"], "lifespan.shutdown.complete", result)
            await asyncio.wait_for(self.lifespan, 30)

    async def request(self, method, path, *, body=None, query=None):
        messages = []

        async def receive():
            return {"type": "http.request", "body": json.dumps(body or {}).encode(), "more_body": False}

        async def send(message):
            messages.append(message)

        handled = await self.host.http.try_handle({
            "type": "http", "method": method, "path": path,
            "query_string": urlencode(query or {}).encode(),
            "headers": [(b"authorization", b"Bearer managed-human"), (b"host", b"127.0.0.1")],
        }, receive, send)
        self.assertTrue(handled)
        status = next(message["status"] for message in messages if message["type"] == "http.response.start")
        raw = b"".join(message.get("body", b"") for message in messages if message["type"] == "http.response.body")
        return status, json.loads(raw or b"null")

    async def test_native_dependent_routes_do_not_fall_back_before_serving(self):
        for path in ("/v1/projects/types", "/v1/account/sharing/catalog", "/v1/change-history/operations"):
            status, _ = await self.request("GET", path)
            self.assertEqual(status, 503, path)
        for method, path in (
            ("GET", "/v1/account/sharing/status"), ("GET", "/v1/account/sharing/mailbox"),
            ("GET", "/v1/account/sharing/item"), ("GET", "/v1/account/sharing/import/preview"),
            ("POST", "/v1/account/sharing/revoke"),
        ):
            self.assertFalse(self.host.http.requires_catalog({"method": method, "path": path}), path)

    async def test_types_market_accept_hot_publication_private_draft_and_report_use_real_owners(self):
        await self.start()
        status, types = await self.request("GET", "/v1/projects/types")
        self.assertEqual(status, 200, types)
        self.assertTrue({"goal", "area"} <= {row["key"] for row in types["entries"]})
        status, catalog = await self.request("GET", "/v1/account/sharing/catalog")
        self.assertEqual(status, 200, catalog)
        self.assertEqual(len(catalog["entries"]), 5)
        first_generation = self.graph.status().generation_id
        status, value = await self.request(
            "POST", "/v1/account/sharing/catalog/preview", body={"entry_id": "oc-project-coach"},
        )
        self.assertEqual(status, 200, value)
        preview = value["preview"]
        self.assertTrue(preview["can_commit"], preview)
        status, imported = await self.request("POST", "/v1/account/sharing/import/commit", body={
            "preview_id": preview["id"], "expected_digest": preview["digest"],
        })
        self.assertEqual(status, 200, imported)
        self.assertEqual(imported["result"]["status"], "imported")
        self.assertNotEqual(self.graph.status().generation_id, first_generation)
        status, roster = await self.request("GET", "/v1/team/roster")
        self.assertEqual(status, 200, roster)
        member = next(row for row in roster["roles"] if row["name"] == "oc-project-coach")
        self.assertEqual(member["origin"], "captured")
        self.assertEqual(member["title"], "\u9879\u76ee\u63a8\u8fdb\u987e\u95ee")
        self.assertEqual(member["graph_version"]["generation_uuid"], self.graph.status().generation_id)
        status, created = await self.request("POST", "/v1/account/sharing/drafts/create", body={
            "source_ref": "team/oc-project-coach", "subject": "Private native Team snapshot",
        })
        self.assertEqual(status, 200, created)
        self.assertEqual(created["draft"]["status"], "draft")
        self.assertTrue(created["draft"]["attachments"][0]["files"])
        status, history = await self.request("GET", "/v1/change-history/operations", query={"path": "team"})
        self.assertEqual(status, 200, history)
        self.assertEqual(len(history["operations"]), 1)
        self.assertEqual(history["operations"][0]["status"], "completed")


class ChangeHistoryExecutionScopeTests(unittest.IsolatedAsyncioTestCase):
    async def test_history_dispatch_uses_the_host_owned_operation_executor(self):
        principal = Principal(subject="person", claims={"credential_kind": "app_session"})
        calls = []

        async def authenticate(request):
            return principal

        async def execute(call):
            calls.append("managed-worker")
            return call()

        api = SimpleNamespace(operations=lambda *args, **kwargs: {"operations": [], "next_cursor": None})
        controller = ChangeHistoryHttpApplication(authenticate, api)
        messages = []

        async def send(message):
            messages.append(message)

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        with operation_scope(principal, execute):
            await controller.try_handle({
                "type": "http", "method": "GET", "path": "/v1/change-history/operations", "query_string": b"",
            }, receive, send)
        self.assertEqual(calls, ["managed-worker"])
        self.assertEqual(messages[0]["status"], 200)


if __name__ == "__main__":
    unittest.main()
