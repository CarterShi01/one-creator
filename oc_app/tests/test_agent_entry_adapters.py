"""Two-tier entry catalog and optional Agent notification adapter contracts."""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from distribution.bundle.setup import setup_contract
from hands.adapters.entrypoints import (
    DEFAULT_ENTRYPOINT_MANIFEST, WAKE_LEVELS, agent_wake, capability_tiers,
    dispatch_contract, entry_catalog, wake_levels,
)
from integrations.agent_adapters import (
    DuMateSessionEventAdapter, GrokStandardWebhookAdapter, QwenWorkHookAdapter,
    WorkBuddyLocalAssistantAdapter, routes_from_file,
)
from oc_app.modules.notifications import (
    AgentDeliveryReceipt, AgentNotificationEvent, AgentNotificationPublisher,
    AgentNotificationRoute,
)
from oc_app.modules.notifications.adapters.agent_plugins import configured_agent_notification_publisher


NOW = "2026-11-07T12:00:00Z"


class FakeTransport:
    def __init__(self, status=200, response=None):
        self.status = status
        self.response = {} if response is None else response
        self.calls = []

    def post(self, url, *, headers, body):
        self.calls.append((url, headers, body))
        return self.status, self.response


def event() -> AgentNotificationEvent:
    return AgentNotificationEvent(
        "ntf_" + "a" * 32, "oc.message.available",
        "message://msg_" + "b" * 24, "high", NOW,
    )


class AgentEntryCatalogTests(unittest.TestCase):
    def test_catalog_has_monotonic_two_tiers_and_truthful_defaults(self):
        self.assertEqual([row["id"] for row in capability_tiers()], ["connected", "notified"])
        targets = {row.id: row for row in entry_catalog()}
        self.assertEqual(targets["workbuddy"].default_install_tier, "notified")
        self.assertEqual(targets["grok-bot"].notification["mode"], "webhook-trigger")
        self.assertEqual(targets["grok"].available_tiers, ("connected",))
        self.assertEqual(targets["qwen-work"].default_install_tier, "connected")
        self.assertEqual(targets["qwen-work"].notification["state"], "conditional")
        # OC controls no Agent: no target declares Session management.
        self.assertTrue(all("management" not in row.public() for row in targets.values()))

    def test_wake_levels_match_the_lease_policy_and_every_target_ends_with_the_person(self):
        from oc_app.modules.work.policies.task_lease import WAKE_LEVELS as POLICY_LEVELS

        self.assertEqual(WAKE_LEVELS, POLICY_LEVELS)
        self.assertEqual([row["id"] for row in wake_levels()], list(WAKE_LEVELS))
        targets = {row.id: row for row in entry_catalog()}
        self.assertTrue(all(row.wake["levels"][-1] == "human" for row in targets.values()))
        self.assertEqual(targets["workbuddy"].wake["default"], "provider")
        # A next-activity hook cannot wake an Agent, so QwenWork relies on its scheduler.
        self.assertEqual(targets["qwen-work"].wake["levels"], ("heartbeat", "human"))
        self.assertEqual(targets["grok"].wake["levels"], ("human",))
        self.assertFalse(any(row.wake["verified"] for row in targets.values()))
        self.assertEqual(agent_wake("claude")["default"], "heartbeat")
        with self.assertRaisesRegex(ValueError, "unsupported"):
            agent_wake("unknown-agent")

    def test_catalog_rejects_a_provider_wake_level_without_a_notification_adapter(self):
        data = json.loads(DEFAULT_ENTRYPOINT_MANIFEST.read_text())
        grok = next(row for row in data["targets"] if row["id"] == "grok")
        grok["wake"] = {"levels": ["provider", "human"], "default": "provider",
                        "source": "vendor-docs", "verified": False}
        with TemporaryDirectory() as directory:
            path = Path(directory) / "entrypoints.json"
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "wake level and notification"):
                entry_catalog(path)

    def test_setup_contract_tells_an_agent_how_to_become_dispatchable(self):
        from oc_app.capabilities.work.claim import ClaimRole

        contract = setup_contract("https://oc.example.test", None)
        direct = contract["direct_mcp"]
        self.assertEqual(direct["transport"], "streamable-http")
        self.assertEqual(direct["authorization"], "oauth-authorization-code-pkce")
        self.assertEqual(direct["endpoint"], "https://oc.example.test/mcp")
        self.assertNotRegex(json.dumps(direct), r"token|secret|password")
        dispatch = contract["dispatch"]
        self.assertEqual(dispatch, dispatch_contract())
        role = ClaimRole()
        declared = {f"work/{role.name}/{tool.name}" for tool in role.tools}
        self.assertEqual(dispatch["role"], f"work/{role.name}")
        self.assertLessEqual(set(dispatch["tools"].values()), declared)
        self.assertIn("{agent}", dispatch["heartbeat"]["instruction"])
        self.assertEqual(len(dispatch["steps"]), 4)
        agents = {row["name"]: row for row in contract["agents"]}
        self.assertEqual(agents["mcp"]["wake"]["default"], "human")
        self.assertEqual(agents["codex"]["wake"]["levels"], ["session", "heartbeat", "human"])
        targets = {row["id"]: row for row in contract["entry_targets"]}
        self.assertEqual(targets["du-mate"]["wake"]["levels"], ["provider", "heartbeat", "human"])

    def test_catalog_rejects_claimed_tier_without_adapter(self):
        data = json.loads(DEFAULT_ENTRYPOINT_MANIFEST.read_text())
        data["targets"][0]["notification"] = {
            "state": "unsupported", "mode": "none", "adapter": None,
            "delivery_semantics": "none", "requires": [],
        }
        with TemporaryDirectory() as directory:
            path = Path(directory) / "entrypoints.json"
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "disagree"):
                entry_catalog(path)

    def test_catalog_rejects_disabled_notification_with_stale_adapter(self):
        data = json.loads(DEFAULT_ENTRYPOINT_MANIFEST.read_text())
        data["targets"][2]["notification"]["adapter"] = "stale-adapter"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "entrypoints.json"
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "incomplete"):
                entry_catalog(path)

    def test_public_setup_exposes_machine_readable_decision_not_credentials(self):
        contract = setup_contract("https://oc.example.test", None)
        self.assertEqual([row["id"] for row in contract["capability_tiers"]],
                         ["connected", "notified"])
        self.assertNotIn("host", contract["consent"])
        self.assertTrue(all("managed_entry" not in row for row in contract["agents"]))
        targets = {row["id"]: row for row in contract["entry_targets"]}
        self.assertEqual(targets["du-mate"]["default_install_tier"], "notified")
        self.assertNotRegex(json.dumps(contract), r"access_token|api_key|signing_secret")


