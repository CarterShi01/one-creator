"""Targeted, offline product composition and ordinary Resident MCP contracts."""
from __future__ import annotations

import asyncio
import importlib.util
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

from contexture import Principal
from contexture.core.principal import bound
from oc_app.bootstrap.services import ApplicationServices
from oc_app.bootstrap.operations import build_team_operations
from oc_app.bootstrap.storage import configure_storage
from oc_app.modules.resident.domain import automation_ref, connection_ref, run_ref
from oc_app.modules.team.providers.discovery import DiscoverySources
from oc_app.bootstrap.optional_providers import OptionalProviderUnavailable

ROOT = Path(__file__).resolve().parents[2]
NOW = "2026-11-05T10:00:00Z"


class ProductCompositionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def app(self, **kwargs):
        return ApplicationServices(storage_root=self.root, clock=lambda: NOW,
                                   account_session_secret="offline-fixture-" + "x" * 32,
                                   **kwargs)

    def test_operator_and_personal_are_cold_and_provider_neutral(self):
        for profile in ("operator", "personal"):
            with self.subTest(profile=profile), patch.dict("os.environ", {
                "OC_RUNTIME_PROFILE": profile,
                "OC_RESIDENT_REPORTED_PROVIDERS_JSON": "[]",
            }), patch.object(socket, "create_connection", side_effect=AssertionError("network")):
                app = self.app()
                self.assertEqual(app.runtime_profile, profile)
                self.assertEqual(app.resident_api.registrations, ())
                self.assertIsNone(app.information_api.processor)
                self.assertEqual(app.assistant_api.provider_id, "external-agent")
                self.assertEqual(asyncio.run(app.resident_api.list_providers())["providers"], [])
                self.assertFalse(app.relational.path.exists())
        self.assertFalse(any(n == "hermes" or n.startswith("hermes.") for n in sys.modules))

    def test_discovery_has_only_generic_public_defaults(self):
        sources = DiscoverySources()
        names = {row["id"] for row in sources.descriptors()}
        self.assertEqual(names, {"team-curated", "mcp-registry", "github", "npm-registry", "url"})
        with self.assertRaises(RuntimeError):
            asyncio.run(sources._hub({"operation": "search"}))

    def test_schedule_no_provider_preserves_plan_and_ownership(self):
        app = self.app(principal="ordinary", permissions=frozenset({"schedule.manage"}))
        app.storage_runtime.initialize()
        from oc_app.bootstrap.owner_import import initialize_empty
        initialize_empty(dataset="schedule", factory=app.relational)
        app.schedule_api.capability = lambda _: {"allowed": False}
        result = asyncio.run(app.schedule_api.create_schedule(prompt="x", schedule="@daily"))
        self.assertEqual(result["error"]["code"], "plan-capability-required")
        app.schedule_api.capability = lambda _: {"allowed": True}
        result = asyncio.run(app.schedule_api.create_schedule(prompt="x", schedule="@daily"))
        self.assertEqual(result["error"]["code"], "optional-provider-unavailable")
        self.assertIsNone(app.schedule_api.ownership.owner_of("uncreated"))

    def test_information_absent_processor_is_not_processing_ready(self):
        app = self.app(principal="ordinary")
        app.information_api.repository = type("Repository", (), {
            "counts": lambda _: {}, "list": lambda *_: [],
            "get": lambda *_: {"event_id": "event", "stage": "received"},
        })()
        self.assertEqual(app.information_api.overview()["processor"]["status"], "unavailable")
        self.assertEqual(app.information_api.connections()["processor"]["runtime_state"], "unavailable")
        with self.assertRaisesRegex(RuntimeError, "external Information processor"):
            app.information_api.process("event")

    def test_source_selection_and_compose(self):
        spec = importlib.util.spec_from_file_location("product_gate", ROOT / "deployment/product_sources.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        receipt, selected = module.select(ROOT, "oc-app")
        self.assertGreater(len(selected), 500)
        self.assertFalse(any(n.startswith("hermes/") for n in selected))
        self.assertNotIn("storage/provider_home.py", selected)
        self.assertIn("oc_app/modules/resident/adapters/reports.py", selected)
        import yaml
        compose = yaml.safe_load((ROOT / "oc_app/runtime/compose.yaml").read_text())
        self.assertEqual(set(compose["services"]), {"oc-app", "information-delivery-worker", "oc-architecture"})
        self.assertNotIn("hermes", json.dumps(compose).lower())
        deps = compose["services"]["oc-app"]["depends_on"]
        self.assertEqual(set(deps), {"omnigent-server", "oc-prefect", "oc-kanboard"})

    def test_usage_ledger_retained_without_vendor_collector(self):
        catalog, runtime = configure_storage(storage_root=self.root)
        app = build_team_operations(storage_catalog=catalog, sql_runtime=runtime)
        self.assertIsNotNone(app.usage)
        self.assertEqual([name for name, _ in app.usage_sweep.adapters], ["gateway"])


class OrdinaryReportedReceiverTests(unittest.TestCase):
    setUp = ProductCompositionTests.setUp
    app = ProductCompositionTests.app
    def configured_app(self):
        declaration = json.dumps([{
            "id": "hermes", "display_name": "External mock", "offers": ["automation.schedule"],
            "reporter_principal_ids": ["mock-cron"], "ttl_seconds": 300,
        }])
        with patch.dict("os.environ", {"OC_RESIDENT_REPORTED_PROVIDERS_JSON": declaration}):
            app = self.app()
        app.storage_runtime.initialize()
        return app

    def test_actual_principal_binding_replay_gap_escalation_and_freshness(self):
        app = self.configured_app()
        provider = "resident-provider://hermes"
        async def report(generation=1, offers=None, key="first", digest="a" * 64, observed=NOW):
            return await app.resident_api.report_provider_observation(
                provider, generation, observed, "ready", offers or ["automation.schedule"], digest, key)
        with self.assertRaises(PermissionError):
            asyncio.run(report())
        with bound(Principal(subject="intruder", scopes={"oc:founder"})):
            with self.assertRaises(PermissionError):
                asyncio.run(report())
        with bound(Principal(subject="mock-cron", client_id="ordinary-mcp", issuer="fixture")):
            first = asyncio.run(report())
            self.assertTrue(first["created"])
            self.assertFalse(asyncio.run(report())["created"])
            with self.assertRaisesRegex(ValueError, "conflict"):
                asyncio.run(report(key="changed", digest="b" * 64))
            with self.assertRaisesRegex(ValueError, "gap"):
                asyncio.run(report(generation=3, key="gap"))
            with self.assertRaises(PermissionError):
                asyncio.run(report(generation=2, offers=["account.manage"], key="escalate"))
            with self.assertRaises(ValueError):
                asyncio.run(report(generation=True, key="boolean"))
            with self.assertRaises(ValueError):
                asyncio.run(report(generation=2, key="bad-time", observed="not-a-time"))
        stored = app.resident_report_repository.latest("provider", provider)
        self.assertEqual(stored["reporter_principal_id"], "mock-cron")
        self.assertEqual(stored["sequence"], 1)
        self.assertEqual(first["receipt"]["payload_digest"], stored["payload_digest"])
        app.resident_api.registrations[0].descriptor.clock = lambda: "2026-11-05T09:59:00Z"
        view = asyncio.run(app.resident_api.get_provider(provider))["provider"]
        self.assertEqual(view["freshness"]["state"], "unknown")
        self.assertNotEqual(view["state"], "ready")

    def test_four_existing_typed_tools_and_result_ref_authorization(self):
        app = self.configured_app()
        provider = "resident-provider://hermes"
        automation = automation_ref("hermes", "daily")
        run = run_ref("hermes", "daily", "run-1")
        connection = connection_ref("hermes", "oc-mcp")
        from oc_app.capabilities.resident.providers import ReportProviderObservation
        from oc_app.capabilities.resident.automations import ReportAutomationDefinition, ReportAutomationRun
        from oc_app.capabilities.resident.connections import ReportConnectionObservation
        async def exercise():
            with patch("oc_app.capabilities.resident.providers.services", return_value=app):
                await ReportProviderObservation().invoke(provider, 1, NOW, "ready", ["automation.schedule"], "a" * 64, "provider")
            with patch("oc_app.capabilities.resident.automations.services", return_value=app):
                await ReportAutomationDefinition().invoke(provider, automation, 1, NOW, {
                    "name": "Daily", "state": "enabled", "trigger": {"type": "schedule", "expression": "@daily"},
                }, "b" * 64, "definition")
                with self.assertRaises(ValueError):
                    await ReportAutomationRun().invoke(provider, automation, run, 1, NOW, "running", "", ["unknown://secret"], "c" * 64, {}, "denied-output")
                await ReportAutomationRun().invoke(provider, automation, run, 1, NOW, "running", "", [], "c" * 64, {"input_tokens": 10}, "run-start")
                with self.assertRaises(ValueError):
                    await ReportAutomationRun().invoke(provider, automation, run, 2, NOW, "succeeded", "", [], "d" * 64, {"input_tokens": -1}, "bad-usage")
                await ReportAutomationRun().invoke(provider, automation, run, 2, NOW, "succeeded", "", [], "d" * 64, {"output_tokens": 20}, "run-end")
                with self.assertRaisesRegex(ValueError, "terminal"):
                    await ReportAutomationRun().invoke(provider, automation, run, 3, NOW, "running", "", [], "e" * 64, {}, "rollback")
            with patch("oc_app.capabilities.resident.connections.services", return_value=app):
                await ReportConnectionObservation().invoke(provider, connection, 1, NOW, "connected", "f" * 64, "observed", {"name": "OC MCP", "kind": "mcp", "direction": "outbound"}, "connection")
            self.assertEqual((await app.resident_api.get_run(run))["run"]["state"], "succeeded")
            self.assertEqual((await app.resident_api.get_connection(connection))["connection"]["state"], "connected")
        with bound(Principal(subject="mock-cron", client_id="ordinary-mcp", issuer="fixture")):
            asyncio.run(exercise())

    def test_concurrent_duplicate_has_one_durable_report(self):
        from concurrent.futures import ThreadPoolExecutor
        app = self.configured_app()
        repository = app.resident_report_repository
        def write(_):
            return repository.append(kind="provider", provider_ref="resident-provider://hermes",
                target_ref="resident-provider://hermes", sequence=1, state="ready",
                observed_at=NOW, payload={"evidence_digest": "a" * 64},
                principal_id="mock-cron", idempotency_key="concurrent", created_at=NOW)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(write, range(2)))
        self.assertEqual(sum(result["created"] for result in results), 1)
        self.assertEqual(results[0]["report"], results[1]["report"])

    def test_default_catalog_rejects_mock_activation(self):
        from storage.api import StorageCatalog
        from storage.activation import activate_scope, StorageActivationError
        catalog = StorageCatalog(storage_root=self.root)
        with self.assertRaises(StorageActivationError):
            activate_scope("provider-hermes", mode="fresh", source_digest="fixture", value=catalog)
        self.assertFalse((self.root / "providers/hermes/home").exists())


if __name__ == "__main__":
    unittest.main()