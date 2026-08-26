"""Schema and semantic validation for ``storage/core/layout.yaml``."""

from __future__ import annotations

import copy
import json
import string
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

import yaml


HERE = Path(__file__).resolve().parent
DEFAULT_LAYOUT = HERE / "core" / "layout.yaml"
DEFAULT_SCHEMA = HERE / "core" / "layout.schema.json"

_SCOPE_VARS = {
    "platform": set(), "principal": {"principal"}, "project": {"project"}, "goal": {"goal"},
    "workitem": {"project", "unit"}, "global": set(), "provider": set(),
}


def load_document(path: str | Path = DEFAULT_LAYOUT) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as stream:
        loaded = yaml.safe_load(stream) or {}
    if not isinstance(loaded, dict):
        raise ValueError("layout root must be a mapping")
    return loaded


def _schema_errors(document: Mapping[str, Any], schema_path: str | Path) -> list[str]:
    try:
        import jsonschema
    except ImportError as exc:
        raise RuntimeError("jsonschema is required for Storage layout validation") from exc
    with Path(schema_path).open(encoding="utf-8") as stream:
        schema = json.load(stream)
    validator = jsonschema.Draft202012Validator(schema)
    out = []
    for error in sorted(validator.iter_errors(document), key=lambda item: list(item.path)):
        where = ".".join(str(part) for part in error.path) or "<root>"
        out.append("schema %s: %s" % (where, error.message))
    return out


def _path_error(path: Any) -> str | None:
    if not isinstance(path, str) or not path:
        return "path must be a non-empty string"
    if "\\" in path:
        return "path must use POSIX separators"
    candidate = PurePosixPath(path)
    if candidate.is_absolute():
        return "path must be relative"
    if any(part in ("", ".", "..") for part in path.split("/")):
        return "path contains an empty/dot/traversal segment"
    return None


def _template_vars(path: str) -> tuple[set[str], str | None]:
    try:
        parsed = list(string.Formatter().parse(path))
        fields = {name for _, name, _, _ in parsed if name}
    except ValueError as exc:
        return set(), "invalid path template: %s" % exc
    if any(format_spec or conversion for _, name, format_spec, conversion in parsed if name):
        return fields, "template conversions and format specs are forbidden"
    if any(("." in name or "[" in name or "]" in name) for name in fields):
        return fields, "template fields must be simple names"
    return fields, None


def semantic_errors(document: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    stores = document.get("stores") or []
    if not isinstance(stores, list):
        return ["stores must be a list"]

    ids: list[str] = []
    paths: dict[str, str] = {}
    for index, raw in enumerate(stores):
        if not isinstance(raw, dict):
            errors.append("stores[%d] must be a mapping" % index)
            continue
        sid = str(raw.get("id") or "<missing-%d>" % index)
        ids.append(sid)
        prefix = sid + ": "
        path = raw.get("path")
        path_problem = _path_error(path)
        if path_problem:
            errors.append(prefix + path_problem)
            continue
        variables, template_problem = _template_vars(path)
        if template_problem:
            errors.append(prefix + template_problem)
        scope = raw.get("scope")
        expected = _SCOPE_VARS.get(scope)
        if expected is not None and variables != expected:
            errors.append(prefix + "scope %s requires template vars %s, got %s" % (
                scope, sorted(expected), sorted(variables)))

        provider = raw.get("provider")
        backend = raw.get("backend") or {}
        custody = raw.get("custody") or {}
        recovery = raw.get("recovery") or {}
        if scope == "provider":
            if not provider:
                errors.append(prefix + "provider store requires provider")
            if not path.startswith("providers/"):
                errors.append(prefix + "provider store must live under providers/")
        elif provider:
            errors.append(prefix + "non-provider store must not declare provider")
        elif path.startswith("providers/"):
            errors.append(prefix + "non-provider store must not live under providers/")

        durability = custody.get("durability")
        strategy = recovery.get("strategy")
        role = custody.get("role")
        if durability in ("authoritative", "recoverable") and strategy == "none":
            errors.append(prefix + "durable authority requires a backup route")
        if durability in ("rebuildable", "ephemeral") and strategy != "none":
            errors.append(prefix + "rebuildable/ephemeral stores must not ride backup")
        if role == "recovery" and custody.get("normal_read") is not False:
            errors.append(prefix + "recovery stores must set custody.normal_read=false")
        if custody.get("secret_policy") == "contains-secrets" and strategy == "git-push":
            errors.append(prefix + "secret-bearing stores must not use ordinary Git backup")

        kind = backend.get("kind")
        fmt = backend.get("format")
        versioning = backend.get("versioning")
        if kind == "sqlite" and (fmt != "relational" or versioning != "none"):
            errors.append(prefix + "sqlite backend must be relational and unversioned")
        if versioning == "git" and kind != "filesystem":
            errors.append(prefix + "Git versioning requires a filesystem backend")
        if fmt == "provider-native" and versioning != "provider":
            errors.append(prefix + "provider-native format requires provider versioning")
        if role in ("derived", "cache") and durability not in ("rebuildable", "ephemeral"):
            errors.append(prefix + "derived/cache custody must be rebuildable or ephemeral")

        if sid == "desk.files":
            wanted = (scope == "principal" and kind == "filesystem"
                      and fmt == "arbitrary-files" and strategy == "snapshot"
                      and variables == {"principal"})
            if not wanted:
                errors.append(prefix + "desk.files must be principal/filesystem/arbitrary-files/snapshot")

        normalized = str(PurePosixPath(path))
        if normalized in paths:
            errors.append(prefix + "physical path collides with %s" % paths[normalized])
        else:
            paths[normalized] = sid

    duplicates = sorted({sid for sid in ids if ids.count(sid) > 1})
    if duplicates:
        errors.append("duplicate store ids: %s" % duplicates)
    return errors


def validation_errors(document: Mapping[str, Any],
                      schema_path: str | Path = DEFAULT_SCHEMA) -> list[str]:
    schema = _schema_errors(document, schema_path)
    return schema + semantic_errors(document)


def validated_document(path: str | Path = DEFAULT_LAYOUT,
                       schema_path: str | Path = DEFAULT_SCHEMA) -> dict[str, Any]:
    document = load_document(path)
    errors = validation_errors(document, schema_path)
    if errors:
        raise ValueError("invalid Storage layout: " + "; ".join(errors))
    return copy.deepcopy(document)
