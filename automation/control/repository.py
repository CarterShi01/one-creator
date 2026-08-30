"""Object DB repositories for Automation Lane and Project admission policy."""

from __future__ import annotations

from pathlib import Path

from oc_app.platform.persistence.object_db import connect, immediate_transaction

from .domain import AutomationLane, ProjectAutomationPolicy


class AutomationControlConflict(RuntimeError):
    """A Lane or Project policy CAS precondition did not match."""


class AutomationControlRepository:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = path

    def lane(self, lane_ref: str) -> AutomationLane | None:
        with connect(self.path) as connection:
            row = connection.execute(
                "SELECT doc FROM automation_lane WHERE lane_ref=?", (lane_ref,),
            ).fetchone()
        return AutomationLane.model_validate_json(row["doc"]) if row else None

    def lanes(self) -> list[AutomationLane]:
        with connect(self.path) as connection:
            rows = connection.execute(
                "SELECT doc FROM automation_lane ORDER BY lane_ref"
            ).fetchall()
        return [AutomationLane.model_validate_json(row["doc"]) for row in rows]

    def put_lane(self, lane: AutomationLane, *, expected_revision: int | None) -> bool:
        document = lane.model_dump_json(exclude_none=True)
        with connect(self.path) as connection, immediate_transaction(connection):
            row = connection.execute(
                "SELECT revision FROM automation_lane WHERE lane_ref=?", (lane.lane_ref,),
            ).fetchone()
            if row is None:
                if expected_revision is not None or lane.revision != 1:
                    raise AutomationControlConflict(
                        "a new Automation Lane must start at revision 1"
                    )
                connection.execute(
                    "INSERT INTO automation_lane("
                    "lane_ref,status,revision,updated_at,doc) VALUES(?,?,?,?,?)",
                    (lane.lane_ref, lane.status, lane.revision, lane.updated_at, document),
                )
                return True
            actual = int(row["revision"])
            if expected_revision is None or actual != expected_revision:
                raise AutomationControlConflict("Automation Lane revision conflict")
            if lane.revision != actual + 1:
                raise AutomationControlConflict("Automation Lane revision must increment by one")
            changed = connection.execute(
                "UPDATE automation_lane SET status=?,revision=?,updated_at=?,doc=? "
                "WHERE lane_ref=? AND revision=?",
                (lane.status, lane.revision, lane.updated_at, document,
                 lane.lane_ref, expected_revision),
            ).rowcount
            if changed != 1:
                raise AutomationControlConflict("Automation Lane revision conflict")
        return False

    def policy(self, project: str) -> ProjectAutomationPolicy | None:
        with connect(self.path) as connection:
            row = connection.execute(
                "SELECT doc FROM project_automation_policy WHERE project=?", (project,),
            ).fetchone()
        return ProjectAutomationPolicy.model_validate_json(row["doc"]) if row else None

    def policies(self) -> list[ProjectAutomationPolicy]:
        with connect(self.path) as connection:
            rows = connection.execute(
                "SELECT doc FROM project_automation_policy ORDER BY project"
            ).fetchall()
        return [ProjectAutomationPolicy.model_validate_json(row["doc"]) for row in rows]

    def put_policy(self, policy: ProjectAutomationPolicy,
                   *, expected_revision: int | None) -> bool:
        document = policy.model_dump_json(exclude_none=True)
        with connect(self.path) as connection, immediate_transaction(connection):
            row = connection.execute(
                "SELECT revision FROM project_automation_policy WHERE project=?",
                (policy.project,),
            ).fetchone()
            if row is None:
                if expected_revision is not None or policy.revision != 1:
                    raise AutomationControlConflict(
                        "a new Project automation policy must start at revision 1"
                    )
                connection.execute(
                    "INSERT INTO project_automation_policy("
                    "project,enabled,revision,updated_at,doc) VALUES(?,?,?,?,?)",
                    (policy.project, int(policy.enabled), policy.revision,
                     policy.updated_at, document),
                )
                return True
            actual = int(row["revision"])
            if expected_revision is None or actual != expected_revision:
                raise AutomationControlConflict("Project automation policy revision conflict")
            if policy.revision != actual + 1:
                raise AutomationControlConflict(
                    "Project automation policy revision must increment by one"
                )
            changed = connection.execute(
                "UPDATE project_automation_policy SET enabled=?,revision=?,updated_at=?,doc=? "
                "WHERE project=? AND revision=?",
                (int(policy.enabled), policy.revision, policy.updated_at, document,
                 policy.project, expected_revision),
            ).rowcount
            if changed != 1:
                raise AutomationControlConflict("Project automation policy revision conflict")
        return False


__all__ = ["AutomationControlConflict", "AutomationControlRepository"]
