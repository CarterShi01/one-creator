"""Characterize Activity's LWW storage, projections, and text purge."""

import json
import sqlite3
import tempfile
from pathlib import Path

from oc_app.modules.activity.adapters import ObjectDbActivityRepository
from oc_app.modules.activity.domain import beat, candidates, dismiss, overview, panorama, presence, project_activity, scan, schedulable


NOW = "2026-08-22T08:00:00Z"
POLICY = {"presence": {"runner_seconds": 90, "interactive_seconds": 90},
          "scan": {"retention_days": 14, "ignore_path_globs": []},
          "candidates": {"window_days": 7, "min_turns": 2, "max_open": 20}}


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-activity-") as directory:
        repository = ObjectDbActivityRepository(Path(directory) / "object.db")
        node = beat(repository, "core-host:runner", at=NOW, kind="runner", driver="codex",
                    executor="codex", capacity=2, active=1, health="ok", projects=["alpha", "alpha"])
        assert node.projects == ["alpha"]
        scan(repository, "core-host", at=NOW, machine_ref="machine://core-host", sightings=[
            {"session_id": "s1", "engine": "codex", "cwd": "/work/a", "repo_root": "/work/a", "git_branch": "main", "project": None, "first_at": "2026-08-22T07:00:00Z", "last_at": "2026-08-22T07:59:00Z", "turns": 2, "size_bytes": 12},
        ], policy_document=POLICY)
        dismiss(repository, "core-host", [{"repo_root": "/other", "reason": "not ours"}], at=NOW)
        new_presence = presence(repository.nodes(), now=NOW, policy_document=POLICY)
        assert new_presence[0]["node_id"] == "core-host:runner" and new_presence[0]["known"]
        assert schedulable(repository.nodes(), now=NOW, policy_document=POLICY)[0]["capacity"] == 2
        new_candidates = candidates(repository.machines(), now=NOW, policy_document=POLICY)
        assert new_candidates[0]["repo_root"] == "/work/a"
        machines = repository.machines()
        seats = [{"hand_ref": "hand://core", "machine_ref": "machine://core-host", "engine": "codex", "title": "Core"}]
        work = [{"node_id": "core-host:runner", "card_ref": "card://1", "project": "alpha", "workitem_ref": "workitem://alpha/wi_a-x", "role": "builder"}]
        roles = {"builder": ["runner"]}
        new_panorama = panorama(repository.nodes(), machines, seats=seats, work=work, roles=roles, now=NOW, policy_document=POLICY)
        observed = next(row for row in new_panorama["seats"] if row["node_id"] == "core-host:runner")
        assert observed["doing"][0]["placements"] == ["runner"]
        assert project_activity(machines) == []
        assert overview(repository.nodes(), machines, now=NOW, policy_document=POLICY) == {
            "seats": {"total": 1, "known": 1, "unknown": 0, "busy": 1, "by_kind": {"runner": 1}},
            "candidates": 1,
            "machines": [{"machine": "core-host", "machine_ref": "machine://core-host", "sightings": 1, "dismissals": 1, "scanned_at": NOW}],
            "how_to": {"看全景": "activity_query(view='panorama')", "看存量入口": "activity_query(view='candidates')"},
        }
        forbidden = "head" + "_" + "line"
        database = Path(directory) / "object.db"
        legacy = {
            "sightings": [{
                "session_id": "legacy", "engine": "codex", "cwd": "/work/legacy",
                "repo_root": "/work/legacy", "git_branch": None, "project": None,
                "first_at": NOW, "last_at": NOW, "turns": 1, "size_bytes": 10,
                forbidden: "private session text",
            }],
            "dismissals": [],
        }
        with sqlite3.connect(database) as connection:
            connection.execute(
                "INSERT INTO machine_activity(machine,owner_ref,machine_ref,scanned_at,updated_at,doc) "
                "VALUES(?,?,?,?,?,?)",
                ("legacy-host", "principal://legacy-test", "machine://legacy-host", NOW, NOW,
                 json.dumps(legacy)),
            )
        legacy_repository = ObjectDbActivityRepository(database, owner_ref="principal://legacy-test")
        decoded = legacy_repository.machines()[0]
        assert decoded.sightings[0].session_id == "legacy"
        with sqlite3.connect(database) as connection:
            raw = connection.execute(
                "SELECT doc FROM machine_activity WHERE machine='legacy-host'"
            ).fetchone()[0]
            migration = connection.execute(
                "SELECT count FROM activity_migration_receipt "
                "WHERE owner_ref='principal://legacy-test' AND migration='activity-session-text-purge-v1'"
            ).fetchone()
        assert forbidden not in json.loads(raw)["sightings"][0]
        assert migration == (1,), "purge receipt stores a count, never the removed text"
    print("oc_app Activity: LWW rows and legacy-equivalent presence/candidate projections pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
