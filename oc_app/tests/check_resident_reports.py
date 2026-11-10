"""Agent Reported hosts update bounded Resident facts without a vendor API."""

from __future__ import annotations

import asyncio
from pathlib import Path
import tempfile

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.resident.adapters import (
    ReportedResidentProvider, SqlResidentReportRepository,
    reported_provider_configurations,
)
from oc_app.modules.resident.application import ResidentApplication, ResidentProviderRegistration
from oc_app.modules.resident.domain import automation_ref, connection_ref, run_ref


class ManagedHermesDescriptor:
    provider_ref = "resident-provider://hermes"

    async def describe(self):
        return {
            "schema": "oc.resident-provider/1", "ref": self.provider_ref,
            "kind": "hermes", "display_name": "Hermes", "state": "ready",
            "control_mode": "api-managed", "offers": ["automation.schedule"],
            "supported_actions": ["read", "manage-automations"],
        }


async def exercise() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-resident-reports-") as directory:
        runtime = storage_runtime(Path(directory) / "oc.db")
        runtime.initialize()
        reports = SqlResidentReportRepository(factory=runtime.relational)
        provider = ReportedResidentProvider(
            "muse-fixture", "Muse fixture", reports,
            declared_offers=("automation.schedule", "connection.inbound"),
            clock=lambda: "2026-10-27T03:06:00Z",
            ttl_seconds=600,
        )
        registration = ResidentProviderRegistration(
            descriptor=provider, automations=provider, connections=provider,
        )
        principal = ["muse-host"]

        def authorize_result(ref: str) -> None:
            if not ref.startswith("project://"):
                raise ValueError(ref)

        app = ResidentApplication(
            (ResidentProviderRegistration(descriptor=ManagedHermesDescriptor()), registration),
            clock=lambda: "2026-10-27T03:00:00Z",
            reports=reports, reporter=lambda: principal[0],
            result_ref_authorize=authorize_result,
        )
        reports.bind(provider.provider_ref, "muse-host", "2026-10-27T02:59:00Z")

        provider_receipt = await app.report_provider_observation(
            provider.provider_ref, 1, "2026-10-27T03:00:00Z", "ready",
            ["automation.schedule", "connection.inbound"], "a" * 64, "provider-1",
        )
        assert provider_receipt["created"] is True
        replay = await app.report_provider_observation(
            provider.provider_ref, 1, "2026-10-27T03:00:00Z", "ready",
            ["automation.schedule", "connection.inbound"], "a" * 64, "provider-1",
        )
        assert replay["created"] is False
        provider_rows = (await app.list_providers())["providers"]
        assert {row["control_mode"] for row in provider_rows} == {"api-managed", "agent-reported"}
        try:
            await app.report_provider_observation(
                "resident-provider://hermes", 1, "2026-10-27T03:00:00Z", "ready",
                ["automation.schedule"], "9" * 64, "managed-rewrite",
            )
        except ValueError as error:
            assert "managed" in str(error)
        else:
            raise AssertionError("API Managed Provider accepted host-owned reports")
        assert (await app.get_provider(provider.provider_ref))["provider"]["state"] == "ready"
        stale_view = ReportedResidentProvider(
            "muse-fixture", "Muse fixture", reports,
            clock=lambda: "2026-10-27T04:00:00Z", ttl_seconds=600,
        )
        assert (await stale_view.describe())["state"] == "stale"

        automation = automation_ref("muse-fixture", "morning")
        await app.report_automation_definition(
            provider.provider_ref, automation, 1, "2026-10-27T03:01:00Z",
            {"name": "Morning brief", "state": "enabled", "instruction": "Read OC and summarize",
             "trigger": {"type": "schedule", "expression": "0 9 * * *"},
             "context_refs": ["project://one-creator"], "output_policy": {"mode": "native-chat"}},
            "b" * 64, "definition-1",
        )
        listed = await app.list_automations()
        assert "instruction" not in listed["automations"][0]
        assert (await app.get_automation(automation))["automation"]["instruction"] == "Read OC and summarize"
        # Records only: OC has no way to create, change or start an Agent's automation.
        for gone in ("validate_automation", "create_automation", "update_automation",
                     "pause_automation", "resume_automation", "delete_automation", "start_run"):
            assert not hasattr(app, gone), gone

        run = run_ref("muse-fixture", "morning", "run-1")
        await app.report_run_transition(
            provider.provider_ref, automation, run, 1, "2026-10-27T03:02:00Z",
            "running", "started", [], "c" * 64, {"input_tokens": 10}, "run-1-running",
        )
        await app.report_run_transition(
            provider.provider_ref, automation, run, 2, "2026-10-27T03:03:00Z",
            "succeeded", "complete", ["project://one-creator"], "d" * 64,
            {"input_tokens": 10, "output_tokens": 20}, "run-1-done",
        )
        assert (await app.get_run(run))["run"]["state"] == "succeeded"
        try:
            await app.report_run_transition(
                provider.provider_ref, automation, run, 3, "2026-10-27T03:04:00Z",
                "running", "rollback", [], "e" * 64, {}, "run-1-rollback",
            )
        except ValueError as error:
            assert "terminal" in str(error)
        else:
            raise AssertionError("terminal Resident Run accepted a rollback")

        connection = connection_ref("muse-fixture", "mail")
        await app.report_connection_observation(
            provider.provider_ref, connection, 1, "2026-10-27T03:05:00Z",
            "connected", "f" * 64, "oauth-valid",
            {"name": "Mail", "kind": "email", "direction": "inbound"}, "connection-1",
        )
        assert (await app.get_connection(connection))["connection"]["state"] == "connected"
        try:
            await app.report_connection_observation(
                provider.provider_ref, connection, 2, "2026-10-27T03:05:30Z",
                "connected", "0" * 64, "bad-payload",
                {"name": "Mail", "kind": "email", "token": "must-not-land"},
                "connection-secret",
            )
        except ValueError as error:
            assert "credential" in str(error)
        else:
            raise AssertionError("credential-shaped Resident report was accepted")

        principal[0] = "intruder"
        try:
            await app.report_provider_observation(
                provider.provider_ref, 2, "2026-10-27T03:06:00Z", "degraded",
                [], "1" * 64, "intruder-1",
            )
        except PermissionError:
            pass
        else:
            raise AssertionError("unbound principal reported Resident evidence")

        principal[0] = "muse-host"
        try:
            await app.report_provider_observation(
                provider.provider_ref, 1, "2026-10-27T03:06:00Z", "degraded",
                [], "1" * 64, "provider-conflict",
            )
        except ValueError as error:
            assert "sequence conflict" in str(error)
        else:
            raise AssertionError("same generation accepted different evidence")

        configured_reports = SqlResidentReportRepository(
            factory=runtime.relational,
            configured_bindings=(("resident-provider://muse", "muse-cloud-host"),),
        )
        configured = reported_provider_configurations(
            configured_reports, clock=lambda: "2026-10-27T03:06:00Z", raw='''[
              {"id":"muse","display_name":"Muse","ttl_seconds":86400,
               "offers":["automation.schedule","computer.browser"],
               "reporter_principal_ids":["muse-cloud-host"]}
            ]''',
        )
        assert configured[0].registration.descriptor.provider_ref == "resident-provider://muse"
        assert configured[0].reporter_principal_ids == ("muse-cloud-host",)
        assert configured_reports.bound("resident-provider://muse", "muse-cloud-host") is True
        configured_view = await configured[0].registration.descriptor.describe()
        assert configured_view["state"] == "declared"
        assert configured_view["freshness"]["ttl_seconds"] == 86_400


def main() -> int:
    asyncio.run(exercise())
    print("Resident reports: binding, replay, monotonic evidence, terminal runs, and no-API reads pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
