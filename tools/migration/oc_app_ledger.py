#!/usr/bin/env python3
"""Create and validate the machine-readable oc_app migration ledger.

This is intentionally an *accounting* tool.  It copies no runtime code and it
does not call an item migrated merely because a similarly named controller now
exists.  The initial generation covers every catalog operation and resource at
``discovered`` status; each item must subsequently be characterized and given
evidence before a cutover gate can pass.
"""

from __future__ import annotations

import argparse
import ast
import os
from pathlib import Path
from typing import Any

import yaml


REPO = Path(__file__).resolve().parents[2]
CATALOG = REPO / ".gen" / "domain-surfaces.v2.json"
LEDGER = REPO / "docs" / "work" / "contexture-oc-app-migration" / "capabilities.yaml"
REQUIRED = (
    "legacy_id", "legacy_kind", "legacy_entrypoints", "legacy_consumers", "owner_domain", "truth",
    "read_or_write", "approval", "principal_scope_visibility", "transaction_cas_idempotency",
    "target_controller", "target_use_case", "target_model", "target_repository_or_adapter",
    "protocol_change", "behavior_fixtures", "cutover_route", "rollback_route", "deletion_targets",
    "status", "evidence",
)
STATES = {
    "discovered", "characterized", "target-approved", "implemented", "repository-contract-green",
    "application-call-green", "shadow-read-green", "cutover-ready", "cutover", "production-observed",
    "consumers-migrated", "legacy-deleted", "complete",
}
FINAL_STATES = {"complete"}


