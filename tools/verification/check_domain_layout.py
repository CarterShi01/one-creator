#!/usr/bin/env python3
"""Enforce the OC App owner-module layout.

A plain owner module has the four layers directly. A component module (a large
module such as Automation or System) has no layers of its own: each component
is a subpackage with its own layers, and the module may keep a module-level
``api`` package as its single facade (listed as a component with no layers).
"""
from __future__ import annotations

import subprocess
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / "oc_app" / "modules"
LAYERS = ("api", "application", "domain", "adapters")
MODULES = frozenset({
    "account", "agent", "audit", "authorization",
    "project", "space",
    "team", "work",
})
# module -> {component: required layers}; the component set must match the
# subpackages found exactly.
COMPONENT_MODULES: dict[str, dict[str, tuple[str, ...]]] = {
    "automation": {
        "api": (),
        "inbox": LAYERS,
        "router": LAYERS,
        "delivery": LAYERS,
        "sources": LAYERS,
        "reports": LAYERS,
        "schedules": LAYERS,
    },
    "system": {
        "instance": ("api", "application"),
        "health": ("application",),
        "distribution": LAYERS,
        "plan": LAYERS,
    },
}


def tracked_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files"], cwd=REPO, check=True, text=True, capture_output=True
    )
    return result.stdout.splitlines()


def _packages(root: Path) -> set[str]:
    return {path.name for path in root.iterdir()
            if path.is_dir() and not path.name.startswith("__")
            and (path / "__init__.py").is_file()}


def _layers(root: Path, label: str, layers: tuple[str, ...]) -> list[str]:
    errors = []
    for layer in layers:
        layer_root = root / layer
        if not layer_root.is_dir():
            errors.append(f"{label} missing {layer}/")
        elif not (layer_root / "__init__.py").is_file():
            errors.append(f"{label}/{layer} missing __init__.py")
    return errors


def layout_errors(root: Path = ROOT, modules: frozenset[str] = MODULES,
                  component_modules: dict[str, dict[str, tuple[str, ...]]] = COMPONENT_MODULES
                  ) -> list[str]:
    errors: list[str] = []
    overlap = sorted(modules & set(component_modules))
    if overlap:
        errors.append(f"listed both as plain and component module: {overlap}")
    expected = modules | set(component_modules)
    found = _packages(root)
    if found != expected:
        errors.append(f"module set mismatch: expected={sorted(expected)}, actual={sorted(found)}")
    for module in sorted(modules):
        errors.extend(_layers(root / module, module, LAYERS))
    for module, components in sorted(component_modules.items()):
        module_root = root / module
        if not module_root.is_dir():
            continue
        present = _packages(module_root)
        if present != set(components):
            errors.append(f"{module} component set mismatch: "
                          f"expected={sorted(components)}, actual={sorted(present)}")
        for component, layers in sorted(components.items()):
            if component in present:
                errors.extend(_layers(module_root / component, f"{module}/{component}", layers))
    return errors


def main() -> int:
    errors: list[str] = []
    materialize = sorted(path for path in tracked_files() if "/materialize/" in f"/{path}/")
    if materialize:
        errors.append("tracked materialize paths:\n  " + "\n  ".join(materialize))
    errors.extend(layout_errors())
    if errors:
        print("Domain layout gate failed:\n- " + "\n- ".join(errors))
        return 1
    components = sum(len(spec) for spec in COMPONENT_MODULES.values())
    print(f"Domain layout gate: {len(MODULES)} owner modules × {len(LAYERS)} layers, "
          f"{len(COMPONENT_MODULES)} component modules ({components} components) pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
