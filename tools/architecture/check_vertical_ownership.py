#!/usr/bin/env python3
"""Enforce product ownership and the physically separate external-Agent matrix."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import yaml


REPO = Path(__file__).resolve().parents[2]
CONTRACT_ROOT = REPO / "tools/architecture/contracts/system"
OWNERS = CONTRACT_ROOT / "owners.yaml"
EXTERNAL_AGENT_OWNERS = REPO / "hermes" / "architecture" / "owners.yaml"
OWNER_SCHEMA = CONTRACT_ROOT / "owner-matrix.schema.json"
RUNTIME_SCHEMA = CONTRACT_ROOT / "runtime-descriptor.schema.json"


def _tracked() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=REPO, check=True, text=True, capture_output=True,
    )
    return result.stdout.splitlines()


def _validate_schema(document: dict, schema_path: Path, label: str,
                     errors: list[str]) -> None:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    try:
        import jsonschema
    except ImportError:
        required = set(schema["required"])
        missing = sorted(required - set(document))
        if missing:
            errors.append(f"{label} missing fields: {missing}")
        return
    for error in sorted(jsonschema.Draft202012Validator(schema).iter_errors(document), key=str):
        where = "/".join(str(part) for part in error.absolute_path) or "root"
        errors.append(f"{label} schema {where}: {error.message}")


def main() -> int:
    errors: list[str] = []
    document = yaml.safe_load(OWNERS.read_text(encoding="utf-8")) or {}
    external_document = yaml.safe_load(EXTERNAL_AGENT_OWNERS.read_text(encoding="utf-8")) or {}
    _validate_schema(document, OWNER_SCHEMA, "owners.yaml", errors)
    _validate_schema(external_document, OWNER_SCHEMA, "hermes/architecture/owners.yaml", errors)
    rows = document.get("components") or []
    external_rows = external_document.get("components") or []

    ids = [str(row.get("id") or "") for row in rows]
    if len(ids) != len(set(ids)):
        errors.append("owner matrix contains duplicate component ids")
    external_ids = [str(row.get("id") or "") for row in external_rows]
    if len(external_ids) != len(set(external_ids)):
        errors.append("external Agent owner matrix contains duplicate component ids")
    overlap = sorted(set(ids) & set(external_ids))
    if overlap:
        errors.append(f"core and external Agent owner matrices overlap: {overlap}")
    owner_by_id = {
        str(row.get("id")): str(row.get("lifecycle_owner"))
        for row in [*rows, *external_rows]
    }

    runtime_ids: list[str] = []
    for path in sorted(REPO.glob("**/runtime.yaml")):
        if {".git", ".venv", "vendor"}.intersection(path.parts):
            continue
        value = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        relative = path.relative_to(REPO).as_posix()
        _validate_schema(value, RUNTIME_SCHEMA, relative, errors)
        runtime_id = str(value.get("id") or "")
        runtime_ids.append(runtime_id)
        if runtime_id not in owner_by_id:
            errors.append(f"runtime {relative} is absent from owner matrix: {runtime_id}")
        elif str(value.get("owner")) != owner_by_id[runtime_id]:
            errors.append(
                f"runtime {relative} owner {value.get('owner')} disagrees with "
                f"owner matrix {owner_by_id[runtime_id]}"
            )
        deploy = str(value.get("deploy") or "").split("#", 1)[0]
        if deploy and not (REPO / deploy).exists():
            errors.append(f"runtime {relative} deploy path does not exist: {deploy}")
    if len(runtime_ids) != len(set(runtime_ids)):
        errors.append("owner-local runtime descriptors contain duplicate ids")

    for row in [*rows, *external_rows]:
        component = str(row.get("id") or "<unknown>")
        if row.get("class") == "shared-substrate" and len(row.get("consumers") or []) < 2:
            errors.append(f"substrate component {component} has fewer than two active consumers")
        authority_paths = (
            row.get("target_paths") if row.get("status") in {"migrated", "retired"}
            else row.get("current_paths")
        ) or []
        for current in authority_paths:
            if not (REPO / str(current)).exists():
                errors.append(f"component {component} authority path does not exist: {current}")
        owner = str(row.get("lifecycle_owner") or "")
        target_roots = {str(path).split("/", 1)[0] for path in row.get("target_paths") or []}
        owner_root = owner.split("/", 1)[0]
        expected_root = "oc_app" if owner_root == "oc-app" else owner_root
        if row.get("class") != "environment-wiring" and expected_root not in target_roots:
            errors.append(
                f"component {component} owner {owner} does not match target roots {sorted(target_roots)}"
            )

    tracked = _tracked()
    forbidden_new_roots = ("services/", "common/", "shared/")
    forbidden = sorted(path for path in tracked if path.startswith(forbidden_new_roots))
    if forbidden:
        errors.append("forbidden horizontal buckets:\n  " + "\n  ".join(forbidden))

    provider_names = ("omnigent", "hermes", "kanboard", "prefect", "silverbullet", "lark", "playwright")
    platform_provider_files = sorted(
        path for path in tracked
        if (REPO / path).exists() and path.startswith("oc_app/platform/")
        and any(name in Path(path).name.lower() for name in provider_names)
    )
    if platform_provider_files:
        errors.append(
            "provider-specific oc_app/platform files are forbidden:\n  "
            + "\n  ".join(platform_provider_files)
        )

    legacy_external = sorted(
        path for path in tracked if path.startswith("external/") and (REPO / path).exists()
    )
    if legacy_external:
        errors.append("external bucket has returned:\n  " + "\n  ".join(legacy_external))

    hands_oc_imports: list[str] = []
    for relative in tracked:
        path = REPO / relative
        if (not path.is_file() or not relative.startswith("hands/")
                or relative.startswith("hands/task_sessions/")
                or path.suffix != ".py" or "tests" in path.parts):
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if re.match(r"\s*(?:from|import)\s+oc_app(?:\.|\s|$)", line):
                hands_oc_imports.append(f"{relative}:{number}: {line.strip()}")
    if hands_oc_imports:
        errors.append(
            "Hands implementation imports OC App internals:\n  "
            + "\n  ".join(hands_oc_imports)
        )

    substrate_product_imports: list[str] = []
    for relative in tracked:
        path = REPO / relative
        if (not path.is_file() or not relative.startswith("substrate/")
                or path.suffix != ".py" or "tests" in path.parts):
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if re.match(r"\s*(?:from|import)\s+(?:oc_app|hands|hermes)(?:\.|\s|$)", line):
                substrate_product_imports.append(
                    f"{relative}:{number}: {line.strip()}"
                )
    if substrate_product_imports:
        errors.append(
            "Substrate imports product implementation:\n  "
            + "\n  ".join(substrate_product_imports)
        )

    if errors:
        print("Vertical ownership gate: FAILED")
        print("\n".join(f"- {error}" for error in errors))
        return 1
    print(
        "Vertical ownership gate: PASS "
        f"({len(rows)} core components, {len(external_rows)} external Agent components, "
        f"{len(runtime_ids)} runtime descriptors, no external bucket, no platform provider files)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
