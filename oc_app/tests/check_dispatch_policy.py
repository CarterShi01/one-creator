"""Resident dispatcher reads policy/Lane and applies scan concurrency."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from automation.prefect_flows import dispatch_ready


class Control:
    def enabled_projects(self):
        return ("demo",)

    def get_project_policy(self, project):
        return {"policy": {
            "project": project,
            "enabled": True,
            "max_concurrency": 1,
        }}

    def resolve_lane(self, project, lane_ref):
        assert project == "demo" and lane_ref == "beijing-pi"
        return SimpleNamespace(lane_ref=lane_ref, max_concurrency=2)


class Work:
    def ready_tasks(self, project):
        return {"tasks": [
            {"id": "1", "revision": "a", "execution": {"mode": "automatic", "lane_ref": "beijing-pi"}},
            {"id": "2", "revision": "b", "execution": {"mode": "automatic", "lane_ref": "beijing-pi"}},
        ]}


def main() -> int:
    submitted = []

    def run(*args, **kwargs):
        submitted.append((args, kwargs))
        return SimpleNamespace(id="flow-1")

    with patch("automation.prefect_flows.build_automation_control_application", return_value=Control()), \
         patch("automation.prefect_flows.build_automation_application", return_value=SimpleNamespace(work=Work())), \
         patch("automation.prefect_flows.active_dispatch_counts", return_value=({}, {})), \
         patch("automation.prefect_flows.run_deployment", side_effect=run):
        result = dispatch_ready.fn()
    assert result["projects"] == 1 and result["ready"] == 2
    assert result["dispatched"] == 1 and len(result["skipped"]) == 1
    assert result["skipped"][0]["reason"] == "project concurrency exhausted"
    assert "oc-lane:beijing-pi" in submitted[0][1]["tags"]
    print("Dispatcher policy: enabled Project, Lane routing and scan concurrency pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
