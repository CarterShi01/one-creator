"""Deterministic shared-team Project membership backfill."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json

from ..application.service import membership_id
from ..domain.model import ResourceScope, ScopeMembership
from .sql_repository import SqlAuthorizationRepository


def _canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True, slots=True)
class LegacyProjectImportPlan:
    tenant_id: str
    source_digest: str
    scopes: tuple[ResourceScope, ...]
    memberships: tuple[ScopeMembership, ...]
    unknown_declared_members: tuple[tuple[str, str], ...]
    blockers: tuple[str, ...]

    @property
    def counts(self) -> dict[str, int]:
        return {"scopes": len(self.scopes), "memberships": len(self.memberships)}


class LegacyProjectMembershipImporter:
    IMPORT_ID = "shared-team-project-memberships-v2"

    def __init__(self, repository: SqlAuthorizationRepository):
        self.repository = repository

    def plan(self, *, tenant_id: str, accounts: list[dict], projects: list[dict],
             now: str) -> LegacyProjectImportPlan:
        account_by_id = {str(row.get("id") or ""): row for row in accounts}
        active = tuple(sorted(
            principal_id for principal_id, row in account_by_id.items()
            if row.get("status") == "active"
        ))
        active_owners = frozenset(
            principal_id for principal_id, row in account_by_id.items()
            if row.get("status") == "active" and row.get("role") == "owner"
        )
        if not active:
            raise ValueError("project membership import requires active Accounts")
        selected = sorted(projects, key=lambda row: str(row.get("slug") or ""))
        if len({str(row.get("slug") or "") for row in selected}) != len(selected):
            raise ValueError("project membership import contains duplicate slugs")
        scopes: list[ResourceScope] = []
        memberships: list[ScopeMembership] = []
        unknown: list[tuple[str, str]] = []
        blockers: list[str] = []
        source_projects: list[dict] = []
        for project in selected:
            slug = str(project.get("slug") or "")
            owner_id = str(project.get("owner_ref") or "").removeprefix("principal://")
            declared = tuple(sorted(set(str(item) for item in project.get("members") or ())))
            source_projects.append({
                "slug": slug, "status": project.get("status"),
                "owner_ref": project.get("owner_ref"), "members": declared,
            })
            for principal_id in declared:
                row = account_by_id.get(principal_id)
                if row is None or row.get("status") != "active":
                    unknown.append((slug, principal_id))
            # ``principal://founder`` was the pre-Account role identity.  It is
            # not a missing person: every active Account owner succeeds that
            # role.  Any other unknown owner remains an explicit blocker.
            owner_ids = active_owners if owner_id == "founder" else frozenset({owner_id})
            if not owner_ids or not owner_ids <= set(active):
                blockers.append(f"project_owner_not_active:{slug}:{owner_id}")
            scope = ResourceScope.project(tenant_id, slug, now=now)
            scopes.append(scope)
            for principal_id in active:
                memberships.append(ScopeMembership(
                    membership_id(tenant_id, scope.scope_ref, principal_id),
                    tenant_id,
                    "project",
                    scope.scope_ref,
                    principal_id,
                    "owner" if principal_id in owner_ids else "editor",
                    "active",
                    1,
                    now,
                    now,
                ))
        source_digest = hashlib.sha256(_canonical({
            "format": "tenant-access-v2-project-import/2",
            "tenant_id": tenant_id,
            "active_accounts": active,
            "projects": source_projects,
        }).encode()).hexdigest()
        return LegacyProjectImportPlan(
            tenant_id,
            source_digest,
            tuple(scopes),
            tuple(memberships),
            tuple(sorted(unknown)),
            tuple(sorted(blockers)),
        )

    def apply(self, plan: LegacyProjectImportPlan, *, approved_digest: str,
              applied_at: str) -> dict:
        if plan.source_digest != approved_digest:
            raise ValueError("project membership import requires approved source digest")
        if plan.blockers:
            raise ValueError("project membership import has blockers")
        return self.repository.import_project_memberships(
            import_id=f"{self.IMPORT_ID}:{plan.tenant_id}",
            tenant_id=plan.tenant_id,
            source_digest=plan.source_digest,
            scopes=plan.scopes,
            memberships=plan.memberships,
            applied_at=applied_at,
        )


__all__ = ["LegacyProjectImportPlan", "LegacyProjectMembershipImporter"]
