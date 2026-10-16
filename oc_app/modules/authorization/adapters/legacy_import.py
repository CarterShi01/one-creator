"""Deterministic Account authority import into Authorization.

The adapter accepts public Account projections supplied by composition. It does
not query Account tables or mutate legacy authority fields.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json

from ..application.service import membership_id
from ..domain.model import CapabilityAssignment, ResourceScope, ScopeMembership, Tenant
from .sql_repository import SqlAuthorizationRepository


def _canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True, slots=True)
class LegacyAccountImportPlan:
    source_digest: str
    tenant: Tenant
    scopes: tuple[ResourceScope, ...]
    memberships: tuple[ScopeMembership, ...]
    assignments: tuple[CapabilityAssignment, ...]

    @property
    def counts(self) -> dict[str, int]:
        return {
            "tenants": 1,
            "scopes": len(self.scopes),
            "memberships": len(self.memberships),
            "assignments": len(self.assignments),
        }


class LegacyAccountImporter:
    def __init__(self, repository: SqlAuthorizationRepository):
        self.repository = repository

    def plan(self, *, tenant_id: str, accounts: list[dict], now: str) -> LegacyAccountImportPlan:
        if not accounts:
            raise ValueError("authorization import requires at least one Account")
        selected = sorted(accounts, key=lambda row: str(row.get("id") or ""))
        identifiers = [str(row.get("id") or "") for row in selected]
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("authorization import contains duplicate principals")
        owners = [row for row in selected if row.get("role") == "owner"]
        if not any(row.get("status") == "active" for row in owners):
            raise ValueError("authorization import requires at least one active owner")
        source = [{
            "id": row.get("id"),
            "role": row.get("role"),
            "status": row.get("status"),
            "permission_profile": row.get("permission_profile") or "full-collaborator",
            "permission_overrides": row.get("permission_overrides") or {},
            "permission_revision": row.get("permission_revision") or 1,
        } for row in selected]
        digest = hashlib.sha256(_canonical({
            "format": "tenant-access-v2-account-import/1",
            "tenant_id": tenant_id,
            "accounts": source,
        }).encode()).hexdigest()
        tenant = Tenant(tenant_id, created_at=now, updated_at=now)
        scopes = [ResourceScope.tenant(tenant_id, now=now)]
        memberships: list[ScopeMembership] = []
        assignments: list[CapabilityAssignment] = []
        statuses = {"active": "active", "invited": "pending", "suspended": "suspended"}
        for account in selected:
            principal_id = str(account.get("id") or "")
            status = statuses.get(str(account.get("status") or ""))
            if status is None:
                raise ValueError(f"unsupported_account_status:{account.get('status')}")
            scopes.append(ResourceScope.principal(tenant_id, principal_id, now=now))
            memberships.append(ScopeMembership(
                membership_id(tenant_id, f"tenant://{tenant_id}", principal_id),
                tenant_id,
                "tenant",
                f"tenant://{tenant_id}",
                principal_id,
                "owner" if account.get("role") == "owner" else "member",
                status,
                1,
                now,
                now,
            ))
            assignments.append(CapabilityAssignment(
                tenant_id,
                principal_id,
                str(account.get("permission_profile") or "full-collaborator"),
                tuple(dict(account.get("permission_overrides") or {}).items()),
                int(account.get("permission_revision") or 1),
                now,
                now,
            ))
        return LegacyAccountImportPlan(
            digest,
            tenant,
            tuple(scopes),
            tuple(memberships),
            tuple(assignments),
        )

    def apply(self, plan: LegacyAccountImportPlan, *, approved_digest: str,
              activated_at: str) -> dict:
        if plan.source_digest != approved_digest:
            raise ValueError("authorization import requires approved source digest")
        return self.repository.import_snapshot(
            source_digest=plan.source_digest,
            tenant=plan.tenant,
            scopes=plan.scopes,
            memberships=plan.memberships,
            assignments=plan.assignments,
            activated_at=activated_at,
        )


__all__ = ["LegacyAccountImporter", "LegacyAccountImportPlan"]
