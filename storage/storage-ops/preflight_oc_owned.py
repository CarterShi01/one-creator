#!/usr/bin/env python3
"""P0 declarations and opt-in, isolated, metadata-only inspection.

No environment/root fallback, SQLite open, content/hash read, shell, network,
activation, backup, repair or target creation. Exit 0 is reserved for future
clearance: currently 2 means an honest blocked P0 report, 1 invalid input.
Use --root ABS --isolated --source RESOURCE_ID=RELATIVE for each approved
fixture source. Root alone never scans. Source paths and filenames never print.
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import json
import os
from pathlib import Path
import re
import stat
import sys

# Also suppress dependency bytecode when invoked without Python's -B flag.
sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import yaml  # noqa: E402
from storage.api import StorageCatalog  # noqa: E402
from storage.adapters.filesystem import normalize_relative_path  # noqa: E402


REGISTRY = REPO / "storage/core/oc-owned-resources.json"
ID = re.compile(r"[a-z][a-z0-9.-]*\Z")
MAX_ENTRIES = 100_000
MAX_DEPTH = 128
DATASET_FIELDS = {
    "dataset_id", "owner", "store_ids", "resource_ids", "default_logical_resources",
    "authority_kind", "media", "schema_or_format", "readers", "writers",
    "evidence_refs", "sensitivity", "size", "backup_recipe", "migration_batch",
    "legacy_entries", "retirement_gate",
}
EXCLUDED_STORE = "recovery.legacy-provider"
# OC-owned declarations/operator boundary only, never upstream/private state.
PROVIDER_SOURCE_REFS = {
    "storage/providers/openviking/runtime.yaml",
    "storage/providers/openviking/operations.py",
    "storage/providers/openviking/recovery.py",
    "storage/providers/openviking/recovery.json",
}


class Invalid(ValueError):
    """Only fixed, non-sensitive error codes may cross the CLI boundary."""


def require(condition, code="invalid_registry"):
    if not condition:
        raise Invalid(code)


def source_reference(value):
    """Validate source links only, never import business modules or read data."""
    require(isinstance(value, str) and ":" not in value)
    relative = normalize_relative_path(value)
    require(relative.split("/")[0] in {"storage", "oc_app", "automation", "hands", "ops"})
    require("providers" not in relative.split("/") or relative in PROVIDER_SOURCE_REFS)
    require(Path(relative).suffix in {".py", ".sh", ".yaml"} or relative in {
        "storage/storage-ops/recovery.json",
        "oc_app/modules/notebook/operations/recovery.json",
        "storage/providers/openviking/recovery.json",
    })
    # Trusted repository references; even their final symlink is not followed.
    current = REPO
    for part in relative.split("/"):
        current = current / part
        require(not current.is_symlink())
    require(current.is_file())


def validate_registry(document, catalog=None, units=None):
    """Validate references/coverage against the EXISTING Catalog and unit IDs.

    This reads source declarations, not their env substitutions or live paths.
    Injection arguments are for isolated tests, never alternative runtimes.
    """
    require(isinstance(document, dict))
    require(document.get("schema_version") == "oc.owned-resources/1")
    require(document.get("catalog_ref") == "storage/core/layout.yaml")
    require(document.get("units_ref") == "ops/environments/core.yaml")
    require(document.get("runtime_verification") == "unknown")
    catalog = catalog if catalog is not None else StorageCatalog()
    specs = {row["id"]: row for row in catalog.inventory()}
    oc_stores = {sid for sid in specs if not sid.startswith("provider.") and sid != EXCLUDED_STORE}
    if units is None:
        with (REPO / document["units_ref"]).open(encoding="utf-8") as stream:
            units = {row["id"] for row in yaml.safe_load(stream)["units"]}
    groups = document.get("evidence_groups")
    recipes = document.get("backup_recipes")
    gates = document.get("retirement_gates")
    require(all(isinstance(value, dict) and value for value in (groups, recipes, gates)))
    for group in groups.values():
        require(set(group) == {"source_refs", "unit_refs", "note"})
        require(set(group["unit_refs"]) <= set(units), "unknown_unit_reference")
        for ref in group["source_refs"]:
            source_reference(ref)
    for recipe in recipes.values():
        require(set(recipe) == {"status", "source_refs", "gap"})
        require(recipe["status"] in {"partial", "uncovered", "invalidate-on-restore", "rebuild-policy-unverified"})
        require(bool(recipe["gap"]))
        for ref in recipe["source_refs"]:
            source_reference(ref)
    for gate in gates.values():
        require(set(gate) == {"replacement", "close_when", "retention"})
        require(all(gate.values()))
    rows = document.get("datasets")
    require(isinstance(rows, list) and rows)
    seen, referenced, resources, tables = set(), set(), set(), set()
    for row in rows:
        require(isinstance(row, dict) and set(row) == DATASET_FIELDS)
        did = row["dataset_id"]
        require(isinstance(did, str) and ID.fullmatch(did))
        require(did not in seen, "duplicate_dataset_id")
        seen.add(did)
        for key in ("owner", "authority_kind", "media", "sensitivity", "migration_batch"):
            require(isinstance(row[key], str) and bool(row[key]))
        for key in ("store_ids", "resource_ids", "default_logical_resources", "schema_or_format",
                    "readers", "writers", "evidence_refs", "legacy_entries"):
            require(isinstance(row[key], list) and all(isinstance(x, str) and x for x in row[key]))
            require(len(row[key]) == len(set(row[key])), "duplicate_reference")
        require(row["resource_ids"] and row["default_logical_resources"] and row["legacy_entries"])
        require(row["size"] is None, "source_inventory_cannot_claim_size")
        require(set(row["store_ids"]) <= oc_stores, "unknown_or_excluded_store")
        referenced.update(row["store_ids"])
        for resource in row["resource_ids"]:
            prefix, sep, name = resource.partition(":")
            require(sep and ID.fullmatch(name) and prefix in {"store", "external"})
            if prefix == "store":
                require(name in row["store_ids"], "resource_store_mismatch")
            resources.add(resource)
        require({"store:" + sid for sid in row["store_ids"]} <= set(row["resource_ids"]),
                "missing_default_resource")
        require(set(row["evidence_refs"]) <= set(groups), "unknown_evidence_reference")
        require(row["backup_recipe"] in recipes, "unknown_backup_reference")
        require(row["retirement_gate"] in gates, "unknown_retirement_reference")
        for ref in row["readers"] + row["writers"]:
            source_reference(ref)
        if did.startswith("sql."):
            require(row["media"] == "sqlite" and row["store_ids"] == ["oc.object-db"])
            require(not tables.intersection(row["schema_or_format"]), "duplicate_sql_table")
            tables.update(row["schema_or_format"])
    require(referenced == oc_stores, "incomplete_catalog_coverage")
    for mechanism in document["mechanics"]:
        source_reference(mechanism["source_ref"])
        require(mechanism["retirement_gate"] in gates)
        require(mechanism["default_resource_id"] is None or mechanism["default_resource_id"] in resources)
    return document


def load_registry():
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "duplicate_json_key")
            result[key] = value
        return result

    with REGISTRY.open(encoding="utf-8") as stream:
        return validate_registry(json.load(stream, object_pairs_hook=unique_keys))


def source_bindings(document, values):
    allowed = {rid for row in document["datasets"] for rid in row["resource_ids"]}
    secret_refs = {rid for row in document["datasets"] if row["media"] == "secret-reference"
                   for rid in row["resource_ids"]}
    bindings = {}
    for value in values:
        rid, sep, relative = value.partition("=")
        require(sep and rid in allowed, "unknown_source_resource")
        require(rid not in secret_refs, "secret_source_forbidden")
        require(":" not in relative, "unsafe_source")
        try:
            normalized = normalize_relative_path(relative)
        except ValueError:
            raise Invalid("unsafe_source") from None
        # No user-supplied provider tree, even underneath an isolated root.
        require(not {"providers", "vendor"}.intersection(normalized.split("/")), "excluded_source")
        require(rid not in bindings or bindings[rid] == normalized, "resource_binding_conflict")
        bindings[rid] = normalized
    return bindings


def identity(info):
    return info.st_dev, info.st_ino


def directory_flags():
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
        raise Invalid("unsupported_safe_metadata_platform")
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)


@contextlib.contextmanager
def isolated_root(value):
    """Anchor at / and open EVERY component no-follow; never resolve a symlink.

    Unlike a writable DirectoryBoundary, this has no create branch and pins the
    root descriptor. Same-filesystem bind mounts are not authenticated: caller
    must supply an actually isolated, quiescent fixture tree.
    """
    require(isinstance(value, str) and value.startswith("/") and value != "/", "unsafe_root")
    require("\\" not in value and ":" not in value, "unsafe_root")
    parts = value[1:].split("/")
    require(all(part not in {"", ".", ".."} for part in parts), "unsafe_root")
    flags = directory_flags()
    fd = os.open("/", flags)
    try:
        for part in parts:
            next_fd = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        yield fd
    finally:
        os.close(fd)


def inspect_source(root_fd, relative, *, max_entries=MAX_ENTRIES):
    """Return metadata keyed by inode, never filenames or opened file handles.

    No file is opened (including SQLite/WAL, tokens and symlink targets).
    No hash/equality/row/schema claims follow from stat results.
    """
    files, directories = {}, set()
    device = os.fstat(root_fd).st_dev
    budget = max_entries
    flags = directory_flags()

    def check(info):
        nonlocal budget
        budget -= 1
        if budget < 0:
            raise Invalid("metadata_limit")
        if info.st_dev != device:
            raise Invalid("mount_boundary")
        if stat.S_ISLNK(info.st_mode):
            raise Invalid("symlink_forbidden")
        if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
            raise Invalid("special_file_forbidden")

    def visit(parent_fd, name, depth):
        if depth > MAX_DEPTH:
            raise Invalid("metadata_limit")
        before = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        check(before)
        key = identity(before)
        if stat.S_ISREG(before.st_mode):
            signature = (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
            if key in files and files[key] != signature:
                raise Invalid("source_changed")
            files[key] = signature
            return
        fd = os.open(name, flags, dir_fd=parent_fd)
        try:
            pinned = os.fstat(fd)
            if identity(pinned) != key:
                raise Invalid("source_changed")
            if key in directories:
                return
            directories.add(key)
            with os.scandir(fd) as entries:
                for entry in entries:
                    # Do not even enumerate a nested provider-owned directory.
                    if entry.name in {"providers", "vendor"}:
                        raise Invalid("excluded_source")
                    visit(fd, entry.name, depth + 1)
            after = os.fstat(fd)
            if (after.st_mtime_ns, after.st_ctime_ns) != (pinned.st_mtime_ns, pinned.st_ctime_ns):
                raise Invalid("source_changed")
            current = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
            if identity(current) != key or stat.S_ISLNK(current.st_mode):
                raise Invalid("source_changed")
        finally:
            os.close(fd)

    parts = relative.split("/")
    fd = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            info = os.stat(part, dir_fd=fd, follow_symlinks=False)
            check(info)
            next_fd = os.open(part, flags, dir_fd=fd)
            if identity(os.fstat(next_fd)) != identity(info):
                os.close(next_fd)
                raise Invalid("source_changed")
            os.close(fd)
            fd = next_fd
        visit(fd, parts[-1], 0)
    finally:
        os.close(fd)
    return files, directories


def metadata(files, directories):
    return {
        "files": len(files), "directories": len(directories),
        "logical_bytes": sum(row[0] for row in files.values()),
        "largest_file_bytes": max((row[0] for row in files.values()), default=0),
        "latest_file_mtime_ns": max((row[1] for row in files.values()), default=None),
        "row_count": None, "schema_features": "not_inspected", "content_comparison": "unknown",
    }


def os_error_code(error, *, root=False):
    if error.errno == errno.ENOENT:
        return "missing_root" if root else "missing_source"
    if error.errno in {errno.ELOOP, errno.ENOTDIR}:
        return "unsafe_root" if root else "unsafe_source"
    if error.errno in {errno.EACCES, errno.EPERM}:
        return "metadata_permission_denied"
    return "metadata_io_error"


def preflight(document, *, root=None, isolated=False, sources=()):
    """Consume a validated registry. No source defaults, no production gate override."""
    bindings = source_bindings(document, sources)
    require(not bindings or (root is not None and isolated), "isolated_root_required")
    resources = sorted({rid for row in document["datasets"] for rid in row["resource_ids"]})
    observations = {rid: {"status": "unknown", "reason": "source_not_selected", "size": None}
                    for rid in resources}
    root_state = "not_selected" if root is None else "declared_not_inspected"
    union_files, union_dirs, free_bytes = {}, set(), None
    invalid_union = False
    if bindings:
        try:
            with isolated_root(root) as root_fd:
                root_state = "isolated_metadata_only"
                fs = os.fstatvfs(root_fd)
                free_bytes = fs.f_bavail * fs.f_frsize
                for rid, relative in sorted(bindings.items()):
                    try:
                        files, directories = inspect_source(root_fd, relative)
                        for key in files.keys() & union_files.keys():
                            if files[key] != union_files[key]:
                                raise Invalid("source_changed")
                        union_files.update(files)
                        union_dirs.update(directories)
                        observations[rid] = {"status": "observed_metadata", "reason": None,
                                             "size": metadata(files, directories)}
                    except (Invalid, OSError) as exc:
                        invalid_union = True
                        code = str(exc) if isinstance(exc, Invalid) else os_error_code(exc)
                        observations[rid] = {"status": "blocked", "reason": code, "size": None}
        except (Invalid, OSError) as exc:
            invalid_union = True
            root_state = str(exc) if isinstance(exc, Invalid) else os_error_code(exc, root=True)
            for rid in bindings:
                observations[rid] = {"status": "blocked", "reason": root_state, "size": None}
    datasets = []
    for row in document["datasets"]:
        blockers = ["runtime_writers_unverified", "resource_configuration_unverified",
                    "recovery_destination_unverified"]
        if not row["writers"]:
            blockers.append("source_writer_unknown")
        recipe = document["backup_recipes"][row["backup_recipe"]]
        blockers.append("backup_" + recipe["status"])
        if any(observations[rid]["status"] != "observed_metadata" for rid in row["resource_ids"]):
            blockers.append("resource_metadata_unknown_or_blocked")
        datasets.append({**row, "source_writer_status": "source_evidence_only" if row["writers"] else "unknown",
                         "runtime_writer_status": "unknown", "blockers": blockers})
    return {
        "schema_version": "oc.owned-preflight/1", "registry_status": "valid",
        "mode": "isolated-metadata" if bindings else "declarations-only",
        "root_status": root_state, "production_gate": "blocked", "p0_exit_gate": "blocked",
        "blockers": ["runtime_writers_unverified", "actual_mounts_and_overrides_unverified",
                     "backup_remote_keys_payload_restore_unverified", "legacy_content_conflicts_unverified",
                     "read_only_architecture_wal_gate_unverified"],
        "side_effects": "disabled", "source_commit": document["source_commit"],
        "evidence_groups": document["evidence_groups"], "mechanics": document["mechanics"],
        "backup_recipes": document["backup_recipes"], "retirement_gates": document["retirement_gates"],
        "excluded": document["excluded"], "datasets": datasets, "resources": observations,
        "selected_source_union": None if not bindings or invalid_union else metadata(union_files, union_dirs),
        "free_bytes_at_isolated_root": free_bytes,
        "measurement_contract": "Per-resource sizes overlap; only selected_source_union is deduplicated by device/inode. Logical bytes, not allocated capacity. No row counts, hashes, data equality, stable snapshot or production claims.",
    }


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid("invalid_arguments")


def main(argv=None):
    parser = SafeParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--root", help="absolute isolated fixture root; never created or inferred")
    parser.add_argument("--isolated", action="store_true", help="attest sources are isolated and quiescent")
    parser.add_argument("--source", action="append", default=[], metavar="RESOURCE_ID=RELATIVE",
                        help="one explicit source per resource; identical repeats deduplicated")
    try:
        args = parser.parse_args(argv)
        result = preflight(load_registry(), root=args.root, isolated=args.isolated, sources=args.source)
    except (ValueError, OSError, KeyError, TypeError, RuntimeError):
        # Do NOT echo exceptions, args, OS filenames or malformed declaration data.
        print(json.dumps({"schema_version": "oc.owned-preflight/1", "status": "invalid_input_or_registry",
                          "production_gate": "blocked", "side_effects": "disabled"}))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())