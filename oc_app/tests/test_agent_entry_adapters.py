"""The claim contract an Agent reads, and optional Agent notification adapter contracts."""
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
from hands.adapters.entrypoints import dispatch_contract
from integrations.agent_adapters import (
    DuMateSessionEventAdapter, GrokStandardWebhookAdapter, QwenWorkHookAdapter,
    WorkBuddyLocalAssistantAdapter, routes_from_file,
)
from oc_app.modules.automation.delivery.api import (
    AgentDeliveryReceipt, AgentNotificationEvent, AgentNotificationPublisher,
    AgentNotificationRoute,
)
from oc_app.modules.automation.delivery.adapters.agent_plugins import configured_agent_notification_publisher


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


class AgentClaimContractTests(unittest.TestCase):
    def test_setup_contract_names_the_claim_tools_and_no_way_to_wake_an_agent(self):
        from oc_app.capabilities.work.claim import ClaimRole
        from oc_app.modules.work.policies.task_lease import WAKE_LEVELS, wake_level

        contract = setup_contract("https://oc.example.test")
        direct = contract["direct_mcp"]
        self.assertEqual(direct["transport"], "streamable-http")
        self.assertEqual(direct["authorization"], "oauth-authorization-code-pkce")
        self.assertEqual(direct["endpoint"], "https://oc.example.test/mcp")
        # The sentence for other Agents tells them NOT to ask for a token; no
        # other field mentions credential material.
        self.assertNotRegex(json.dumps({k: v for k, v in direct.items() if k != "instruction"}),
                            r"token|secret|password")
        self.assertNotRegex(direct["instruction"], r"oc_[a-z]+_|Bearer ")
        dispatch = contract["dispatch"]
        self.assertEqual(dispatch, dispatch_contract())
        self.assertEqual(set(dispatch), {"schema", "role", "tools", "when", "instruction"})
        role = ClaimRole()
        declared = {f"work/{role.name}/{tool.name}" for tool in role.tools}
        self.assertEqual(dispatch["role"], f"work/{role.name}")
        self.assertLessEqual(set(dispatch["tools"].values()), declared)
        self.assertIn("Only when your person tells you", dispatch["when"])
        # Connecting says nothing about waking: no levels, no schedule, no
        # notification tier, no per-application catalog.
        for retired in ("capability_tiers", "entry_targets"):
            self.assertNotIn(retired, contract)
        self.assertTrue(all(set(row) <= {"name", "label", "mcp"} for row in contract["agents"]))
        self.assertNotRegex(json.dumps({key: value for key, value in contract.items()
                                        if key not in {"hosting", "router", "directory"}}),
                            r"heartbeat|wake_level|wake_levels|notified|provider-message")
        # A hosting computer is the only thing that takes work by itself; the
        # router keeps watch with its own recurring job, described separately.
        self.assertEqual(WAKE_LEVELS, ("hosted", "human"))
        self.assertEqual([wake_level(value) for value in ("hosted", "resident", "heartbeat", "", None)],
                         ["hosted", "human", "human", "human", "human"])
        self.assertEqual(contract["schema_version"], "oc.agent-setup/4")
        self.assertEqual(contract["router"]["every_seconds"], 300)
        self.assertNotIn("autopilot", contract)
        ids = {row["id"] for row in contract["directory"]}
        self.assertLessEqual({"claude", "codex", "openclaw"}, ids)
        self.assertNotIn("hermes", ids)
        self.assertEqual(contract["hosting"]["wake"], "hosted")

    def test_public_setup_exposes_no_credentials_and_no_managed_entry(self):
        contract = setup_contract("https://oc.example.test")
        self.assertNotIn("host", contract["consent"])
        self.assertTrue(all("managed_entry" not in row for row in contract["agents"]))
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

    def test_a_plugin_importing_the_old_notifications_path_still_loads(self):
        # Operator-installed plugins written before the module consolidation
        # import oc_app.modules.notifications; the alias file keeps them working.
        import sys
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "old_path_plugin.py").write_text(
                "from oc_app.modules.notifications import (\n"
                "    AgentDeliveryReceipt, AgentNotificationPublisher, AgentNotificationRoute)\n"
                "def factory(*, path, clock, environment):\n"
                "    return AgentNotificationPublisher((AgentNotificationRoute(\n"
                "        'old-path', 'principal://owner', 'fixture',\n"
                "        lambda event: AgentDeliveryReceipt('provider-accepted', 'p-1'), 'normal'),))\n",
                encoding="utf-8")
            routes = root / "routes.json"
            routes.write_text("{}", encoding="utf-8")
            sys.path.insert(0, directory)
            try:
                configured = configured_agent_notification_publisher(clock=lambda: NOW, environment={
                    "OC_AGENT_NOTIFICATION_PLUGIN": "old_path_plugin:factory",
                    "OC_AGENT_NOTIFICATION_ROUTES": str(routes),
                })
            finally:
                sys.path.remove(directory)
                sys.modules.pop("old_path_plugin", None)
            result = configured.publish({"message_id": "msg_1", "recipient_ref": "principal://owner",
                                         "priority": "normal", "created_at": NOW})
            self.assertEqual(result["accepted"], 1)
            import oc_app.modules.notifications as alias
            self.assertIs(alias.AgentNotificationPublisher, AgentNotificationPublisher)


if __name__ == "__main__":
    unittest.main()
