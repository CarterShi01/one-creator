from __future__ import annotations

import io
import json
import urllib.error
from unittest import TestCase
from unittest.mock import patch

from hermes.instances.conversation.client import (
    AssistantInvalid,
    AssistantNotFound,
    AssistantRateLimited,
    ConversationHermesClient,
)


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class _Opener:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append((request, timeout))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class AssistantClientTest(TestCase):
    def test_start_turn_uses_native_session_and_server_metadata(self):
        opener = _Opener([_Response(b'{"run_id":"run-1","status":"started"}')])
        client = ConversationHermesClient("http://resident:8643", "secret", opener=opener)

        result = client.start_turn(
            "What changed?",
            session_id="oc_cockpit_session_1",
            metadata={"owner_ref": "principal://founder"},
        )

        request, timeout = opener.requests[0]
        body = json.loads(request.data)
        self.assertEqual(result["run_id"], "run-1")
        self.assertEqual(request.full_url, "http://resident:8643/v1/runs")
        self.assertEqual(request.headers["Authorization"], "Bearer secret")
        self.assertEqual(timeout, 60)
        self.assertEqual(body["source"], "oc-cockpit")
        self.assertEqual(result["session_id"], "oc_cockpit_session_1")
        self.assertEqual(body["session_id"], "oc_cockpit_session_1")
        self.assertNotIn("profile", body)
        self.assertEqual(body["toolsets"], [
            "browser", "code_execution", "file", "image_gen", "oc-app",
            "terminal", "vision", "web",
        ])
        self.assertIn("OC App as the primary and authoritative context", body["instructions"])
        self.assertIn("oc-app Contexture MCP", body["instructions"])
        self.assertIn("reasoning, web, browser, file", body["instructions"])
        self.assertIn("hands/execution-control", body["instructions"])
        self.assertIn("raw provider Session tools", body["instructions"])
        self.assertNotIn("action target", body["instructions"])

    def test_start_turn_exposes_authorized_action_target_as_oc_scope(self):
        opener = _Opener([_Response(b'{"run_id":"run-1","status":"started"}')])
        client = ConversationHermesClient("http://resident:8643", "secret", opener=opener)

        client.start_turn(
            "What changed?",
            session_id="oc_cockpit_session_1",
            metadata={"action_target_ref": "project://one-creator"},
        )

        body = json.loads(opener.requests[0][0].data)
        self.assertIn('"project://one-creator"', body["instructions"])
        self.assertIn("preferred OC scope", body["instructions"])

    def test_rejects_browser_style_runtime_policy_fields_inside_metadata_size(self):
        client = ConversationHermesClient("http://resident:8643", opener=_Opener([]))
        with self.assertRaises(AssistantInvalid):
            client.start_turn("x", metadata={"large": "x" * 17_000})
        with self.assertRaises(AssistantInvalid):
            client.start_turn("x", session_id="../bad")

    def test_new_turn_creates_native_session_before_starting_run(self):
        opener = _Opener([_Response(b'{"run_id":"run-1","status":"started"}')])
        client = ConversationHermesClient("http://resident:8643", opener=opener)
        client.create_session = lambda: {
            "object": "hermes.session", "session": {"id": "oc_cockpit_fixed"},
        }

        result = client.start_turn("hello")

        self.assertEqual(result["session_id"], "oc_cockpit_fixed")
        self.assertEqual(opener.requests[0][0].full_url, "http://resident:8643/v1/runs")

    def test_new_native_session_has_a_unique_title(self):
        session_id = "oc_cockpit_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        opener = _Opener([_Response(json.dumps({
            "object": "hermes.session",
            "session": {"id": session_id},
        }).encode())])
        client = ConversationHermesClient("http://resident:8643", opener=opener)

        with patch("hermes.instances.conversation.client.uuid.uuid4") as generated:
            generated.return_value.hex = "a" * 32
            result = client.create_session()

        request, timeout = opener.requests[0]
        body = json.loads(request.data)
        self.assertEqual(result["session"]["id"], session_id)
        self.assertEqual(request.full_url, "http://resident:8643/api/sessions")
        self.assertEqual(timeout, 15)
        self.assertEqual(body, {
            "id": session_id,
            "title": "Cockpit 助理 · aaaaaaaa",
        })

    def test_session_reads_native_messages_and_inventory_is_cockpit_only(self):
        opener = _Opener([
            _Response(b'{"session":{"id":"oc_cockpit_1","title":"Native"}}'),
            _Response(b'{"data":[{"role":"user","content":"hello"}]}'),
            _Response(b'{"object":"list","data":[{"id":"oc_cockpit_1"},{"id":"api_other"}]}'),
        ])
        client = ConversationHermesClient("http://resident:8643", opener=opener)

        session = client.session("oc_cockpit_1")
        inventory = client.sessions()

        self.assertEqual(session["session"]["messages"][0]["content"], "hello")
        self.assertEqual([row["id"] for row in inventory["data"]], ["oc_cockpit_1"])

    def test_session_json_can_exceed_single_sse_event_limit(self):
        large_content = "x" * 300_000
        opener = _Opener([
            _Response(b'{"session":{"id":"oc_cockpit_1","title":"Native"}}'),
            _Response(json.dumps({
                "data": [{"role": "tool", "content": large_content}],
            }).encode()),
        ])
        client = ConversationHermesClient("http://resident:8643", opener=opener)

        session = client.session("oc_cockpit_1")

        self.assertEqual(
            len(session["session"]["messages"][0]["content"]), 300_000,
        )

    def test_streams_json_sse_and_forwards_cursor(self):
        stream = _Response(
            b'data: {"event":"message.delta","payload":{"delta":"hello"}}\n\n'
            b'data: {"event":"run.completed"}\n\n'
        )
        opener = _Opener([stream])
        client = ConversationHermesClient("http://resident:8643", opener=opener)

        events = list(client.events("run-1", cursor="event-2"))

        self.assertEqual([event["event"] for event in events], ["message.delta", "run.completed"])
        self.assertTrue(opener.requests[0][0].full_url.endswith("/events?cursor=event-2"))

    def test_maps_not_found_without_leaking_body(self):
        error = urllib.error.HTTPError(
            "http://resident:8643/v1/runs/missing", 404, "no", {}, None
        )
        client = ConversationHermesClient(
            "http://resident:8643", opener=_Opener([error])
        )
        with self.assertRaises(AssistantNotFound):
            client.run("missing")

    def test_maps_queue_limit_to_rate_limited(self):
        error = urllib.error.HTTPError(
            "http://resident:8643/v1/runs/run-1/steer", 429, "full", {}, None
        )
        client = ConversationHermesClient(
            "http://resident:8643", opener=_Opener([error])
        )
        with self.assertRaises(AssistantRateLimited):
            client.message("run-1", "later", "queue")
