#!/usr/bin/env python3
"""Inventory/copy/verify/activate the native Hermes provider-home slice."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.activation import (StorageActivationError,
                                activate_scope, read_activation,
                                require_activation, revoke_scope)  # noqa: E402
from storage.api import StorageCatalog  # noqa: E402
from storage.provider_home import (PROVIDER_HERMES_SCOPE, adopt_provider, copy_provider, discover_provider,
                                   rollback_provider_adoption,
                                   verify_hermes_contract,
                                   verify_provider)  # noqa: E402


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
    parser.add_argument("--inventory", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--copy", action="store_true")
    parser.add_argument("--final-copy", action="store_true",
                        help="atomically refresh pre-copy; requires --verify and an unactivated scope")
    parser.add_argument("--adopt", action="store_true",
                        help="zero-copy same-filesystem custody rename; maintenance window only")
    parser.add_argument("--rollback-adopt", action="store_true",
                        help="journal-driven reverse rename; maintenance window only")
    parser.add_argument("--source-stopped", action="store_true",
                        help="explicitly attest that no process can write the legacy provider home")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--activate", action="store_true")
    parser.add_argument("--cutover-check", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    mutating = (args.copy or args.final_copy or args.adopt or args.rollback_adopt or args.verify
                or args.activate or args.cutover_check)
    try:
        source = _absolute(args.legacy_home or os.environ.get("OC_LEGACY_HERMES_HOME")
                           or os.environ.get("HERMES_HOME"), "legacy home",
                           (REPO / "hermes-home").resolve())
        target = _absolute(args.storage_root or os.environ.get("OC_STORAGE_ROOT"),
                           "storage root", None if mutating else
                           (REPO / "oc-storage").resolve())
    except ValueError as exc:
        parser.error(str(exc))
    catalog = StorageCatalog(storage_root=target)
    if args.rollback_adopt:
        report = {}
        try:
            incompatible = (args.copy or args.final_copy or args.adopt or args.verify
                            or args.activate or args.cutover_check or args.inventory
                            or args.dry_run)
            if incompatible:
                raise RuntimeError("--rollback-adopt cannot be combined with migration actions")
            if not args.source_stopped:
                raise RuntimeError("--rollback-adopt requires explicit --source-stopped")
            report["rollback_adoption"] = rollback_provider_adoption(catalog, source)
            report["activation_revocation"] = revoke_scope(
                PROVIDER_HERMES_SCOPE, reason="provider adoption rolled back",
                value=catalog)
        except (OSError, RuntimeError, StorageActivationError) as exc:
            report["operation_error"] = str(exc)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
        else:
            if report.get("rollback_adoption"):
                print("rollback_adoption: %s" % report["rollback_adoption"])
                print("activation_revocation: %s" % report["activation_revocation"])
            if report.get("operation_error"):
                print("ERROR operation: %s" % report["operation_error"])
        return 1 if report.get("operation_error") else 0
    plan = discover_provider(source, catalog)
    # Once an adopted provider is activated, the Catalog target is authority and
    # the old source is intentionally absent.  A later cutover check therefore
    # inventories the authority itself, but only with prior activation evidence.
    if plan.errors and args.cutover_check:
        active = ((read_activation(catalog).get("scopes") or {})
                  .get(PROVIDER_HERMES_SCOPE))
        provider_home = catalog.provider_home("hermes").path
        if (isinstance(active, dict) and active.get("status") == "verified"
                and provider_home.is_dir() and not provider_home.is_symlink()):
            plan = discover_provider(provider_home, catalog)
    report = {"inventory": plan.inventory()}
    if args.dry_run:
        report["dry_run"] = {
            "directories": len(plan.directories),
            "files": len(plan.nodes),
            "source": str(source),
            "target": str(plan.target_home),
        }
    try:
        selected_modes = sum(bool(value) for value in
                             (args.copy, args.final_copy, args.adopt))
        if selected_modes > 1:
            raise RuntimeError("--copy, --final-copy and --adopt are mutually exclusive")
        if args.final_copy and not args.verify:
            raise RuntimeError("--final-copy requires explicit --verify")
        if args.adopt and not args.verify:
            raise RuntimeError("--adopt requires explicit --verify")
        if args.adopt and not args.source_stopped:
            raise RuntimeError("--adopt requires explicit --source-stopped")
        if args.copy:
            report["copy"] = copy_provider(plan)
        if args.final_copy:
            active = ((read_activation(catalog).get("scopes") or {})
                      .get(PROVIDER_HERMES_SCOPE))
            if isinstance(active, dict) and active.get("status") == "verified":
                raise RuntimeError("activated provider-hermes scope cannot be final-copied")
            report["final_copy"] = copy_provider(plan, final=True)
        adopted = False
        if args.adopt:
            active = ((read_activation(catalog).get("scopes") or {})
                      .get(PROVIDER_HERMES_SCOPE))
            if isinstance(active, dict) and active.get("status") == "verified":
                raise RuntimeError("activated provider-hermes scope cannot be adopted")
            report["adoption"] = adopt_provider(plan, catalog)
            report["verify"] = report["adoption"]["verify"]
            report["contract"] = report["adoption"]["contract"]
            adopted = True
        if args.verify or args.activate or args.cutover_check:
            if "verify" not in report:
                report["verify"] = verify_provider(
                    plan, catalog, refresh_source=not adopted)
            if "contract" not in report:
                report["contract"] = verify_hermes_contract(plan.target_home)
            if not report["contract"]["ok"]:
                report["verify"]["ok"] = False
                report["verify"]["errors"].extend(report["contract"]["errors"])
        if args.activate:
            if not args.verify:
                raise RuntimeError("--activate requires explicit --verify")
            if not report["verify"]["ok"]:
                raise RuntimeError("verification failed; refusing provider activation")
            if not plan.nodes:
                raise RuntimeError("empty Hermes source cannot be activated as migrated")
            report["activation"] = activate_scope(
                PROVIDER_HERMES_SCOPE, mode="migrated",
                source_digest=plan.digest(), evidence={
                    "files": sum(node.kind == "file" for node in plan.nodes),
                    "symlinks": sum(node.kind == "symlink" for node in plan.nodes),
                    "directories": len(plan.directories), "bytes": plan.bytes,
                    "excluded": len(plan.excluded),
                    "custody_transfer": ("same-filesystem-rename" if adopted
                                         else "verified-copy")}, value=catalog)
        if args.cutover_check:
            errors = list(report["verify"]["errors"])
            try:
                active = require_activation(PROVIDER_HERMES_SCOPE, catalog)
                if active.get("source_digest") != plan.digest():
                    errors.append("activation digest does not match current Hermes home")
            except StorageActivationError as exc:
                errors.append(str(exc))
            report["cutover_check"] = {"ok": not errors, "errors": errors,
                                       "scope": PROVIDER_HERMES_SCOPE}
    except (OSError, RuntimeError, StorageActivationError) as exc:
        report["operation_error"] = str(exc)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        inventory = report["inventory"]
        print("scope: provider-hermes")
        print("source: %s" % inventory["source_home"])
        print("target: %s" % inventory["target_home"])
        print("files=%d symlinks=%d directories=%d bytes=%d" % (
            inventory["files"], inventory["symlinks"], inventory["directories"],
            inventory["bytes"]))
        print("source_digest: %s" % inventory["source_digest"])
        for error in inventory["errors"]:
            print("ERROR inventory: %s" % error)
        for key in ("copy", "final_copy", "adoption", "verify", "contract", "activation",
                    "cutover_check"):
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
