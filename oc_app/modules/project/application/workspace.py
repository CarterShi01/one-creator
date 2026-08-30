"""Authorized Project execution-workspace use cases."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from ..domain.workspace import ProjectWorkspace


class ProjectWorkspaceRepository(Protocol):
    def workspace(self, project: str) -> ProjectWorkspace | None: ...
    def workspaces(self) -> list[ProjectWorkspace]: ...
    def put(self, value: ProjectWorkspace, *, expected_revision: int | None) -> bool: ...


@dataclass(frozen=True, slots=True)
class ProjectWorkspaceActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()


@dataclass(slots=True)
class ProjectWorkspaceApplication:
    repository: ProjectWorkspaceRepository
    actor: Callable[[], ProjectWorkspaceActor]
    project_exists: Callable[[str], bool]
    machine_exists: Callable[[str], bool]
    clock: Callable[[], str]
    binding_evidence: Callable[..., bool] | None = None
    audit: Callable[[dict], object] | None = None

    def list_workspaces(self) -> dict:
        actor = self.actor()
        rows = self.repository.workspaces()
        if not actor.founder:
            allowed = set(actor.allowed_projects)
            rows = [row for row in rows if row.project in allowed]
        return {"count": len(rows), "workspaces": [self._public(row, actor) for row in rows]}

    def get_workspace(self, project: str) -> dict:
        slug = self._authorize_project(project)
        row = self.repository.workspace(slug)
        return {"project": slug, "configured": row is not None,
                "workspace": self._public(row, self.actor()) if row else None}

    def resolve_confirmed(self, project: str) -> ProjectWorkspace:
        slug = self._authorize_project(project)
        row = self.repository.workspace(slug)
        if row is None:
            raise RuntimeError(f"Project {slug!r} has no execution workspace")
        if row.verification != "confirmed":
            raise RuntimeError(f"Project {slug!r} execution workspace is not confirmed")
        return row

    def set_workspace(self, *, project: str, machine_ref: str, workspace: str,
                      expected_revision: int | None = None) -> dict:
        actor = self._founder()
        slug = self._project(project)
        machine = str(machine_ref).strip()
        if not self.machine_exists(machine):
            raise KeyError(machine)
        current = self.repository.workspace(slug)
        self._check_revision(current, expected_revision)
        stamp = self.clock()
        row = ProjectWorkspace(
            project=slug, machine_ref=machine, workspace=workspace,
            verification="unverified", root_fingerprint=None,
            revision=1 if current is None else current.revision + 1,
            created_by=actor.principal_id if current is None else current.created_by,
            updated_by=actor.principal_id,
            created_at=stamp if current is None else current.created_at,
            updated_at=stamp,
        )
        created = self.repository.put(row, expected_revision=current.revision if current else None)
        self._audit("project-workspace-created" if created else "project-workspace-moved", row)
        return {"created": created, "workspace": self._public(row, actor)}

    def confirm_workspace(self, *, project: str, expected_revision: int,
                          root_fingerprint: str) -> dict:
        actor = self._founder()
        slug = self._project(project)
        current = self.repository.workspace(slug)
        if current is None:
            raise KeyError(slug)
        self._check_revision(current, expected_revision)
        fingerprint = str(root_fingerprint).strip()
        if self.binding_evidence is None or not self.binding_evidence(
            project_ref=f"project://{slug}", machine_ref=current.machine_ref,
            root_fingerprint=fingerprint,
        ):
            raise PermissionError(
                "Project workspace confirmation requires an applied binding receipt "
                "for the same Project, Machine and root fingerprint"
            )
        row = ProjectWorkspace.model_validate({
            **current.model_dump(mode="json"),
            "verification": "confirmed",
            "root_fingerprint": fingerprint,
            "revision": current.revision + 1,
            "updated_by": actor.principal_id,
            "updated_at": self.clock(),
        })
        self.repository.put(row, expected_revision=current.revision)
        self._audit("project-workspace-confirmed", row)
        return {"created": False, "workspace": self._public(row, actor)}

    def _project(self, value: str) -> str:
        slug = str(value or "").removeprefix("project://").strip()
        if not slug or not self.project_exists(slug):
            raise KeyError(value)
        return slug

    def _authorize_project(self, value: str) -> str:
        slug = self._project(value)
        actor = self.actor()
        if not actor.founder and slug not in actor.allowed_projects:
            raise KeyError(value)
        return slug

    def _founder(self) -> ProjectWorkspaceActor:
        actor = self.actor()
        if not actor.founder:
            raise PermissionError("Project workspace changes require founder scope")
        return actor

    @staticmethod
    def _check_revision(current: ProjectWorkspace | None,
                        expected_revision: int | None) -> None:
        if current is None and expected_revision is not None:
            raise RuntimeError("Project workspace revision conflict")
        if current is not None and current.revision != expected_revision:
            raise RuntimeError("Project workspace revision conflict")

    @staticmethod
    def _public(row: ProjectWorkspace, actor: ProjectWorkspaceActor) -> dict:
        value = row.model_dump(mode="json")
        if not actor.founder:
            value.pop("workspace", None)
            value.pop("root_fingerprint", None)
        return value

    def _audit(self, action: str, row: ProjectWorkspace) -> None:
        if self.audit is not None:
            self.audit({"action": action, "target_ref": f"project://{row.project}",
                        "revision": row.revision, "timestamp": self.clock(),
                        "actor": self.actor().principal_id})


__all__ = ["ProjectWorkspaceActor", "ProjectWorkspaceApplication", "ProjectWorkspaceRepository"]
