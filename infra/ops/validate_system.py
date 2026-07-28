#!/usr/bin/env python3
"""Validate Infra declarations and Task backend cross-component invariants."""

import json
import os
import sys

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
INFRA_DIR = os.path.dirname(HERE)
SYSTEM_PATH = os.path.join(INFRA_DIR, "system.yaml")
SCHEMA_PATH = os.path.join(INFRA_DIR, "system.schema.json")
TASK_BACKEND_DRIVERS = {"hermes-kanban"}
TASK_BACKEND_CAPABILITIES = {"submit", "cancel", "dependencies", "attempts", "events"}


def load_system(path=None):
    with open(path or SYSTEM_PATH, encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def check(path=None):
    errors = []
    document = load_system(path)
    with open(SCHEMA_PATH, encoding="utf-8") as stream:
        schema = json.load(stream)
    try:
        import jsonschema

        validator = jsonschema.Draft202012Validator(schema)
        for error in sorted(validator.iter_errors(document), key=lambda item: list(item.path)):
            location = ".".join(str(part) for part in error.path) or "<root>"
            errors.append("schema %s: %s" % (location, error.message))
    except ImportError:
        errors.append("jsonschema is required for Infra declaration validation")

    components = document.get("components") or []
    names = [component.get("name") for component in components if isinstance(component, dict)]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        errors.append("duplicate component names: %s" % duplicates)
    known = set(names)
    surface_owners = {}
    for component in components:
        if not isinstance(component, dict):
            continue
        for surface_ref in component.get("surfaces") or []:
            if surface_ref in surface_owners:
                errors.append("surface %s is declared by both %s and %s" % (
                    surface_ref, surface_owners[surface_ref], component.get("name")))
            surface_owners[surface_ref] = component.get("name")

    for component in components:
        if not isinstance(component, dict):
            continue
        name = component.get("name", "<unknown>")
        provides = set(component.get("provides") or [])
        backend = component.get("task_backend")
        if ("task-backend" in provides) != (backend is not None):
            errors.append("%s must declare provides:task-backend and task_backend together" % name)
        if backend:
            driver = backend.get("driver")
            if driver not in TASK_BACKEND_DRIVERS:
                errors.append("%s uses unregistered task backend driver %r" % (name, driver))
            unknown_capabilities = set(backend.get("capabilities") or []) - TASK_BACKEND_CAPABILITIES
            if unknown_capabilities:
                errors.append("%s has unknown task backend capabilities %s" % (name, sorted(unknown_capabilities)))
            if not component.get("depends_on_refs"):
                errors.append("%s task backend must declare depends_on_refs" % name)
            surface_ref = backend.get("surface_ref")
            surface_owner = surface_owners.get(surface_ref)
            if surface_owner is None:
                errors.append("%s uses undeclared task backend surface %s" % (name, surface_ref))
            elif "infra://%s" % surface_owner not in (component.get("depends_on_refs") or []):
                errors.append("%s surface owner infra://%s must be a backend dependency" % (name, surface_owner))
        if "task-store" in provides and backend is not None:
            errors.append("%s task store must not masquerade as an execution backend" % name)
        for dependency_ref in component.get("depends_on_refs") or []:
            dependency_name = dependency_ref[len("infra://"):] if dependency_ref.startswith("infra://") else ""
            if dependency_name not in known:
                errors.append("%s depends on unknown component %s" % (name, dependency_ref))
    return errors


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    errors = check(path)
    for error in errors:
        print("ERROR %s" % error)
    if errors:
        return 1
    print("PASS infra/system.yaml (%d components)" % len(load_system(path).get("components", [])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
