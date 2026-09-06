"""Authorized Project execution-workspace use cases."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from oc_app.platform.invocation.permissions import require_permission

from ..domain.workspace import ProjectWorkspace, WorkspaceInstance, workspace_ref


class ProjectWorkspaceRepository(Protocol):
    def workspace(self, project: str) -> ProjectWorkspace | None: ...
    def workspaces(self) -> list[ProjectWorkspace]: ...
    def put(self, value: ProjectWorkspace, *, expected_revision: int | None) -> bool: ...
    def instance(self, ref: str) -> WorkspaceInstance | None: ...
    def instance_for_root(self, machine_ref: str, root_fingerprint: str) -> WorkspaceInstance | None: ...
    def instances(self, *, machine_ref: str | None = None, project: str | None = None,
                  after: str | None = None, limit: int = 50) -> list[WorkspaceInstance]: ...
    def put_instance(self, value: WorkspaceInstance, *, expected_revision: int | None) -> bool: ...


@dataclass(frozen=True, slots=True)
class ProjectWorkspaceActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()
    permissions: frozenset[str] = frozenset()


@dataclass(slots=True)
class ProjectWorkspaceApplication:
    repository: ProjectWorkspaceRepository
    actor: Callable[[], ProjectWorkspaceActor]
    project_exists: Callable[[str], bool]
    machine_exists: Callable[[str], bool]
    clock: Callable[[], str]
    binding_evidence: Callable[..., bool] | None = None
    runtime_machine_for_host: Callable[[str, str], str | None] | None = None
    audit: Callable[[dict], object] | None = None

    def list_workspaces(self) -> dict:
        actor = self.actor()
        rows = self.repository.workspaces()
        return {"count": len(rows),
                "workspaces": [self._public(row, actor) for row in rows]}

    def list_workspace_instances(self, *, machine_ref: str | None = None,
                                 project: str | None = None,
                                 cursor: str | None = None,
                                 limit: int = 50) -> dict:
        actor = self.actor()
        size = max(1, min(int(limit), 100))
        rows = self.repository.instances(
            machine_ref=str(machine_ref).strip() if machine_ref else None,
            project=self._project(project) if project else None,
            after=str(cursor).strip() if cursor else None,
            limit=size + 1,
        )
        page = rows[:size]
        return {
            "count": len(page),
            "workspaces": [self._public_instance(row, actor) for row in page],
            "next_cursor": page[-1].workspace_ref if len(rows) > size else None,
        }

    def observe_workspace(self, *, machine_ref: str, workspace: str,
                          root_fingerprint: str, project: str | None = None,
                          observed_by: str = "oc-agent",
                          provider_host_ref: str | None = None) -> dict:
        """Record the current explicit ``oc agent`` root without selecting it.

        A client-device may observe its own path.  Project association becomes
        trusted only when the existing Project Binding receipt proves the same
        Machine and root; this operation never changes the Project's selected
        automation workspace.
        """
        actor = self._infrastructure_manager()
        machine = str(machine_ref).strip()
        host_ref = str(provider_host_ref or "").strip()
        if host_ref:
            if self.runtime_machine_for_host is None:
                raise KeyError(host_ref)
            resolved = self.runtime_machine_for_host(actor.principal_id, host_ref)
            if resolved is None:
                raise KeyError(host_ref)
            machine = resolved
        if not self.machine_exists(machine):
            raise KeyError(machine)
        # The local anchor is a hint until an applied Project Binding receipt
        # proves this exact Machine/root pair.  A stale local anchor must not
        # make the explicitly opened development scene disappear.
        candidate = str(project or "").removeprefix("project://").strip()
        slug = candidate if candidate and self.project_exists(candidate) else None
        stamp = self.clock()
        fingerprint = str(root_fingerprint).strip()
        normalized = ProjectWorkspace(
            project=slug or "unbound", machine_ref=machine, workspace=workspace,
            created_by=actor.principal_id, updated_by=actor.principal_id,
            created_at=stamp, updated_at=stamp,
        ).workspace
        ref = workspace_ref(machine, normalized)
        current = self.repository.instance(ref)
        if fingerprint != hashlib.sha256(normalized.encode("utf-8")).hexdigest():
            raise ValueError("workspace root fingerprint does not match its path")
        bound = bool(
            slug and self.binding_evidence and self.binding_evidence(
                project_ref=f"project://{slug}", machine_ref=machine,
                root_fingerprint=fingerprint,
            )
        )
        row = WorkspaceInstance(
            workspace_ref=ref, machine_ref=machine, workspace=normalized,
            project=slug, root_fingerprint=fingerprint,
            verification="bound" if bound else "observed",
            observed_by=str(observed_by),
            revision=1 if current is None else current.revision + 1,
            first_seen_at=stamp if current is None else current.first_seen_at,
            last_seen_at=stamp,
        )
        created = self.repository.put_instance(
            row, expected_revision=current.revision if current else None,
        )
        self._audit_instance("workspace-observed", row, actor.principal_id)
        return {"created": created, "workspace": self._public_instance(row, actor)}

    def get_workspace(self, project: str) -> dict:
        slug = self._authorize_project(project)
        row = self.repository.workspace(slug)
        return {"project": slug, "configured": row is not None,
                "workspace": self._public(row, self.actor()) if row else None}

    def workspace_for_root(self, machine_ref: str,
                           root_fingerprint: str) -> dict | None:
        row = self.repository.instance_for_root(machine_ref, root_fingerprint)
        return self._public_instance(row, self.actor()) if row else None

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
        actor = self._infrastructure_manager()
        slug = self._project(project)
        machine = str(machine_ref).strip()
        if not self.machine_exists(machine):
            raise KeyError(machine)
        current = self.repository.workspace(slug)
        self._check_revision(current, expected_revision)
        stamp = self.clock()
        row = ProjectWorkspace(
            project=slug, machine_ref=machine, workspace_ref=workspace_ref(machine, workspace),
            workspace=workspace,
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

    def select_workspace(self, *, project: str, workspace_ref: str,
                         expected_revision: int | None = None) -> dict:
        """Choose one already bound instance as the Project automation target."""
        actor = self._infrastructure_manager()
        slug = self._project(project)
        instance = self.repository.instance(str(workspace_ref).strip())
        if instance is None:
            raise KeyError(workspace_ref)
        if instance.project != slug or instance.verification != "bound":
            raise PermissionError(
                "the selected workspace must have an applied binding for this Project"
            )
        current = self.repository.workspace(slug)
        self._check_revision(current, expected_revision)
        stamp = self.clock()
        row = ProjectWorkspace(
            project=slug, workspace_ref=instance.workspace_ref,
            machine_ref=instance.machine_ref, workspace=instance.workspace,
            verification="confirmed", root_fingerprint=instance.root_fingerprint,
            revision=1 if current is None else current.revision + 1,
            created_by=actor.principal_id if current is None else current.created_by,
            updated_by=actor.principal_id,
            created_at=stamp if current is None else current.created_at,
            updated_at=stamp,
        )
        created = self.repository.put(
            row, expected_revision=current.revision if current else None,
        )
        self._audit("project-workspace-selected", row)
        return {"created": created, "workspace": self._public(row, actor)}

    def confirm_workspace(self, *, project: str, expected_revision: int,
                          root_fingerprint: str) -> dict:
        actor = self._infrastructure_manager()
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
            "workspace_ref": current.workspace_ref or workspace_ref(
                current.machine_ref, current.workspace,
            ),
            "verification": "confirmed",
            "root_fingerprint": fingerprint,
            "revision": current.revision + 1,
            "updated_by": actor.principal_id,
            "updated_at": self.clock(),
        })
        self.repository.put(row, expected_revision=current.revision)
        instance = self.repository.instance(row.workspace_ref or "")
        if instance is None:
            updated_instance = WorkspaceInstance(
                workspace_ref=row.workspace_ref or workspace_ref(
                    row.machine_ref, row.workspace,
                ),
                machine_ref=row.machine_ref, workspace=row.workspace,
                project=slug, root_fingerprint=fingerprint,
                verification="bound", observed_by="project-binding",
                revision=1, first_seen_at=self.clock(), last_seen_at=self.clock(),
            )
            self.repository.put_instance(updated_instance, expected_revision=None)
        else:
            updated_instance = WorkspaceInstance.model_validate({
                **instance.model_dump(mode="json"),
                "project": slug,
                "verification": "bound",
                "observed_by": "project-binding",
                "revision": instance.revision + 1,
                "last_seen_at": self.clock(),
            })
            self.repository.put_instance(updated_instance, expected_revision=instance.revision)
        self._audit("project-workspace-confirmed", row)
        return {"created": False, "workspace": self._public(row, actor)}

    def _project(self, value: str) -> str:
        slug = str(value or "").removeprefix("project://").strip()
        if not slug or not self.project_exists(slug):
            raise KeyError(value)
        return slug

    def _authorize_project(self, value: str) -> str:
        return self._project(value)

    def _infrastructure_manager(self) -> ProjectWorkspaceActor:
        actor = self.actor()
        require_permission(actor.permissions, "runtime.infrastructure")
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
        return value

    @staticmethod
    def _public_instance(row: WorkspaceInstance, actor: ProjectWorkspaceActor) -> dict:
        # Human operators may inspect paths; provider/session projections only
        # exchange workspace_ref and never copy an absolute path.
        return row.model_dump(mode="json")

    def _audit(self, action: str, row: ProjectWorkspace) -> None:
        if self.audit is not None:
            self.audit({"action": action, "target_ref": f"project://{row.project}",
                        "revision": row.revision, "timestamp": self.clock(),
                        "actor": self.actor().principal_id})

    def _audit_instance(self, action: str, row: WorkspaceInstance, actor: str) -> None:
        if self.audit is not None:
            self.audit({"action": action, "target_ref": row.workspace_ref,
                        "revision": row.revision, "timestamp": self.clock(),
                        "actor": actor})


__all__ = ["ProjectWorkspaceActor", "ProjectWorkspaceApplication", "ProjectWorkspaceRepository"]
