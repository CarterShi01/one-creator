"""Object DB repositories for Automation Runner and Project admission policy."""

from __future__ import annotations

import json
from pathlib import Path

from storage.relational import SQLiteFactory, SQLiteRepository
from oc_app.bootstrap.storage import repository_factory

from .domain import AutomationRunner, ProjectAutomationPolicy


class AutomationControlConflict(RuntimeError):
    """A Runner or Project policy CAS precondition did not match."""


class AutomationControlRepository(SQLiteRepository):
    def __init__(self, path: str | Path | None = None, *, factory: SQLiteFactory | None = None,
                 connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    def runner(self, runner_ref: str) -> AutomationRunner | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM automation_runner WHERE runner_ref=?", (runner_ref,),
            ).fetchone()
        return AutomationRunner.model_validate_json(row["doc"]) if row else None

    def runners(self) -> list[AutomationRunner]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM automation_runner ORDER BY runner_ref"
            ).fetchall()
        return [AutomationRunner.model_validate_json(row["doc"]) for row in rows]

    def put_runner(self, runner: AutomationRunner, *, expected_revision: int | None) -> bool:
        document = runner.model_dump_json(exclude_none=True)
        with self._write() as connection:
            row = connection.execute(
                "SELECT revision FROM automation_runner WHERE runner_ref=?",
                (runner.runner_ref,),
            ).fetchone()
            if row is None:
                if expected_revision is not None or runner.revision != 1:
                    raise AutomationControlConflict(
                        "a new Automation Runner must start at revision 1"
                    )
                connection.execute(
                    "INSERT INTO automation_runner("
                    "runner_ref,status,revision,updated_at,doc) VALUES(?,?,?,?,?)",
                    (runner.runner_ref, runner.status, runner.revision,
                     runner.updated_at, document),
                )
                return True
            actual = int(row["revision"])
            if expected_revision is None or actual != expected_revision:
                raise AutomationControlConflict("Automation Runner revision conflict")
            if runner.revision != actual + 1:
                raise AutomationControlConflict(
                    "Automation Runner revision must increment by one"
                )
            changed = connection.execute(
                "UPDATE automation_runner SET status=?,revision=?,updated_at=?,doc=? "
                "WHERE runner_ref=? AND revision=?",
                (runner.status, runner.revision, runner.updated_at, document,
                 runner.runner_ref, expected_revision),
            ).rowcount
            if changed != 1:
                raise AutomationControlConflict("Automation Runner revision conflict")
        return False

    def policy(self, project: str) -> ProjectAutomationPolicy | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM project_automation_policy WHERE project=?", (project,),
            ).fetchone()
        if row is None:
            return None
        value = json.loads(row["doc"])
        if value.get("schema_version") == "oc.project-automation-policy/1":
            value = {key: value[key] for key in (
                "project", "enabled", "max_concurrency", "revision",
                "created_by", "updated_by", "created_at", "updated_at",
            ) if key in value}
            value["schema_version"] = "oc.project-automation-policy/2"
        return ProjectAutomationPolicy.model_validate(value)

    def policies(self) -> list[ProjectAutomationPolicy]:
        with self._read() as connection:
            projects = [str(row["project"]) for row in connection.execute(
                "SELECT project FROM project_automation_policy ORDER BY project"
            ).fetchall()]
        return [row for project in projects if (row := self.policy(project)) is not None]

    def put_policy(self, policy: ProjectAutomationPolicy,
                   *, expected_revision: int | None) -> bool:
        document = policy.model_dump_json(exclude_none=True)
        with self._write() as connection:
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
