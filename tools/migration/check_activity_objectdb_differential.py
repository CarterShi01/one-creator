#!/usr/bin/env python3
"""Prove Activity's old LWW adapter and oc_app share one physical row contract."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
for candidate in (str(REPO / "brain-mcp" / "kernel"), str(REPO)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from activity_rows import ActivityRows  # noqa: E402
from oc_app.domains.activity.infrastructure import ObjectDbActivityRepository  # noqa: E402
from oc_app.domains.activity.use_cases import beat, dismiss, scan  # noqa: E402


NOW = "2026-08-22T08:00:00Z"
POLICY = {
    "presence": {"runner_seconds": 90, "interactive_seconds": 90},
    "scan": {"retention_days": 14, "ignore_path_globs": []},
    "candidates": {"window_days": 7, "min_turns": 1, "max_open": 20},
}


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-activity-differential-") as directory:
        path = str(Path(directory) / "oc.db")
        old_nodes = ActivityRows("agent_node", path=path, owner_ref="founder")
        old_machines = ActivityRows("machine_activity", path=path, owner_ref="founder")
        old_nodes.put_row("host:runner", {
            "node_id": "host:runner", "kind": "runner", "driver": "legacy",
            "executor": "codex", "hand_ref": None, "machine_ref": None,
            "projects": ["alpha"], "project": None, "capacity": 1, "active": 0,
            "health": "ok", "renew_errors": 0, "last_error": "",
            "last_seen": "2026-08-22T07:00:00Z", "updated_at": "2026-08-22T07:00:00Z",
        })
        old_machines.put_row("host", {
            "machine": "host", "machine_ref": "machine://host", "sightings": [],
            "dismissals": [], "scanned_at": "2026-08-22T07:00:00Z",
            "updated_at": "2026-08-22T07:00:00Z",
        })

        current = ObjectDbActivityRepository(path, owner_ref="founder")
        assert current.node("host:runner").driver == "legacy"
        assert current.machine("host").machine_ref == "machine://host"

        node = beat(current, "host:runner", at=NOW, driver="codex", projects=["beta", "beta"],
                    capacity=2, active=1)
        assert old_nodes.get_row("host:runner") == node.model_dump(mode="json")

        machine = scan(current, "host", at=NOW, machine_ref="machine://host", policy_document=POLICY,
                       sightings=[{
                           "session_id": "s1", "engine": "codex", "cwd": "/work/a",
                           "repo_root": "/work/a", "git_branch": "main", "project": None,
                           "first_at": "2026-08-22T07:00:00Z", "last_at": "2026-08-22T07:59:00Z",
                           "turns": 2, "size_bytes": 12, "head_line": "migrate",
                       }])
        assert old_machines.get_row("host") == machine.model_dump(mode="json")

        dismissed = dismiss(current, "host", [{"repo_root": "/other", "reason": "not ours"}], at=NOW)
        assert old_machines.get_row("host") == dismissed.model_dump(mode="json")
    print("Activity Object DB differential: legacy write/new read/new LWW write/legacy read pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
