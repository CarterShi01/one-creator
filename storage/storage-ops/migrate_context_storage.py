#!/usr/bin/env python3
"""Offline OC plan/import/verify/activate, with no implicit source discovery.

Plan artifacts contain private paths/hashes. Freeze writers and review backups
before import; old data is retained. Nothing scans or migrates provider homes.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from storage.api import StorageCatalog
from storage import context_cutover as cutover
from storage.files import FileStore, open_file_at
from storage.adapters.filesystem import DirectoryBoundary

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("plan", "import", "verify", "activate"), nargs="?", default="plan")
    parser.add_argument("--storage-root", required=True, type=Path)
    parser.add_argument("--plan", required=True, type=Path, help="protected plan artifact; exclusive create on plan")
    parser.add_argument("--owner", help="reviewed central Desk custody principal")
    parser.add_argument("--legacy-desk", type=Path, help="one explicitly selected historical principal root")
    parser.add_argument("--project-docs", action="append", default=[], metavar="SLUG=ABSOLUTE_DOCS_ROOT")
    parser.add_argument("--fresh", action="store_true")
    parser.add_argument("--allow-nonempty", action="store_true")
    parser.add_argument("--approved-plan-digest")
    parser.add_argument("--writers-frozen", action="store_true")
    args = parser.parse_args()
    catalog = StorageCatalog(storage_root=args.storage_root)
    target = cutover._target(catalog)
    if args.plan == target or target in args.plan.parents:
        raise ValueError("plan artifact must be outside the data target")
    if args.operation == "plan":
        sources = {}
        if args.legacy_desk:
            sources["legacy-desk"] = {"root": str(args.legacy_desk), "prefix": ""}
        for selected in args.project_docs:
            slug, path = selected.split("=", 1)
            if "project:" + slug in sources:
                raise ValueError("duplicate project selection")
            sources["project:" + slug] = {"root": path, "prefix": f"projects/{slug}/documents"}
        for selected in sources.values():
            if Path(selected["root"]) in args.plan.parents:
                raise ValueError("plan artifact must be outside frozen sources")
        p = cutover.plan(catalog=catalog, owner=args.owner, sources=sources,
                         fresh=args.fresh, allow_nonempty=args.allow_nonempty)
        FileStore(args.plan.parent).write(args.plan.name, json.dumps(p, sort_keys=True).encode(),
                                          create_only=True, mode=0o600)
        result = {"status": "planned", "plan_digest": p["digest"], "counts": p["counts"]}
    else:
        with DirectoryBoundary(args.plan.parent).open_parent(args.plan.name) as (fd, name):
            with open_file_at(fd, name) as stream:
                p = json.load(stream)
        if args.operation == "verify":
            result = cutover.verify(p, catalog=catalog)
        else:
            operation = cutover.apply if args.operation == "import" else cutover.activate
            result = operation(p, catalog=catalog, approved_plan_digest=args.approved_plan_digest,
                               writers_frozen=args.writers_frozen)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
