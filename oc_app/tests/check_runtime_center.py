"""Runtime Center composes bounded sources and degrades independently."""

from __future__ import annotations

import os
from unittest.mock import patch

from automation import (
    AutomationAttemptBinding, AutomationControlActor, AutomationControlApplication,
    AutomationLane, ProjectAutomationPolicy, RuntimeCenterApplication,
)
from hands.control.domain import (
    RuntimeAgentView, RuntimeCapabilities, RuntimeHarnessView, RuntimeHostView,
    RuntimeProviderUnauthorized, RuntimeProviderUnavailable, RuntimeSessionView,
)
from hands.task_sessions.domain import TaskSessionBinding


NOW = "2026-08-31T00:00:00Z"


class ControlRepository:
    def lanes(self):
        return [AutomationLane(
            lane_ref="beijing-pi", name="Beijing Pi", agent_ref="agent://pi",
            placement_selector="beijing", status="enabled", max_concurrency=2,
            allowed_projects=("demo",), revision=1, created_by="founder",
            updated_by="founder", created_at=NOW, updated_at=NOW,
        )]

    def policies(self):
        return [ProjectAutomationPolicy(
            project="demo", enabled=True, default_lane_ref="beijing-pi",
            allowed_lane_refs=("beijing-pi",), max_concurrency=2,
            revision=1, created_by="founder", updated_by="founder",
            created_at=NOW, updated_at=NOW,
        )]

    def policy(self, project):
        return next((row for row in self.policies() if row.project == project), None)


class SessionRepository:
    def active(self, projects=None, *, limit=200):
        return [TaskSessionBinding(
            binding_id="tsb_00000000000000000000000000000001",
            project="demo", task_id="2", provider_session_ref="session-1",
            provider_agent_ref="pi", idempotency_key="automatic:1",
            created_by="automation://prefect", created_at=NOW,
            origin="automation", lane_ref="beijing-pi", lane_revision=1,
        )]


class AttemptRepository:
    def recent(self, projects=None, *, limit=100):
        return [AutomationAttemptBinding(
            attempt_id="pat_00000000000000000000000000000001",
            project="demo", task_id="2", task_revision="7",
            prefect_flow_run_ref="flow-1",
            task_session_binding_id="tsb_00000000000000000000000000000001",
            idempotency_key="attempt-1", lane_ref="beijing-pi", lane_revision=1,
            resolved_agent_ref="pi", created_at=NOW, updated_at=NOW,
        )]


class Provider:
    name = "omnigent"

    def capabilities(self):
        return RuntimeCapabilities("omnigent", "available", NOW)

    def list_agents(self):
        return [RuntimeAgentView("omnigent", "pi", "Pi HY3", "pi", NOW)]

    def list_hosts(self):
        return [RuntimeHostView(
            "omnigent", "host-bj", "Beijing", "online", True, None,
            ("pi",), NOW,
        )]

    def list_harnesses(self):
        return [RuntimeHarnessView(
            "omnigent", "pi", "Pi", None, "native", "native", "native",
            "oauth", True, False, NOW,
        )]

    def list_sessions(self, query):
        return ([RuntimeSessionView(
            "omnigent", "session-1", "Implement", "running", "pi", "Pi HY3",
            "pi", "host-bj", "runner-1", True, True, False, None, None, None,
            0, 1, 2, NOW,
        )], None)


class UnavailableProvider(Provider):
    def capabilities(self):
        raise RuntimeProviderUnavailable("offline")

    def list_agents(self):
        raise RuntimeProviderUnavailable("offline")

    def list_hosts(self):
        raise RuntimeProviderUnavailable("offline")

    def list_harnesses(self):
        raise RuntimeProviderUnavailable("offline")

    def list_sessions(self, query):
        raise RuntimeProviderUnavailable("offline")


class PartialProvider(Provider):
    def list_harnesses(self):
        raise RuntimeProviderUnauthorized("least-privilege token")


def application(provider=Provider(), prefect=None):
    control = AutomationControlApplication(
        ControlRepository(), actor=lambda: AutomationControlActor("founder", founder=True),
        project_exists=lambda project: project == "demo", clock=lambda: NOW,
    )
    return RuntimeCenterApplication(
        control, provider, SessionRepository(), AttemptRepository(),
        prefect_probe=prefect or (lambda: {
            "availability": "available", "observed_at": NOW,
            "deployments": [], "last_scan": None,
        }), clock=lambda: NOW,
    )


def check() -> None:
    with patch.dict(os.environ, {"OC_AUTOMATION_PLACEMENTS_JSON":
            '{"beijing":{"provider_host_ref":"host-bj","workspace":"/srv/demo"}}'}):
        page = application().runtime_center()
    assert page["partial"] is False
    assert page["summary"]["available_lanes"] == 1
    assert page["summary"]["running_sessions"] == 1
    assert page["sessions"][0]["binding"]["task_id"] == "2"
    assert page["sessions"][0]["attempt"]["prefect_flow_run_ref"] == "flow-1"

    degraded = application(UnavailableProvider()).runtime_center()
    assert degraded["partial"] is True
    assert degraded["sources"]["omnigent"]["availability"] == "unavailable"
    assert degraded["projects"][0]["project"] == "demo"

    partial = application(PartialProvider()).runtime_center()
    assert partial["partial"] is True
    assert partial["sources"]["omnigent"]["availability"] == "partial"
    assert partial["sources"]["omnigent"]["resources"]["harnesses"] == "unauthorized"
    assert partial["resources"]["agents"][0]["ref"] == "pi"
    assert partial["resources"]["hosts"][0]["ref"] == "host-bj"
    assert partial["sessions"][0]["ref"] == "session-1"


def main() -> int:
    check()
    print("Runtime Center: federated summary, joins and partial failure pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
