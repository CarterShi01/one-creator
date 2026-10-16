"""Compose the tenant-access-v2 authority cutover over module adapters.

This operator command is deliberately separate from service startup.  It reads
the activated Account and Project authorities, emits a deterministic plan, and
writes only when the exact combined digest is supplied back with ``--apply``.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.account.adapters import users as account_users
from oc_app.modules.account.adapters.sql_store import AccountStore, bind
from oc_app.modules.authorization.adapters import (
    LegacyAccountImporter,
    LegacyProjectMembershipImporter,
    SqlAuthorizationRepository,
)
from oc_app.modules.project.adapters import ObjectDbProjectRepository


def _canonical(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    )


def _snapshot_time(accounts: list[dict], projects: list[dict]) -> str:
    """Choose a stable source-derived timestamp so plan/apply can be separate."""
    candidates = [
        str(value)
        for row in (*accounts, *projects)
        for key in ("created_at", "updated_at", "activated_at")
        if (value := row.get(key))
    ]
    return max(candidates, default="1970-01-01T00:00:00Z")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _sources(runtime) -> tuple[list[dict], list[dict]]:
    account_store = AccountStore(factory=runtime.relational)
    with bind(account_store):
        accounts = account_users.list_users()["users"]
    projects = [
        row.model_dump(mode="json")
        for row in ObjectDbProjectRepository(factory=runtime.relational).projects()
    ]
    return accounts, projects


def build_plan(runtime, tenant_id: str) -> tuple[dict, object, object]:
    accounts, projects = _sources(runtime)
    repository = SqlAuthorizationRepository(factory=runtime.relational)
    source_time = _snapshot_time(accounts, projects)
    account_plan = LegacyAccountImporter(repository).plan(
        tenant_id=tenant_id, accounts=accounts, now=source_time,
    )
    project_plan = LegacyProjectMembershipImporter(repository).plan(
        tenant_id=tenant_id, accounts=accounts, projects=projects, now=source_time,
    )
    digest = hashlib.sha256(_canonical({
        "format": "tenant-access-v2-cutover/1",
        "tenant_id": tenant_id,
        "account_digest": account_plan.source_digest,
        "project_digest": project_plan.source_digest,
        "snapshot_time": source_time,
    }).encode()).hexdigest()
    report = {
        "status": "blocked" if project_plan.blockers else "planned",
        "format": "tenant-access-v2-cutover/1",
        "tenant_id": tenant_id,
        "approved_digest": digest,
        "snapshot_time": source_time,
        "account": {
            "source_digest": account_plan.source_digest,
            "counts": account_plan.counts,
        },
        "project": {
            "source_digest": project_plan.source_digest,
            "counts": project_plan.counts,
            "unknown_declared_members": [list(row) for row in project_plan.unknown_declared_members],
            "blockers": list(project_plan.blockers),
        },
    }
    return report, account_plan, project_plan


def execute_authorization_cutover(
    action: str,
    *,
    database: str | None,
    tenant_id: str,
    approved_digest: str | None = None,
) -> dict:
    """Return a deterministic report; the Host owns parsing and rendering."""

    if action not in {"status", "plan", "apply"}:
        raise ValueError("unsupported cutover action")
    runtime = storage_runtime(database)
    runtime.check()
    repository = SqlAuthorizationRepository(factory=runtime.relational)
    if action == "status":
        return repository.cutover_status()
    result, account_plan, project_plan = build_plan(runtime, tenant_id)
    if action != "apply":
        return result
    if project_plan.blockers:
        raise ValueError("cutover plan has blockers")
    if not approved_digest or approved_digest != result["approved_digest"]:
        raise ValueError("apply requires the exact approved plan digest")
    applied_at = _now()
    account_receipt = LegacyAccountImporter(repository).apply(
        account_plan,
        approved_digest=account_plan.source_digest,
        activated_at=applied_at,
    )
    project_receipt = LegacyProjectMembershipImporter(repository).apply(
        project_plan,
        approved_digest=project_plan.source_digest,
        applied_at=applied_at,
    )
    return {
        **result,
        "status": "active",
        "applied_at": applied_at,
        "receipts": {"account": account_receipt, "project": project_receipt},
        "authority": repository.cutover_status(),
    }


__all__ = ["build_plan", "execute_authorization_cutover"]
