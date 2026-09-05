"""Readiness is task-free; links are owner-scoped, Provider auth is configured."""
from types import SimpleNamespace
import asyncio
import json
import unittest

from contexture import Principal
from oc_app.http_api.application import build_module_route_api
from oc_app.platform.http import CredentialKindAuthenticator
from oc_app.platform.invocation import caller_from_current_principal

from hands.control.application.service import HandsActor, HandsApplication
from hands.control.domain import RuntimeCapabilities, RuntimeHostView, RuntimeProviderUnavailable

NOW = "2026-09-05T00:00:00Z"


class Provider:
    name = "omnigent"
    online = True
    failure = False
    empty = False

    def list_hosts(self):
        if self.failure:
            raise RuntimeProviderUnavailable("provider unreachable")
        if self.empty:
            return []
        return [RuntimeHostView("omnigent", "host-1", "Beijing", "online", self.online,
                None, ("legacy", "pi"), NOW, harness_readiness={
                    "pi": True, "codex": "needs-auth", "pi-native": "binary-missing",
                    "claude": "version-too-low", "other": False,
                })]

    def capabilities(self):
        return RuntimeCapabilities("omnigent", "available", NOW)


class Repository:
    seen = None

    def host_links(self, owner):
        self.seen = owner
        return [SimpleNamespace(provider="omnigent", provider_host_ref="host-1", machine_ref="machine://beijing")]


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        self.provider, self.repository = Provider(), Repository()
        self.app = HandsApplication(self.provider,
            actor=lambda: HandsActor("alice", permissions=frozenset({"runtime.infrastructure"})),
            repository=self.repository)

    def test_no_task_runner_or_project_dependency(self):
        result = self.app.onboarding()
        self.assertEqual(result["availability"], "available")
        self.assertEqual(result["inventory_scope"], "oc_configured_provider")
        self.assertEqual(self.repository.seen, "principal://alice")
        host = result["hosts"][0]
        checks = {row["harness"]: row for row in host["checks"]}
        self.assertEqual(host["machine_ref"], "machine://beijing")
        self.assertTrue(checks["pi"]["usable"])
        self.assertEqual(checks["codex"]["state"], "needs-auth")
        self.assertEqual(checks["legacy"]["state"], "unknown")
        self.assertEqual(checks["other"]["state"], "unknown")
        self.assertEqual(sum(row["usable"] for row in checks.values()), 1)

    def test_offline_or_unknown_host_never_usable(self):
        for online in (False, None):
            self.provider.online = online
            self.assertFalse(any(row["usable"] for row in self.app.onboarding()["hosts"][0]["checks"]))

    def test_machine_link_is_optional(self):
        self.repository.host_links = lambda owner: []
        self.assertIsNone(self.app.onboarding()["hosts"][0]["machine_ref"])

    def test_unavailable_is_not_empty_success(self):
        self.provider.failure = True
        result = self.app.onboarding()
        self.assertEqual(result["availability"], "unavailable")
        self.assertEqual(result["hosts"], [])
        self.assertIn("error", result)

    def test_confirmed_empty(self):
        self.provider.empty = True
        result = self.app.onboarding()
        self.assertEqual(result["availability"], "available")
        self.assertEqual(result["hosts"], [])

    def test_permission_checked_before_inventory(self):
        self.app.actor = lambda: HandsActor("alice")
        with self.assertRaises(PermissionError):
            self.app.onboarding()
        self.assertIsNone(self.repository.seen)

    def test_http_read_is_human_only_and_checks_permissions(self):
        async def request(kind, permissions):
            async def authenticate(request):
                return Principal(subject="alice", claims={"credential_kind": kind,
                                                           "permissions": permissions})

            self.app.actor = lambda: HandsActor(
                caller_from_current_principal().principal_id,
                permissions=caller_from_current_principal().permissions)
            api = build_module_route_api(SimpleNamespace(hands_api=self.app),
                CredentialKindAuthenticator(authenticate, denied=frozenset({"client", "bootstrap"})))
            sent = []
            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}
            async def send(message):
                sent.append(message)
            handled = await api.try_handle({"type": "http", "method": "GET",
                "path": "/v1/hands/onboarding", "headers": [], "query_string": b""}, receive, send)
            self.assertTrue(handled)
            status = next(row["status"] for row in sent if row["type"] == "http.response.start")
            body = json.loads(b"".join(row.get("body", b"") for row in sent if row["type"] == "http.response.body"))
            return status, body

        status, result = asyncio.run(request("session", ["runtime.infrastructure"]))
        self.assertEqual(status, 200)
        self.assertEqual(result["owner_ref"], "principal://alice")
        self.assertEqual(asyncio.run(request("session", []))[0], 403)
        for kind in ("client", "bootstrap"):
            self.assertEqual(asyncio.run(request(kind, ["runtime.infrastructure"]))[0], 401)


if __name__ == "__main__":
    unittest.main()
