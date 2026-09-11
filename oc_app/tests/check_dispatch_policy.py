"""Resident dispatcher applies Project admission and resolved Runner concurrency."""

from __future__ import annotations

from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest.mock import patch

from automation.prefect_flows import dispatch_ready


class Control:
    def enabled_projects(self):
        return ("demo",)

    def get_project_policy(self, project):
        return {"policy": {"project": project, "enabled": True, "max_concurrency": 1}}

class Work:
    def ready_tasks(self, project):
        return {"tasks": [
            {"id": "1", "revision": "a", "assignee": "automation-operator",
             "execution": {"mode": "automatic", "hand": "pi"}},
            {"id": "2", "revision": "b", "assignee": "automation-operator",
             "execution": {"mode": "automatic", "hand": "pi"}},
        ]}


class Signals:
    def __init__(self):
        self.resolved = []

    def resolve_unroutable(self, project, task_id, *, resolved_at):
        self.resolved.append((project, task_id))
        return ()

    def resolve_stale_unroutable(self, project, active_task_ids, *, resolved_at):
        assert project == "demo" and active_task_ids == {"1", "2"}
        return 0


class Automation:
    work = Work()
    founder_signals = Signals()

    def plan(self, project, task):
        assert project == "demo" and task["assignee"] == "automation-operator"
        return {
            "runner_ref": "beijing-pi", "max_concurrency": 2,
            "resolved_hand": "pi", "resolved_assignee": task["assignee"],
            "resolved_machine_ref": "machine://beijing",
        }


def main() -> int:
    submitted = []

    def run(*args, **kwargs):
        submitted.append((args, kwargs))
        return SimpleNamespace(id="flow-1")

    with (
        TemporaryDirectory(prefix="oc-dispatch-", dir="/tmp") as directory,
        patch("automation.prefect_flows.build_automation_control_application", return_value=Control()),
        patch("automation.prefect_flows.build_automation_application", return_value=Automation()),
        patch("automation.prefect_flows.active_dispatch_counts", return_value=({}, {})),
        patch("automation.prefect_flows.run_deployment", side_effect=run),
    ):
        from oc_app.bootstrap.storage import configure_storage
        catalog, runtime = configure_storage(storage_root=directory)
        runtime.initialize()
        from oc_app.bootstrap.storage import activate_sql_storage
        activate_sql_storage(catalog=catalog, runtime=runtime, mode='fresh', source_digest='dispatch-test')
        with patch("oc_app.bootstrap.storage.configure_storage", return_value=(catalog, runtime)):
            result = dispatch_ready.fn()
    assert result["projects"] == 1 and result["ready"] == 2
    assert result["dispatched"] == 1 and len(result["skipped"]) == 1
    assert result["skipped"][0]["reason"] == "project concurrency exhausted"
    assert "oc-runner:beijing-pi" in submitted[0][1]["tags"]
    assert "oc-hand:pi" in submitted[0][1]["tags"]
    assert "oc-machine:machine://beijing" in submitted[0][1]["tags"]
    assert "oc-assignee:automation-operator" in submitted[0][1]["tags"]
    assert Automation.founder_signals.resolved == [("demo", "1"), ("demo", "2")]
    print("Dispatcher policy: Project × Hand Runner routing and concurrency pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
