"""Transport, lifetime and live owner-authorization contracts for invalidations."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs

from contexture import Principal
from contexture.web import WebRequest

from oc_app.http_api.changes import ChangeStreamHttpApplication
from oc_app.platform.http import send_json
from oc_app.platform.http.authentication import request_credential
from oc_app.platform.resource_changes import ChangePublisher, ResourceChange


class ResourceStreamTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.publisher = ChangePublisher()
        self.active = True
        self.kind = "app_session"
        self.revision = 1
        self.reads = []
        self.private_visible = False
        self.failure = False

        async def authenticate(request):
            token, _ = request_credential(request)
            if token != "oc1.fixture" or not self.active:
                return None
            return Principal(subject="alice", claims={"credential_kind": self.kind})

        async def handle(scope, receive, send):
            path = scope["path"]
            query = parse_qs(scope.get("query_string", b"").decode())
            self.reads.append((path, query))
            if self.failure:
                await send_json(send, 503, {"error": "source_unavailable"})
            elif path == "/v1/me":
                await send_json(send, 200, {
                    "authed": True,
                    "principal": {"id": "alice", "permission_revision": 1,
                                  "access_revision": self.revision},
                })
            elif path == "/v1/projects":
                await send_json(send, 200, {"projects": [{"slug": "visible"}]})
            elif path.startswith("/v1/messages/"):
                allowed = path == "/v1/messages/msg_public" or self.private_visible
                await send_json(send, 200 if allowed else 404, {"body": "never sent"})
            elif path == "/v1/work/task":
                await send_json(send, 200 if query.get("task_id") == ["1"] else 403, {})
            elif path == "/v1/team/drafts":
                await send_json(send, 200, {"drafts": [{"draft_id": "visible"}]})
            elif path == "/v1/change-history/operation":
                await send_json(send, 200 if query.get("id") == ["visible-operation"] else 403,
                                {"id": query.get("id", [""])[0]})
            else:
                await send_json(send, 403, {"error": "forbidden"})
            return True

        self.stream = ChangeStreamHttpApplication(authenticate, self.publisher, heartbeat_seconds=.01)
        self.stream.handle = handle
        self.request = WebRequest(method="GET", path="/v1/changes",
                                  headers={"authorization": "Bearer oc1.fixture"}, query={})
        self.generators = []

    async def asyncTearDown(self):
        for generator in self.generators:
            await generator.aclose()
        self.publisher.close()

    async def start(self):
        generator = self.stream._events(self.request, "alice", (1, self.revision))
        self.generators.append(generator)
        self.assertEqual(await anext(generator), {"event": "ready", "data": '{"sequence":0}'})
        return generator

    async def test_only_authorized_metadata_and_no_global_sequence_gaps(self):
        generator = await self.start()
        self.publisher.publish("message", "message://msg_private", scope={"secret": "excluded"})
        self.publisher.publish("message", "message://msg_public", scope={"secret": "excluded"})
        frame = await asyncio.wait_for(anext(generator), 1)
        self.assertEqual(frame["id"], "1")
        self.assertEqual(json.loads(frame["data"]), {
            "resource": "message", "id": "message://msg_public", "sequence": 1,
        })
        self.assertNotIn("never sent", str(frame))
        self.assertNotIn("excluded", str(frame))

    async def test_projects_space_and_work_use_existing_owner_reads(self):
        for kind, identity, visible in [
            ("project", "project://visible", True),
            ("project", "project://private", False),
            ("space", "projects/visible/resources/readme.md", True),
            ("space", "projects/private/resources/readme.md", False),
            ("space", "projects/visible/.oc/secrets", False),
            ("space", "../projects/visible", False),
            ("work", "1", True), ("work", "2", False),
        ]:
            with self.subTest(kind=kind, identity=identity):
                result = await self.stream._visible(ResourceChange(kind, identity, 1),
                                                    "oc1.fixture", "alice")
                self.assertEqual(result, visible)

    async def test_collection_read_does_not_authorize_an_absent_private_identifier(self):
        scope = {"read_path": "/v1/team/drafts"}
        self.assertFalse(await self.stream._visible(ResourceChange("team", "private", 1, scope),
                                                   "oc1.fixture", "alice"))
        self.assertTrue(await self.stream._visible(ResourceChange("team", "visible", 1, scope),
                                                  "oc1.fixture", "alice"))
        self.assertFalse(await self.stream._visible(
            ResourceChange("team", "visible", 1, {"read_path": "/v1/account/members"}),
            "oc1.fixture", "alice"))

    async def test_revocation_is_checked_after_queueing_before_delivery(self):
        generator = await self.start()
        self.private_visible = True
        self.publisher.publish("message", "message://msg_private")
        self.private_visible = False
        self.publisher.publish("message", "message://msg_public")
        self.assertEqual(json.loads((await asyncio.wait_for(anext(generator), 1))["data"])["id"],
                         "message://msg_public")

    async def test_operation_invalidation_checks_the_whole_exact_report_not_a_collection(self):
        scope = {
            "origin": "operation-history", "read_path": "/v1/change-history/operation",
            "query": {"id": "visible-operation"}, "aggregate": True,
        }
        generator = await self.start()
        self.publisher.publish("space", "projects/visible", scope=scope)
        frame = await asyncio.wait_for(anext(generator), 1)
        self.assertEqual(json.loads(frame["data"])["resource"], "space")
        self.assertIn(("/v1/change-history/operation", {"id": ["visible-operation"]}), self.reads)
        scope["query"] = {"id": "private-operation"}
        self.assertFalse(await self.stream._visible(
            ResourceChange("space", "projects/visible", 1, scope), "oc1.fixture", "alice",
        ))
        before = len(self.reads)
        scope["read_path"] = "/v1/change-history/operations"
        self.assertFalse(await self.stream._visible(
            ResourceChange("space", "projects/visible", 1, scope), "oc1.fixture", "alice",
        ))
        self.assertEqual(len(self.reads), before)

    async def test_credential_revocation_closes_idle_stream_and_unsubscribes(self):
        generator = await self.start()
        self.active = False
        frame = await asyncio.wait_for(anext(generator), 1)
        self.assertEqual(json.loads(frame["data"]), {"reason": "authorization_changed"})
        with self.assertRaises(StopAsyncIteration):
            await asyncio.wait_for(anext(generator), 1)
        self.assertEqual(len(self.publisher._subscribers), 0)

    async def test_access_revision_fences_stream_before_delivering_an_old_event(self):
        generator = await self.start()
        self.publisher.publish("message", "message://msg_public")
        self.revision = 2
        frame = await asyncio.wait_for(anext(generator), 1)
        self.assertEqual(json.loads(frame["data"]), {
            "resource": "account", "id": "principal://alice", "sequence": 1,
        })
        with self.assertRaises(StopAsyncIteration):
            await anext(generator)

    async def test_idle_heartbeats_do_not_cancel_the_subscription(self):
        generator = await self.start()
        pending = asyncio.create_task(anext(generator))
        await asyncio.sleep(.035)
        self.publisher.publish("message", "message://msg_public")
        self.assertEqual((await asyncio.wait_for(pending, 1))["event"], "change")

    async def test_overflow_is_explicit_and_never_partially_replayed(self):
        generator = await self.start()
        for _ in range(129):
            self.publisher.publish("message", "message://msg_public")
        frame = await asyncio.wait_for(anext(generator), 1)
        self.assertEqual(frame["event"], "reset")
        self.assertEqual(json.loads(frame["data"]), {"reason": "overflow"})
        with self.assertRaises(StopAsyncIteration):
            await anext(generator)

    async def test_publication_failure_resyncs_existing_subscriptions(self):
        generator = await self.start()
        self.publisher.resync()
        self.assertEqual((await asyncio.wait_for(anext(generator), 1))["event"], "reset")
        replacement = await self.start()
        self.publisher.publish("message", "message://msg_public")
        self.assertEqual((await asyncio.wait_for(anext(replacement), 1))["id"], "1")

    async def test_source_failure_is_reset_not_fake_success(self):
        generator = await self.start()
        self.failure = True
        with self.assertLogs("oc.resource-stream", level="ERROR"):
            frame = await asyncio.wait_for(anext(generator), 1)
        self.assertEqual(json.loads(frame["data"]), {"reason": "source_unavailable"})

    async def test_disconnect_cancellation_removes_subscription(self):
        generator = await self.start()
        pending = asyncio.create_task(anext(generator))
        await asyncio.sleep(0)
        pending.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await pending
        self.assertEqual(len(self.publisher._subscribers), 0)

    async def test_cookie_and_device_sessions_but_not_hand_credentials(self):
        cookie = WebRequest(method="GET", path="/v1/changes", query={},
                            headers={"cookie": "oc_session=oc1.fixture"})
        self.assertIsNotNone((await self.stream._identity(cookie))[0])
        for kind in ("account_session", "app_session", "client", "oauth_mcp", "bootstrap", ""):
            self.kind = kind
            principal, _ = await self.stream._identity(self.request)
            self.assertEqual(principal is not None, kind in {"account_session", "app_session"})

    async def test_real_asgi_framing_headers_and_disconnect_cleanup(self):
        received = asyncio.Queue()
        sent = asyncio.Queue()

        async def receive():
            return await received.get()

        async def send(value):
            await sent.put(value)

        task = asyncio.create_task(self.stream.try_handle({
            "type": "http", "method": "GET", "path": "/v1/changes", "query_string": b"",
            "headers": [(b"authorization", b"Bearer oc1.fixture")],
        }, receive, send))
        try:
            start = await asyncio.wait_for(sent.get(), 1)
            self.assertEqual(start["status"], 200)
            headers = dict(start["headers"])
            self.assertTrue(headers[b"content-type"].startswith(b"text/event-stream"))
            self.assertIn(b"no-store", headers[b"cache-control"])
            ready = await asyncio.wait_for(sent.get(), 1)
            self.assertIn(b"event: ready", ready["body"])
            self.publisher.publish("message", "message://msg_public")
            while True:
                body = (await asyncio.wait_for(sent.get(), 1)).get("body", b"")
                if b"event: change" in body:
                    self.assertIn(b"id: 1", body)
                    self.assertNotIn(b"never sent", body)
                    break
            await received.put({"type": "http.disconnect"})
            await asyncio.wait_for(task, 1)
            self.assertEqual(len(self.publisher._subscribers), 0)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)



class NarrowStreamCheckTests(ResourceStreamTests):
    """The same contracts when live Authorization re-checks an open stream.

    Inherits every ResourceStreamTests case with a resolver installed, then
    adds what only the narrow path decides.
    """

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.resolutions = 0
        self.denial: Exception | None = None

        def resolve(principal_id, principal):
            self.resolutions += 1
            if self.failure:
                raise RuntimeError("authorization_authority_inactive")
            if self.denial is not None:
                raise self.denial
            return SimpleNamespace(principal_id=principal_id, permission_revision=1,
                                   membership_revision=self.revision)

        self.stream.access_resolver = resolve

    async def test_heartbeats_never_compose_the_me_projection(self):
        generator = await self.start()
        pending = asyncio.create_task(anext(generator))
        await asyncio.sleep(.06)
        self.publisher.publish("message", "message://msg_public")
        self.assertEqual((await asyncio.wait_for(pending, 1))["event"], "change")
        self.assertGreater(self.resolutions, 1)
        self.assertNotIn("/v1/me", [path for path, _ in self.reads])

    async def test_refused_authorization_ends_the_stream(self):
        for denial in (PermissionError("stale_account_session"),
                       ValueError("tenant_membership_required")):
            with self.subTest(denial=type(denial).__name__):
                self.denial = None
                generator = await self.start()
                self.denial = denial
                frame = await asyncio.wait_for(anext(generator), 1)
                self.assertEqual(json.loads(frame["data"]), {"reason": "authorization_changed"})
                with self.assertRaises(StopAsyncIteration):
                    await anext(generator)

    async def test_another_principal_ends_the_stream(self):
        generator = await self.start()
        self.stream.access_resolver = lambda principal_id, principal: SimpleNamespace(
            principal_id="mallory", permission_revision=1, membership_revision=self.revision)
        frame = await asyncio.wait_for(anext(generator), 1)
        self.assertEqual(json.loads(frame["data"]), {"reason": "authorization_changed"})

    async def test_permission_revision_normalizes_like_me(self):
        # /v1/me reports a missing permission revision as 1 and access as 0.
        self.revision = 0
        generator = await self.start()
        self.stream.access_resolver = lambda principal_id, principal: SimpleNamespace(
            principal_id=principal_id, permission_revision=None, membership_revision=None)
        pending = asyncio.create_task(anext(generator))
        await asyncio.sleep(.05)
        self.publisher.publish("message", "message://msg_public")
        self.assertEqual((await asyncio.wait_for(pending, 1))["event"], "change")


class ResourceFixtureMessageTests(unittest.IsolatedAsyncioTestCase):
    async def test_fixture_publishes_phone_attention_via_the_same_owner_without_changing_existing_updates(self):
        from oc_app.tests.resource_stream_fixture import PublishMessage

        receipt = {"created": True}
        sink = Mock()
        sink.publish.return_value = receipt
        tool = PublishMessage()
        with patch("oc_app.tests.resource_stream_fixture.services", return_value=SimpleNamespace(message_sink=sink)):
            self.assertIs(await tool.invoke("existing"), receipt)
            self.assertEqual(sink.publish.call_args.kwargs["message_type"], "work.lease.completed")
            self.assertIs(await tool.invoke("phone", attention=True), receipt)
            self.assertEqual(sink.publish.call_args.kwargs["message_type"], "work.lease.blocked")
            self.assertEqual(sink.publish.call_args.kwargs["source_event_key"], "phone")


if __name__ == "__main__":
    unittest.main()
