"""Characterize Activity's LWW storage and pure projections against legacy API."""

import tempfile
from pathlib import Path

from activity import api as legacy

from oc_app.domains.activity.infrastructure import ObjectDbActivityRepository
from oc_app.domains.activity.use_cases import beat, candidates, dismiss, overview, panorama, presence, project_activity, scan, schedulable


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
            {"session_id": "s1", "engine": "codex", "cwd": "/work/a", "repo_root": "/work/a", "git_branch": "main", "project": None, "first_at": "2026-08-22T07:00:00Z", "last_at": "2026-08-22T07:59:00Z", "turns": 2, "size_bytes": 12, "head_line": "migrate"},
        ], policy_document=POLICY)
        dismiss(repository, "core-host", [{"repo_root": "/other", "reason": "not ours"}], at=NOW)
        new_presence = presence(repository.nodes(), now=NOW, policy_document=POLICY)
        old_presence = legacy.presence([node.model_dump(mode="json")], now=legacy.parse(NOW), policy_document=POLICY)
        assert new_presence == old_presence
        assert schedulable(repository.nodes(), now=NOW, policy_document=POLICY) == legacy.schedulable(
            [node.model_dump(mode="json")], now=legacy.parse(NOW), policy_document=POLICY)
        new_candidates = candidates(repository.machines(), now=NOW, policy_document=POLICY)
        old_candidates = legacy.candidates([item.model_dump(mode="json") for item in repository.machines()], now=legacy.parse(NOW), policy_document=POLICY)
        assert new_candidates == old_candidates
        machines = repository.machines()
        seats = [{"hand_ref": "hand://core", "machine_ref": "machine://core-host", "engine": "codex", "title": "Core"}]
        work = [{"node_id": "core-host:runner", "card_ref": "card://1", "project": "alpha", "workitem_ref": "workitem://alpha/wi_a-x", "role": "builder"}]
        roles = {"builder": ["runner"]}
        new_panorama = panorama(repository.nodes(), machines, seats=seats, work=work, roles=roles, now=NOW, policy_document=POLICY)
        old_panorama = legacy.panorama([node.model_dump(mode="json")], [item.model_dump(mode="json") for item in machines], seats=seats, work=work, roles=roles, now=legacy.parse(NOW), policy_document=POLICY)
        assert new_panorama == old_panorama
        assert project_activity(machines) == legacy.project_activity([item.model_dump(mode="json") for item in machines], now=legacy.parse(NOW), policy_document=POLICY)
        assert overview(repository.nodes(), machines, now=NOW, policy_document=POLICY) == {
            "seats": {"total": 1, "known": 1, "unknown": 0, "busy": 1, "by_kind": {"runner": 1}},
            "candidates": 1,
            "machines": [{"machine": "core-host", "machine_ref": "machine://core-host", "sightings": 1, "dismissals": 1, "scanned_at": NOW}],
            "how_to": {"看全景": "activity_query(view='panorama')", "看存量入口": "activity_query(view='candidates')"},
        }
    print("oc_app Activity: LWW rows and legacy-equivalent presence/candidate projections pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