class AgentNotificationTests(unittest.TestCase):
    def test_publisher_is_idempotently_addressed_and_never_converts_failure_to_success(self):
        delivered = []
        route = AgentNotificationRoute(
            "owner-workbuddy", "principal://owner", "workbuddy",
            lambda value: delivered.append(value) or AgentDeliveryReceipt("provider-accepted", "provider-1"),
        )
        publisher = AgentNotificationPublisher((route,))
        message = {
            "message_id": "msg_" + "c" * 24,
            "ref": "message://msg_" + "c" * 24,
            "recipient_ref": "principal://owner", "priority": "high", "occurred_at": NOW,
        }
        first = publisher.publish(message)
        second = publisher.publish(message)
        self.assertEqual(first["accepted"], 1)
        self.assertEqual(delivered[0].notification_id, delivered[1].notification_id)
        self.assertNotIn("summary", delivered[0].public())
        failed = AgentNotificationPublisher((AgentNotificationRoute(
            "owner-failed", "principal://owner", "workbuddy",
            lambda _: (_ for _ in ()).throw(TimeoutError()),
        ),)).publish(message)
        self.assertEqual((failed["accepted"], failed["deliveries"][0]["state"]), (0, "unknown"))
        self.assertEqual(publisher.publish({**message, "priority": "normal"})["attempted"], 0)

    def test_workbuddy_adapter_posts_bounded_mcp_instruction(self):
        transport = FakeTransport(response={"code": 0, "data": {"message_id": "wb-msg-1"}})
        receipt = WorkBuddyLocalAssistantAdapter(
            access_token="workbuddy-token", transport=transport,
        ).deliver(event())
        url, headers, body = transport.calls[0]
        self.assertEqual(url, "https://www.workbuddy.cn/openapi/v2/localassistant/message")
        self.assertEqual(headers["Authorization"], "Bearer workbuddy-token")
        payload = json.loads(body)
        self.assertEqual(payload["msg_type"], "text")
        self.assertIn("connected OC MCP", payload["content"])
        self.assertEqual(receipt.public(), {"state": "provider-accepted", "provider_ref": "wb-msg-1"})

    def test_grok_adapter_uses_exact_standard_webhooks_signature(self):
        key = b"0123456789abcdef0123456789abcdef"
        transport = FakeTransport(status=200)
        adapter = GrokStandardWebhookAdapter(
            endpoint="https://webhooks.example.test/routine/one",
            signing_secret="whsec_" + base64.b64encode(key).decode(),
            clock=lambda: NOW, transport=transport,
        )
        adapter.deliver(event())
        _, headers, body = transport.calls[0]
        timestamp = str(int(datetime.fromisoformat(NOW.replace("Z", "+00:00")).timestamp()))
        signed = event().notification_id.encode() + b"." + timestamp.encode() + b"." + body
        expected = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
        self.assertEqual(headers["Webhook-Signature"], "v1," + expected)
        self.assertEqual(headers["Webhook-Id"], event().notification_id)
        for endpoint in ("https://example.test\\@127.0.0.1/hook", "https://example.test:bad/hook"):
            with self.assertRaisesRegex(ValueError, "public HTTPS"):
                GrokStandardWebhookAdapter(
                    endpoint=endpoint,
                    signing_secret="whsec_" + base64.b64encode(key).decode(),
                    clock=lambda: NOW,
                )

    def test_dumate_adapter_sends_user_event_without_claiming_control(self):
        transport = FakeTransport(status=202, response={"event_id": "evt_1"})
        receipt = DuMateSessionEventAdapter(
            api_key="dumate-key", session_id="ses_1", transport=transport,
        ).deliver(event())
        url, headers, body = transport.calls[0]
        self.assertEqual(url, "https://api.dumate.cn/api/v1/sessions/ses_1/events")
        self.assertEqual(headers["Authorization"], "Bearer dumate-key")
        self.assertEqual(json.loads(body)["events"][0]["type"], "user.message")
        self.assertEqual(receipt.state, "provider-accepted")

    def test_qwen_hook_is_next_activity_context_not_push_or_control(self):
        value = QwenWorkHookAdapter.render(event(), "SessionStart")
        self.assertEqual(value["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn(event().message_ref, value["hookSpecificOutput"]["additionalContext"])
        with self.assertRaises(ValueError):
            QwenWorkHookAdapter.render(event(), "Stop")

    def test_route_file_names_environment_secrets_and_plugin_is_optional(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "routes.json"
            path.write_text(json.dumps({
                "schema": "oc.agent-notification-routes/1",
                "routes": [{
                    "route_id": "owner-workbuddy", "principal_ref": "principal://owner",
                    "provider": "workbuddy", "credential_env": "WORKBUDDY_TOKEN", "settings": {},
                }],
            }))
            publisher = routes_from_file(path=path, clock=lambda: NOW,
                                         environment={"WORKBUDDY_TOKEN": "private"})
            self.assertEqual(len(publisher.routes), 1)
            configured = configured_agent_notification_publisher(clock=lambda: NOW, environment={
                "OC_AGENT_NOTIFICATION_PLUGIN": "integrations.agent_adapters:routes_from_file",
                "OC_AGENT_NOTIFICATION_ROUTES": str(path), "WORKBUDDY_TOKEN": "private",
            })
            self.assertEqual(len(configured.routes), 1)
            path.write_text(json.dumps({
                "schema": "oc.agent-notification-routes/1",
                "routes": [{
                    "route_id": "bad", "principal_ref": "principal://owner",
                    "provider": "workbuddy", "credential_env": "WORKBUDDY_TOKEN",
                    "settings": {"access_token": "committed-secret"},
                }],
            }))
            with self.assertRaisesRegex(ValueError, "credentials"):
                routes_from_file(path=path, clock=lambda: NOW,
                                 environment={"WORKBUDDY_TOKEN": "private"})


if __name__ == "__main__":
    unittest.main()
