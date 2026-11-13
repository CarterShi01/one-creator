"""Authorized Project execution-workspace use cases."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

from oc_app.platform.invocation.permissions import require_permission
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher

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
    binding_evidence: Callable[..., object] | None = None
    revoke_binding_evidence: Callable[..., int] | None = None
    runtime_machine_owned: Callable[[str, str], bool] | None = None
    access_authorize: Callable[[str, str], None] | None = None
    audit: Callable[[dict], object] | None = None
    workspace_stale_after_seconds: int = 30 * 24 * 60 * 60
    changes: ChangePublisher | None = None

    def _changed(self, project: str | None, principal: str) -> None:
        if project:
            emit_change(self.changes, "project", f"project://{project}")
        else:
            emit_change(self.changes, "work", f"principal://{principal}")

    def list_workspaces(self) -> dict:
        actor = self.actor()
        allowed = set(actor.allowed_projects)
        rows = [row for row in self.repository.workspaces() if row.project in allowed]
        return {"count": len(rows),
                "workspaces": [self._public(row, actor) for row in rows]}

    def list_workspace_instances(self, *, machine_ref: str | None = None,
                                 project: str | None = None,
                                 cursor: str | None = None,
                                 limit: int = 50) -> dict:
        actor = self.actor()
        size = max(1, min(int(limit), 100))
        selected_project = self._authorize_project(project, "read") if project else None
        rows = self.repository.instances(
            machine_ref=str(machine_ref).strip() if machine_ref else None,
            project=selected_project,
            after=str(cursor).strip() if cursor else None,
            limit=size + 1,
        )
        allowed = set(actor.allowed_projects)
        visible = [
            row for row in rows
            if (row.project in allowed if row.project else self._machine_owned(actor, row.machine_ref))
        ]
        page = visible[:size]
        return {
            "count": len(page),
            "workspaces": [self._public_instance(row, actor) for row in page],
            "next_cursor": page[-1].workspace_ref if len(visible) > size else None,
        }

    def observe_workspace(self, *, machine_ref: str, workspace: str,
                          root_fingerprint: str, project: str | None = None,
                          observed_by: str = "oc-agent",
                          provider_host_ref: str | None = None) -> dict:
        """Record a development root this Client Machine reported.

        A client-device may observe its own path.  Project association becomes
        trusted only when the existing Project Binding receipt proves the same
        Machine and root.  The first active bound root becomes the Project's
        fixed execution route; later observations never switch that route.
        ``provider_host_ref`` is accepted from older Clients and ignored: the
        Workspace always belongs to the reporting Client Machine.
        """
        actor = self._infrastructure_manager()
        machine = str(machine_ref).strip()
        if not self.machine_exists(machine):
            raise KeyError(machine)
        # The local anchor is a hint until an applied Project Binding receipt
        # proves this exact Machine/root pair.  A stale local anchor must not
        # make the explicitly opened development scene disappear.
        candidate = str(project or "").removeprefix("project://").strip()
        slug = self._authorize_project(candidate, "update") if candidate else None
        if not self._machine_owned(actor, machine):
            raise PermissionError("Workspace Machine is not owned by the current principal")
        stamp = self.clock()
        fingerprint = str(root_fingerprint).strip()
        normalized = ProjectWorkspace(
            project=slug or "unbound", machine_ref=machine, workspace=workspace,
            created_by=actor.principal_id, updated_by=actor.principal_id,
            created_at=stamp, updated_at=stamp,
        ).workspace
        ref = workspace_ref(machine, normalized)
        current = self.repository.instance(ref)
        if slug is None and current and current.project and self.project_exists(current.project):
            # A missing or malformed local anchor must not erase the durable
            # server-side association for an already known Machine/root.
            slug = current.project
        if fingerprint != hashlib.sha256(normalized.encode("utf-8")).hexdigest():
            raise ValueError("workspace root fingerprint does not match its path")
        evidence = self._binding_evidence(
            project_ref=f"project://{slug}" if slug else "",
            machine_ref=machine, root_fingerprint=fingerprint,
        ) if slug else None
        bound = evidence is not None
        reactivated = bool(
            current and current.lifecycle_state == "revoked"
            and self._evidence_postdates(evidence, current.revoked_at)
        )
        lifecycle_state = (
            "active" if current is None or current.lifecycle_state == "active" or reactivated
            else "revoked"
        )
        row = WorkspaceInstance(
            workspace_ref=ref, machine_ref=machine, workspace=normalized,
            project=slug, root_fingerprint=fingerprint,
            verification="bound" if bound else "observed",
            lifecycle_state=lifecycle_state,
            observed_by=str(observed_by),
            revision=1 if current is None else current.revision + 1,
            first_seen_at=stamp if current is None else current.first_seen_at,
            last_seen_at=stamp,
            revoked_at=None if lifecycle_state == "active" else current.revoked_at,
            revoked_by=None if lifecycle_state == "active" else current.revoked_by,
            revocation_reason=(None if lifecycle_state == "active"
                               else current.revocation_reason),
        )
        created = self.repository.put_instance(
            row, expected_revision=current.revision if current else None,
        )
        self._changed(slug, actor.principal_id)
        self._audit_instance("workspace-observed", row, actor.principal_id)
        route = None
        current_route = self.repository.workspace(slug) if slug else None
        if slug and bound and lifecycle_state == "active" and current_route is None:
            route = self.select_workspace(
                project=slug, workspace_ref=row.workspace_ref,
                expected_revision=None,
            )["workspace"]
        return {
            "created": created,
            "workspace": self._public_instance(row, actor),
            "project_workspace": route,
            "route": self._route_report(slug, row, current_route, route, actor),
        }

    def _route_report(self, slug: str | None, row: WorkspaceInstance,
                      current: ProjectWorkspace | None, selected: dict | None,
                      actor: ProjectWorkspaceActor) -> dict | None:
        """Say where Project automation now runs, without switching it.

        A later binding never silently replaces the route.  When the existing
        route can no longer run anything (stale, revoked, unbound), the report
        names it and proposes this bound root, so the Agent can ask the human.
        """
        if not slug:
            return None
        if selected is not None:
            return {"state": "selected", "workspace_ref": row.workspace_ref}
        if current is None:
            return {"state": "none", "workspace_ref": None}
        if current.workspace_ref == row.workspace_ref:
            return {"state": "this-workspace", "workspace_ref": row.workspace_ref}
        instance = self.repository.instance(current.workspace_ref)
        public = self._public_instance(instance, actor) if instance else None
        eligible = bool(
            current.lifecycle_state == "active" and public and public["eligible"]
        )
        report: dict = {
            "state": "other-workspace", "workspace_ref": current.workspace_ref,
            "eligible": eligible,
            "availability": public["availability"] if public else "unknown",
            "revision": current.revision,
        }
        this = self._public_instance(row, actor)
        if not eligible and this["eligible"]:
            report["proposal"] = {
                "tool": "project/select-project-workspace",
                "arguments": {"project": slug, "workspace_ref": row.workspace_ref,
                              "expected_revision": current.revision},
                "reason": "the current automation route cannot run; ask before switching",
            }
        return report

    def get_workspace(self, project: str) -> dict:
        slug = self._authorize_project(project, "read")
        row = self.repository.workspace(slug)
        return {"project": slug, "configured": row is not None,
                "workspace": self._public(row, self.actor()) if row else None}

    def workspace_for_root(self, machine_ref: str,
                           root_fingerprint: str) -> dict | None:
        row = self.repository.instance_for_root(machine_ref, root_fingerprint)
        if row is None:
            return None
        actor = self.actor()
        if row.project:
            if row.project not in set(actor.allowed_projects):
                return None
            if self.access_authorize is not None:
                self.access_authorize(row.project, "read")
        elif not self._machine_owned(actor, row.machine_ref):
            return None
        return self._public_instance(row, actor)

    def resolve_confirmed(self, project: str) -> ProjectWorkspace:
        slug = self._authorize_project(project, "read")
        row = self.repository.workspace(slug)
        if row is None:
            raise RuntimeError(f"Project {slug!r} has no execution workspace")
        if row.verification != "confirmed":
            raise RuntimeError(f"Project {slug!r} execution workspace is not confirmed")
        if row.lifecycle_state != "active":
            raise RuntimeError(f"Project {slug!r} execution workspace is retired")
        instance = self.repository.instance(row.workspace_ref or "")
        if instance is None or not self._public_instance(instance, self.actor())["eligible"]:
            raise RuntimeError(
                f"Project {slug!r} execution workspace is not currently available"
            )
        return row

    def set_workspace(self, *, project: str, machine_ref: str, workspace: str,
                      expected_revision: int | None = None) -> dict:
        actor = self._infrastructure_manager()
        slug = self._authorize_project(project, "administer")
        machine = str(machine_ref).strip()
        if not self.machine_exists(machine):
            raise KeyError(machine)
        if not self._machine_owned(actor, machine):
            raise PermissionError("Workspace Machine is not owned by the current principal")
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
        self._changed(slug, actor.principal_id)
        self._audit("project-workspace-created" if created else "project-workspace-moved", row)
        return {"created": created, "workspace": self._public(row, actor)}

    def select_workspace(self, *, project: str, workspace_ref: str,
                         expected_revision: int | None = None) -> dict:
        """Choose one already bound instance as the Project automation target."""
        actor = self._infrastructure_manager()
        slug = self._authorize_project(project, "administer")
        instance = self.repository.instance(str(workspace_ref).strip())
        if instance is None:
            raise KeyError(workspace_ref)
        if not self._machine_owned(actor, instance.machine_ref):
            raise PermissionError("Workspace Machine is not owned by the current principal")
        if (instance.project != slug or instance.verification != "bound"
                or not self._public_instance(instance, actor)["eligible"]):
            raise PermissionError(
                "the selected workspace must have an active, available binding for this Project"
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
        self._changed(slug, actor.principal_id)
        self._audit("project-workspace-selected", row)
        return {"created": created, "workspace": self._public(row, actor)}

    def confirm_workspace(self, *, project: str, expected_revision: int,
                          root_fingerprint: str) -> dict:
        actor = self._infrastructure_manager()
        slug = self._authorize_project(project, "administer")
        current = self.repository.workspace(slug)
        if current is None:
            raise KeyError(slug)
        if not self._machine_owned(actor, current.machine_ref):
            raise PermissionError("Workspace Machine is not owned by the current principal")
        self._check_revision(current, expected_revision)
        fingerprint = str(root_fingerprint).strip()
        evidence = self._binding_evidence(
            project_ref=f"project://{slug}", machine_ref=current.machine_ref,
            root_fingerprint=fingerprint,
        )
        if evidence is None:
            raise PermissionError(
                "Project workspace confirmation requires an applied binding receipt "
                "for the same Project, Machine and root fingerprint"
            )
        instance = self.repository.instance(current.workspace_ref or "")
        revocation_boundary = (
            instance.revoked_at if instance and instance.lifecycle_state == "revoked"
            else current.retired_at if current.lifecycle_state == "retired" else None
        )
        if revocation_boundary and not self._evidence_postdates(
            evidence, revocation_boundary,
        ):
            raise PermissionError(
                "Project workspace reactivation requires a newer binding receipt"
            )
        row = ProjectWorkspace.model_validate({
            **current.model_dump(mode="json"),
            "workspace_ref": current.workspace_ref or workspace_ref(
                current.machine_ref, current.workspace,
            ),
            "verification": "confirmed",
            "lifecycle_state": "active",
            "root_fingerprint": fingerprint,
            "revision": current.revision + 1,
            "updated_by": actor.principal_id,
            "updated_at": self.clock(),
            "retired_at": None, "retired_by": None, "retirement_reason": None,
        })
        self.repository.put(row, expected_revision=current.revision)
        self._changed(slug, actor.principal_id)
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
                "lifecycle_state": "active",
                "observed_by": "project-binding",
                "revision": instance.revision + 1,
                "last_seen_at": self.clock(),
                "revoked_at": None, "revoked_by": None, "revocation_reason": None,
            })
            self.repository.put_instance(updated_instance, expected_revision=instance.revision)
        self._audit("project-workspace-confirmed", row)
        return {"created": False, "workspace": self._public(row, actor)}

    def revoke_workspace(self, *, project: str, workspace_ref: str,
                         expected_revision: int, reason: str) -> dict:
        """Revoke one Project/root identity and retire it from future routing.

        Historical Sessions keep their immutable Workspace refs.  Revocation
        only removes admission for new work and preserves both receipt and
        Workspace documents as audit evidence.
        """
        actor = self._infrastructure_manager()
        slug = self._authorize_project(project, "administer")
        ref = str(workspace_ref or "").strip()
        current = self.repository.instance(ref)
        if current is None:
            raise KeyError(ref)
        if not self._machine_owned(actor, current.machine_ref):
            raise PermissionError("Workspace Machine is not owned by the current principal")
        if current.project != slug:
            raise PermissionError("Workspace does not belong to this Project")
        if current.revision != int(expected_revision):
            raise RuntimeError("workspace instance revision conflict")
        if current.lifecycle_state == "revoked":
            return {"changed": False, "workspace": self._public_instance(current, actor),
                    "retired_project_workspace": False, "revoked_receipts": 0}
        explanation = str(reason or "").strip()
        if not explanation:
            raise ValueError("workspace revocation reason is required")
        if self.revoke_binding_evidence is None:
            raise RuntimeError("Project Binding revocation is unavailable")
        stamp = self.clock()
        evidence = self._binding_evidence(
            project_ref=f"project://{slug}", machine_ref=current.machine_ref,
            root_fingerprint=current.root_fingerprint,
        )
        legacy_confirmed = self._confirmed_route_matches(current)
        if evidence is None and not legacy_confirmed:
            raise RuntimeError("Workspace has no active Project Binding receipt")
        # Make admission fail closed before invalidating the receipt.  If the
        # durable evidence write fails, the revoked instance still cannot be
        # selected or dispatched, and its old receipt cannot reactivate it.
        revoked = WorkspaceInstance.model_validate({
            **current.model_dump(mode="json"),
            "lifecycle_state": "revoked", "revision": current.revision + 1,
            "last_seen_at": stamp, "revoked_at": stamp,
            "revoked_by": actor.principal_id, "revocation_reason": explanation,
        })
        self.repository.put_instance(revoked, expected_revision=current.revision)
        self._changed(slug, actor.principal_id)

        retired_route = False
        route = self.repository.workspace(slug)
        if route is not None and route.workspace_ref == ref and route.lifecycle_state == "active":
            retired = ProjectWorkspace.model_validate({
                **route.model_dump(mode="json"),
                "lifecycle_state": "retired", "revision": route.revision + 1,
                "updated_by": actor.principal_id, "updated_at": stamp,
                "retired_at": stamp, "retired_by": actor.principal_id,
                "retirement_reason": explanation,
            })
            self.repository.put(retired, expected_revision=route.revision)
            self._changed(slug, actor.principal_id)
            self._audit("project-workspace-retired", retired)
            retired_route = True
        revoked_receipts = 0
        if evidence is not None:
            revoked_receipts = self.revoke_binding_evidence(
                project_ref=f"project://{slug}", machine_ref=current.machine_ref,
                root_fingerprint=current.root_fingerprint, revoked_at=stamp,
                revoked_by=actor.principal_id, reason=explanation,
            )
        self._audit_instance("workspace-revoked", revoked, actor.principal_id)
        return {
            "changed": True, "workspace": self._public_instance(revoked, actor),
            "retired_project_workspace": retired_route,
            "revoked_receipts": revoked_receipts,
        }

    def _project(self, value: str) -> str:
        slug = str(value or "").removeprefix("project://").strip()
        if not slug or not self.project_exists(slug):
            raise KeyError(value)
        return slug

    def _authorize_project(self, value: str, action: str = "read") -> str:
        slug = self._project(value)
        if slug not in set(self.actor().allowed_projects):
            raise PermissionError("Workspace is outside the authorized Project scope")
        if self.access_authorize is not None:
            self.access_authorize(slug, action)
        return slug

    def _infrastructure_manager(self) -> ProjectWorkspaceActor:
        actor = self.actor()
        require_permission(actor.permissions, "runtime.infrastructure")
        return actor

    def _machine_owned(self, actor: ProjectWorkspaceActor, machine_ref: str) -> bool:
        return bool(
            self.runtime_machine_owned
            and self.runtime_machine_owned(actor.principal_id, str(machine_ref))
        )

    @staticmethod
    def _check_revision(current: ProjectWorkspace | None,
                        expected_revision: int | None) -> None:
        if current is None and expected_revision is not None:
            raise RuntimeError("Project workspace revision conflict")
        if current is not None and current.revision != expected_revision:
            raise RuntimeError("Project workspace revision conflict")

    def _public(self, row: ProjectWorkspace, actor: ProjectWorkspaceActor) -> dict:
        value = row.model_dump(mode="json")
        if not self._machine_owned(actor, row.machine_ref):
            value["machine_ref"] = None
            value["workspace"] = None
            value["root_fingerprint"] = None
        return value

    def _public_instance(self, row: WorkspaceInstance,
                         actor: ProjectWorkspaceActor) -> dict:
        # Human operators may inspect paths; provider/session projections only
        # exchange workspace_ref and never copy an absolute path.
        value = row.model_dump(mode="json")
        if not self._machine_owned(actor, row.machine_ref):
            value["machine_ref"] = None
            value["workspace"] = None
            value["root_fingerprint"] = None
        verification = (
            "bound" if row.verification == "bound" or self._confirmed_route_matches(row)
            else row.verification
        )
        value["verification"] = verification
        if row.lifecycle_state == "revoked":
            availability = "revoked"
        else:
            try:
                now = self._timestamp(self.clock())
                seen = self._timestamp(row.last_seen_at)
                age = max(0.0, (now - seen).total_seconds())
            except ValueError:
                age = float("inf")
            availability = (
                "available" if age <= self.workspace_stale_after_seconds else "stale"
            )
        value["availability"] = availability
        value["eligible"] = (
            verification == "bound" and row.lifecycle_state == "active"
            and availability == "available"
        )
        return value

    def _confirmed_route_matches(self, row: WorkspaceInstance) -> bool:
        """Honor pre-binding confirmed routes as imported binding evidence.

        Projects that predate receipt-backed binding already have a reviewed,
        durable ProjectWorkspace record.  Only that exact active route is
        grandfathered; new and additional Workspace instances still require a
        Project Binding receipt.
        """
        if not row.project or row.lifecycle_state != "active":
            return False
        route = self.repository.workspace(row.project)
        return bool(
            route is not None
            and route.verification == "confirmed"
            and route.lifecycle_state == "active"
            and route.workspace_ref == row.workspace_ref
            and route.machine_ref == row.machine_ref
            and route.workspace == row.workspace
            and route.root_fingerprint == row.root_fingerprint
        )

    def _binding_evidence(self, **identity: str) -> dict[str, Any] | None:
        if self.binding_evidence is None:
            return None
        evidence = self.binding_evidence(**identity)
        if isinstance(evidence, dict):
            return evidence
        # Boolean providers remain supported for active legacy flows, but do
        # not carry enough temporal proof to resurrect a revoked Workspace.
        return {} if evidence else None

    def _evidence_postdates(self, evidence: dict[str, Any] | None,
                            boundary: str | None) -> bool:
        if evidence is None or not boundary:
            return False
        applied_at = evidence.get("applied_at")
        if not isinstance(applied_at, str) or not applied_at:
            return False
        try:
            return self._timestamp(applied_at) > self._timestamp(boundary)
        except ValueError:
            return False

    @staticmethod
    def _timestamp(value: str) -> datetime:
        parsed = datetime.fromisoformat(
            value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else "")
        )
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed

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
