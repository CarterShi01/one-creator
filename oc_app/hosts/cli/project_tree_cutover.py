"""Plan, apply, verify, or inspect the reviewed Project Tree cutover."""

from __future__ import annotations

import argparse
import json
import sqlite3

from oc_app.bootstrap.project_tree_cutover import build_project_tree_cutover
from oc_app.bootstrap.storage import storage_runtime
from storage import StorageError


def execute(
    action: str, *, database: str | None, tenant_id: str,
    approved_digest: str | None = None,
) -> dict:
    if action not in {"status", "plan", "apply", "verify"}:
        raise ValueError("unsupported Project Tree cutover action")
    runtime = storage_runtime(database)
    runtime.check()
    cutover = build_project_tree_cutover(runtime.relational, tenant_id=tenant_id)
    if action == "status":
        result = cutover.status()
        return {
            **result,
            "authorization": cutover.authorization.cutover_status(),
        }

    # The same content provider the service ships (Personal: local only).
    from storage.api import content_store_from_env
    content = content_store_from_env()
    content.require_ready()
    cutover = build_project_tree_cutover(
        runtime.relational, content=content, tenant_id=tenant_id,
    )
    plan = cutover.plan()
    if action == "plan":
        return {
            **plan.receipt(),
            "status": "blocked" if plan.blockers else "planned",
        }
    if action == "apply":
        if not approved_digest:
            raise ValueError("apply requires --approved-digest from the reviewed plan")
        return cutover.apply(plan, approved_digest=approved_digest)
    return cutover.verify(plan)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "plan", "apply", "verify"))
    parser.add_argument("--database", help="explicit target; otherwise require OC_STORAGE_ROOT")
    parser.add_argument("--tenant-id", default="oc")
    parser.add_argument("--approved-digest")
    args = parser.parse_args(argv)
    try:
        result = execute(
            args.action, database=args.database, tenant_id=args.tenant_id,
            approved_digest=args.approved_digest,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if result.get("status") != "blocked" else 2
    except (StorageError, sqlite3.Error, OSError, ValueError, RuntimeError) as error:
        print(json.dumps({"status": "blocked", "error": str(error)}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
