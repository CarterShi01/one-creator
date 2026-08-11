#!/usr/bin/env python3
"""Inventory/copy/verify/activate the OC-owned core Storage slice."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.activation import (OC_CORE_SCOPE, StorageActivationError,
                                activate_scope, read_activation,
                                require_activation)  # noqa: E402
from storage.api import StorageCatalog  # noqa: E402
from storage.migration_core import (copy_core, discover_core, export_recovery,
                                    verify_core, verify_recovery)  # noqa: E402


def _absolute(value, label, fallback=None):
    selected = Path(value).expanduser() if value else fallback
    if selected is None:
        raise ValueError("%s is required" % label)
    if not selected.is_absolute():
        raise ValueError("%s must be an absolute path" % label)
    return selected.resolve()


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--legacy-home")
    parser.add_argument("--storage-root")
    parser.add_argument("--principal", default=os.environ.get("OC_MCP_PRINCIPAL") or "founder")
    parser.add_argument("--inventory", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--copy", action="store_true")
    parser.add_argument("--final-copy", action="store_true",
                        help="atomically refresh pre-copy; requires --verify and an unactivated scope")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--activate", action="store_true")
    parser.add_argument("--fresh", action="store_true")
    parser.add_argument("--cutover-check", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    mutating = (args.copy or args.final_copy or args.verify
                or args.activate or args.cutover_check)
    try:
        legacy = _absolute(args.legacy_home or os.environ.get("OC_LEGACY_HERMES_HOME")
                           or os.environ.get("HERMES_HOME"), "legacy home",
                           (REPO / "hermes-home").resolve())
        target = _absolute(args.storage_root or os.environ.get("OC_STORAGE_ROOT"),
                           "storage root", None if mutating else
                           (REPO / "oc-storage").resolve())
    except ValueError as exc:
        parser.error(str(exc))
    catalog = StorageCatalog(storage_root=target)
    plan = discover_core(legacy, catalog, args.principal)
    report = {"inventory": plan.inventory()}
    if args.dry_run:
        report["dry_run"] = ([{"kind": "file", "source": str(item.source),
                               "target": str(item.target)} for item in plan.files] +
                             [{"kind": "sqlite-backup", "source": str(item.source),
                               "target": str(item.target), "principal": item.principal}
                              for item in plan.databases])
    try:
        if args.copy and args.final_copy:
            raise RuntimeError("--copy and --final-copy are mutually exclusive")
        if args.final_copy and not args.verify:
            raise RuntimeError("--final-copy requires explicit --verify")
        if args.copy:
            report["copy"] = copy_core(plan)
            report["recovery_export"] = export_recovery(plan, catalog)
        if args.final_copy:
            active = ((read_activation(catalog).get("scopes") or {})
                      .get(OC_CORE_SCOPE))
            if isinstance(active, dict) and active.get("status") == "verified":
                raise RuntimeError("activated oc-core scope cannot be final-copied")
            report["final_copy"] = copy_core(plan, final=True)
            report["recovery_export"] = export_recovery(plan, catalog)
        if args.verify or args.activate or args.cutover_check:
            report["verify"] = verify_core(plan, catalog)
            report["recovery_verify"] = verify_recovery(plan, catalog)
            if not report["recovery_verify"]["ok"]:
                report["verify"]["ok"] = False
                report["verify"]["errors"].extend(report["recovery_verify"]["errors"])
        if args.activate:
            if not args.verify:
                raise RuntimeError("--activate requires explicit --verify")
            if not report["verify"]["ok"]:
                raise RuntimeError("verification failed; refusing activation")
            if args.fresh and (plan.files or plan.databases):
                raise RuntimeError("--fresh requires an empty legacy OC core")
            if not args.fresh and not (plan.files or plan.databases):
                raise RuntimeError("empty source requires explicit --fresh")
            report["activation"] = activate_scope(
                OC_CORE_SCOPE, mode="fresh" if args.fresh else "migrated",
                source_digest=plan.digest(), evidence={
                    "files": len(plan.files), "databases": len(plan.databases),
                    "bytes": plan.bytes,
                    "principals": sorted(item.principal for item in plan.databases)},
                value=catalog)
        if args.cutover_check:
            errors = list(report["verify"]["errors"])
            try:
                active = require_activation(OC_CORE_SCOPE, catalog)
                if active.get("source_digest") != plan.digest():
                    errors.append("activation digest does not match current OC core")
            except StorageActivationError as exc:
                errors.append(str(exc))
            report["cutover_check"] = {"ok": not errors, "errors": errors,
                                       "scope": OC_CORE_SCOPE}
    except (OSError, RuntimeError, StorageActivationError) as exc:
        report["operation_error"] = str(exc)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print("scope: oc-core")
        print("source: %s" % legacy)
        print("target: %s" % target)
        print("files=%d databases=%d bytes=%d" %
              (len(plan.files), len(plan.databases), plan.bytes))
        print("source_digest: %s" % plan.digest())
        for error in plan.errors:
            print("ERROR inventory: %s" % error)
        if args.dry_run:
            for row in report["dry_run"]:
                print("COPY[%s] %s -> %s" % (row["kind"], row["source"], row["target"]))
        for key in ("copy", "final_copy", "verify", "activation", "cutover_check"):
            if key in report:
                print("%s: %s" % (key, report[key]))
        if report.get("operation_error"):
            print("ERROR operation: %s" % report["operation_error"])
    failed = bool(plan.errors or report.get("operation_error"))
    failed = failed or ("verify" in report and not report["verify"]["ok"])
    failed = failed or ("cutover_check" in report and not report["cutover_check"]["ok"])
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
