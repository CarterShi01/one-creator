from __future__ import annotations

import tempfile
from pathlib import Path
from unittest import TestCase

from hermes.instances.information.client import InformationHermesClient
from hermes.instances.information.inbound import InboundSpool, canonical_envelope


class InformationInboundTest(TestCase):
    def test_spool_is_durable_and_idempotent(self):
        source = {
            "transport": "feishu",
            "transport_event_id": "om_123",
            "event_type": "group_message",
            "payload": {"text": "请整理这条材料", "chat_id": "oc_123"},
        }
        envelope = canonical_envelope(source)
        self.assertRegex(envelope["envelope_id"], r"^inbound_[a-f0-9]{24}$")
        with tempfile.TemporaryDirectory() as root:
            spool = InboundSpool(Path(root))
            stored, created = spool.put(envelope)
            duplicate, created_again = spool.put(envelope)
            self.assertTrue(created)
            self.assertFalse(created_again)
            self.assertEqual(duplicate["envelope_id"], stored["envelope_id"])
            self.assertEqual([row["envelope_id"] for row in spool.pending()], [stored["envelope_id"]])
            dispatched = spool.mark_dispatched(stored["envelope_id"], {
                "run_id": "run_123", "session_id": "oc_information_inbound_123",
            })
            self.assertEqual(dispatched["state"], "dispatched")
            self.assertEqual(spool.pending(), [])

    def test_officer_creates_oc_event_and_run_is_idempotent(self):
        envelope = canonical_envelope({
            "transport": "rsshub",
            "transport_event_id": "rss-123",
            "event_type": "feed_item",
            "payload": {"text": "A useful release note"},
        })
        client = InformationHermesClient("http://information:8646", "secret")
        calls = []
        client.identity = lambda: {"engine": "hermes", "instance_id": "information",
            "resource_kind": "information", "api_only": True,
            "role": "info-interaction-officer",
            "tool_plane": {"oc-app": {"status": "ready"}}}
        client.ensure_session = lambda **kwargs: calls.append(("session", kwargs))
        client.start_run = lambda payload, **kwargs: calls.append(("run", payload, kwargs)) or {
            "run_id": "run_" + "1" * 32,
        }

        result = client.start_inbound(envelope)

        self.assertEqual(result["information_inbound_id"], envelope["envelope_id"])
        _, payload, options = calls[1]
        self.assertEqual(payload["source"], "information-inbound")
        self.assertEqual(payload["toolsets"], ["oc-app", "web"])
        self.assertIn("must first invoke\nautomation/sources/ingest-event", payload["instructions"])
        self.assertNotIn("/v1/information/events", payload["instructions"])
        self.assertEqual(options["idempotency_key"], envelope["envelope_id"])


if __name__ == "__main__":
    import unittest
    unittest.main()