def _controller_target_error(value: Any) -> str | None:
    """Validate an ``oc_app`` controller anchor without constraining Host ones.

    A cutover can deliberately retain a Brain presentation/controller boundary
    for scope, audit, or an MCP Resource URI.  In contrast, an anchor that
    claims an ``oc_app/`` Controller is a concrete migration promise and must
    not silently point to a deleted file or renamed class.
    """
    if not isinstance(value, str) or not value.startswith("oc_app/"):
        return None
    path_text, separator, symbol_text = value.partition(":")
    path = REPO / path_text
    if not separator or not path.is_file():
        return "oc_app target_controller must name an existing `path.py:Symbol`"
    symbol = symbol_text.split("(", 1)[0].split(".", 1)[0].strip()
    if not symbol:
        return "oc_app target_controller must name a symbol"
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError) as error:
        return f"cannot parse target controller: {type(error).__name__}"
    exported = {node.name for node in tree.body
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
    if symbol not in exported:
        return f"oc_app target_controller symbol {symbol!r} is absent from {path_text}"
    return None


def _domain_name(ref: str) -> str:
    return ref.removeprefix("domain://")


def _operation_item(domain: dict[str, Any], operation: dict[str, Any]) -> dict[str, Any]:
    effects = set(operation.get("effects", []))
    write = "writes-domain-truth" in effects
    return {
        "legacy_id": operation["ref"], "legacy_kind": "operation",
        "legacy_entrypoints": [operation["implemented_by"]] if operation.get("implemented_by") else [],
        "legacy_consumers": [], "owner_domain": _domain_name(domain["ref"]), "truth": domain["truth"],
        "read_or_write": "write" if write else "read", "approval": operation.get("approval", "unknown"),
        "principal_scope_visibility": operation.get("publication", "unknown"),
        "transaction_cas_idempotency": {"contract_kind": operation.get("contract_kind", "unknown"),
                                        "writes": operation.get("writes", [])},
        "target_controller": None, "target_use_case": None, "target_model": None,
        "target_repository_or_adapter": None, "protocol_change": "uncharacterized",
        "behavior_fixtures": [], "cutover_route": None, "rollback_route": None,
        "deletion_targets": [], "status": "discovered", "evidence": [],
    }


def _resource_item(domain: dict[str, Any], resource: dict[str, Any]) -> dict[str, Any]:
    return {
        "legacy_id": resource["ref"], "legacy_kind": "resource", "legacy_entrypoints": [],
        "legacy_consumers": [], "owner_domain": _domain_name(domain["ref"]), "truth": domain["truth"],
        "read_or_write": "read", "approval": "none",
        "principal_scope_visibility": resource.get("visibility", "unknown"),
        "transaction_cas_idempotency": {"contract_kind": "read", "writes": []},
        "target_controller": None, "target_use_case": None, "target_model": None,
        "target_repository_or_adapter": None, "protocol_change": "uncharacterized",
        "behavior_fixtures": [], "cutover_route": None, "rollback_route": None,
        "deletion_targets": [], "status": "discovered", "evidence": [],
    }


def initial_ledger() -> dict[str, Any]:
    import json
    raw = json.loads(CATALOG.read_text(encoding="utf-8"))
    items: list[dict[str, Any]] = []
    for domain in raw["domains"]:
        items.extend(_operation_item(domain, item) for item in domain.get("operations", []))
        items.extend(_resource_item(domain, item) for item in domain.get("resources", []))
    items.sort(key=lambda item: item["legacy_id"])
    return {"schema": "oc-app-migration/capabilities/1", "catalog": ".gen/domain-surfaces.v2.json",
            "items": items}


def _write_atomic(path: Path, document: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(yaml.safe_dump(document, allow_unicode=True, sort_keys=False), encoding="utf-8")
    os.replace(temporary, path)


def validate(document: dict[str, Any], *, ready: bool) -> list[str]:
    errors: list[str] = []
    items = document.get("items")
    if not isinstance(items, list):
        return ["ledger.items must be a list"]
    expected = {item["legacy_id"] for item in initial_ledger()["items"]}
    actual = {item.get("legacy_id") for item in items if isinstance(item, dict)}
    if expected != actual:
        errors.append("ledger coverage differs from frozen catalog: "
                      f"missing={sorted(expected - actual)}, extra={sorted(actual - expected)}")
    for item in items:
        label = item.get("legacy_id", "<missing>") if isinstance(item, dict) else "<not-a-map>"
        if not isinstance(item, dict):
            errors.append(f"{label}: item must be a map")
            continue
        missing = [field for field in REQUIRED if field not in item]
        if missing:
            errors.append(f"{label}: missing required fields {missing}")
        if item.get("status") not in STATES:
            errors.append(f"{label}: invalid status {item.get('status')!r}")
        if item.get("status") not in {"discovered", "characterized"}:
            target_error = _controller_target_error(item.get("target_controller"))
            if target_error:
                errors.append(f"{label}: {target_error}")
        if ready and item.get("status") not in FINAL_STATES:
            errors.append(f"{label}: is not complete")
        if ready and any(item.get(field) in (None, [], "uncharacterized") for field in
                         ("legacy_consumers", "target_controller", "target_use_case", "cutover_route",
                          "rollback_route", "evidence")):
            errors.append(f"{label}: final gate has unresolved required migration evidence")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--initialize", action="store_true", help="write the frozen catalog inventory if absent")
    parser.add_argument("--check", action="store_true", help="validate required fields and catalog coverage")
    parser.add_argument("--ready", action="store_true", help="also require every item to be complete")
    parser.add_argument("--path", type=Path, default=LEDGER)
    args = parser.parse_args()
    if args.initialize:
        if args.path.exists():
            print(f"ledger already exists: {args.path.relative_to(REPO)}")
            return 1
        _write_atomic(args.path, initial_ledger())
        print(f"wrote {args.path.relative_to(REPO)} with {len(initial_ledger()['items'])} catalog capabilities")
        return 0
    if not args.path.is_file():
        print(f"missing ledger: {args.path.relative_to(REPO)}")
        return 1
    errors = validate(yaml.safe_load(args.path.read_text(encoding="utf-8")) or {}, ready=args.ready)
    if errors:
        print("oc_app migration ledger: FAILED")
        print("\n".join(f"- {error}" for error in errors))
        return 1
    print(f"oc_app migration ledger: {len(initial_ledger()['items'])} catalog capabilities covered")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
