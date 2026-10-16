"""Operator CLI for the reviewed tenant-access-v2 cutover."""

from __future__ import annotations

import argparse
import json
import sqlite3

from oc_app.bootstrap.authorization_cutover import execute_authorization_cutover
from storage import StorageError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "plan", "apply"))
    parser.add_argument("--database", help="explicit target; otherwise require OC_STORAGE_ROOT")
    parser.add_argument("--tenant-id", default="oc")
    parser.add_argument("--approved-digest")
    args = parser.parse_args(argv)
    try:
        result = execute_authorization_cutover(
            args.action,
            database=args.database,
            tenant_id=args.tenant_id,
            approved_digest=args.approved_digest,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if result.get("status") != "blocked" else 2
    except (StorageError, sqlite3.Error, OSError, ValueError, RuntimeError) as error:
        print(json.dumps({"status": "blocked", "error": str(error)}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
