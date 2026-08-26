#!/usr/bin/env python3
"""Print the declared Storage inventory, optionally expanding one scope."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.api import StorageCatalog  # noqa: E402
from storage.model import Scope, StorageLocationError  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", help="override root for this read-only rendering")
    parser.add_argument("--principal")
    parser.add_argument("--project")
    parser.add_argument("--goal")
    parser.add_argument("--unit")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    catalog = StorageCatalog(storage_root=args.root)
    rows = []
    for declared in catalog.inventory():
        row = dict(declared)
        scope = Scope(row["scope"])
        can_expand = (
            scope in (Scope.PLATFORM, Scope.GLOBAL, Scope.PROVIDER)
            or (scope == Scope.PRINCIPAL and args.principal)
            or (scope == Scope.PROJECT and args.project)
            or (scope == Scope.GOAL and args.goal)
            or (scope == Scope.WORKITEM and args.project and args.unit)
        )
        if can_expand:
            purpose = "provider" if scope == Scope.PROVIDER else (
                "recovery" if not row["custody"]["normal_read"] else "admin")
            try:
                found = catalog.location(row["id"], principal=args.principal,
                                         project=args.project, goal=args.goal, unit=args.unit,
                                         purpose=purpose)
                row["resolved_path"] = str(found.path)
            except StorageLocationError as exc:
                row["resolution_error"] = str(exc)
        rows.append(row)
    if args.json:
        print(json.dumps({"layout_version": catalog.layout_version, "stores": rows},
                         ensure_ascii=False, indent=2, sort_keys=True))
    else:
        for row in rows:
            location = row.get("resolved_path", row["path"])
            backend = "%s/%s" % (row["backend"]["kind"], row["backend"]["format"])
            print("%-28s %-10s %-28s %s" % (
                row["id"], row["scope"], backend, location))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
