"""Contract checks for Automation Lane and Project admission policy."""

from __future__ import annotations

import tempfile
from pathlib import Path

from automation.control import (
    AutomationControlActor,
    AutomationControlApplication,
    AutomationControlConflict,
    AutomationControlRepository,
)
from oc_app.platform.persistence.object_db import connect, immediate_transaction


NOW = "2026-08-31T00:00:00Z"


def seed_project(path: Path, slug: str) -> None:
    with connect(path) as connection, immediate_transaction(connection):
        connection.execute(
            "INSERT INTO project(slug,owner_ref,status,exposure,revision,created_at,updated_at,doc) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (slug, "principal://founder", "active", "private", 1, NOW, NOW,
             '{"slug":"' + slug + '","owner_ref":"principal://founder",'
             '"status":"active","exposure":"private","revision":1,'
             '"created_at":"' + NOW + '","updated_at":"' + NOW + '"}'),
        )


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-automation-control-") as directory:
        path = Path(directory) / "object.db"
        for slug in ("alpha", "beta"):
            seed_project(path, slug)

        audit: list[dict] = []
        actor = AutomationControlActor(
            principal_id="founder", founder=True, allowed_projects=("alpha", "beta"),
        )
        repository = AutomationControlRepository(path)
        app = AutomationControlApplication(
            repository, actor=lambda: actor,
            project_exists=lambda slug: slug in {"alpha", "beta"},
            clock=lambda: NOW, audit=audit.append,
        )

        created = app.create_lane(
            lane_ref="beijing-pi", name="Beijing Pi",
            agent_ref="agent://pi", placement_selector="beijing",
            allowed_projects=("alpha",), max_concurrency=2,
        )
        assert created["created"] is True
        assert created["lane"]["status"] == "disabled"
        assert created["lane"]["revision"] == 1

        enabled = app.update_lane(
            "beijing-pi", 1, status="enabled", name="Beijing Pi/HY3",
        )
        assert enabled["lane"]["revision"] == 2
        assert enabled["lane"]["status"] == "enabled"
        try:
            app.update_lane("beijing-pi", 1, status="disabled")
        except (AutomationControlConflict, RuntimeError):
            pass
        else:
            raise AssertionError("stale Automation Lane revision was accepted")

        policy = app.set_project_policy(
            project="alpha", enabled=True,
            default_lane_ref="beijing-pi", allowed_lane_refs=("beijing-pi",),
            max_concurrency=1,
        )
        assert policy["created"] is True
        assert app.enabled_projects() == ("alpha",)
        assert app.resolve_lane("alpha").lane_ref == "beijing-pi"

        try:
            app.set_project_policy(
                project="beta", enabled=True,
                default_lane_ref="beijing-pi", allowed_lane_refs=("beijing-pi",),
            )
        except ValueError as error:
            assert "does not allow Project" in str(error)
        else:
            raise AssertionError("cross-Project Automation Lane was accepted")

        drained = app.drain_lane("beijing-pi", 2)
        assert drained["lane"]["status"] == "draining"
        try:
            app.resolve_lane("alpha")
        except RuntimeError as error:
            assert "not enabled" in str(error)
        else:
            raise AssertionError("draining Lane accepted new automation")

        member = AutomationControlApplication(
            repository,
            actor=lambda: AutomationControlActor(
                principal_id="member", allowed_projects=("alpha",),
            ),
            project_exists=lambda slug: slug in {"alpha", "beta"},
            clock=lambda: NOW,
        )
        assert member.list_lanes()["count"] == 1
        assert member.get_project_policy("alpha")["configured"] is True
        try:
            member.update_lane("beijing-pi", 3, status="enabled")
        except PermissionError:
            pass
        else:
            raise AssertionError("non-founder changed Automation Lane policy")
        try:
            member.get_project_policy("beta")
        except KeyError:
            pass
        else:
            raise AssertionError("member read another Project automation policy")

        assert len(audit) == 4
        assert [entry["action"] for entry in audit] == [
            "lane-created", "lane-updated", "project-policy-created", "lane-updated",
        ]

    print("Automation Control: Lane, Project policy, CAS and authorization pass")


if __name__ == "__main__":
    main()
