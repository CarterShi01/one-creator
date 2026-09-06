from __future__ import annotations

import io
import json
from unittest import TestCase

from hermes.instances.notebook.client import NotebookHermesClient


class _Response(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *args): self.close()


class _Opener:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append((request, timeout))
        return self.responses.pop(0)


class NotebookClientTest(TestCase):
    def test_turn_is_mcp_only_and_opens_deep_notebook_profile(self):
        opener = _Opener([_Response(b'{"run_id":"run-1","status":"started"}')])
        client = NotebookHermesClient("http://notebook:8647", "secret", opener=opener)

        result = client.start_turn(
            "整理这篇笔记", session_id="oc_notebook_" + "a" * 32,
        )

        request, _ = opener.requests[0]
        body = json.loads(request.data)
        self.assertEqual(result["session_id"], "oc_notebook_" + "a" * 32)
        self.assertEqual(body["source"], "oc-notebook-cockpit")
        self.assertEqual(body["toolsets"], ["oc-app"])
        self.assertIn("team/notebook-editor", body["instructions"])
        self.assertIn("`notebook`", body["instructions"])
        self.assertIn("Never probe a local /notebook path", body["instructions"])

    def test_session_inventory_cannot_cross_instance(self):
        opener = _Opener([_Response(b'{"data":[{"id":"oc_notebook_a"},{"id":"oc_cockpit_b"}]}')])
        client = NotebookHermesClient("http://notebook:8647", "secret", opener=opener)
        self.assertEqual([row["id"] for row in client.sessions()["data"]], ["oc_notebook_a"])
