#!/usr/bin/env python3
"""Enforce the current OC App architecture and reject retired top-level paths."""

from __future__ import annotations

import argparse
import ast
import importlib.util
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import yaml


REPO = Path(__file__).resolve().parents[2]
TARGET_TOP_LEVEL = frozenset(
    {
        "bootstrap",
        "hosts",
        "capabilities",
        "http_api",
        "modules",
        "platform",
        "kernel",
        "tests",
    }
)
LEGACY_TOP_LEVEL = frozenset(
    {
        "capability_manifest.py",
        "channels.py",
        "context",
        "domains",
        "external",
        "http",
        "integrations",
        "machine_api",
        "models",
        "ops",
        "persistence",
        "policies",
        "read_models",
        "roles",
        "runtime.py",
        "use_cases",
        "workflows",
    }
)
MODULE_LAYERS = frozenset({"api", "application", "domain", "adapters"})


def _component_modules() -> dict[str, dict[str, tuple[str, ...]]]:
    """The component-module table, owned by tools/verification/check_domain_layout.py."""
    path = REPO / "tools/verification/check_domain_layout.py"
    spec = importlib.util.spec_from_file_location("_oc_domain_layout", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return dict(module.COMPONENT_MODULES)


#: A component module (System, Automation) has no layers of its own; each
#: component is checked as a module named ``<module>/<component>``.
COMPONENT_MODULES = _component_modules()
GROUPED_CAPABILITIES = frozenset(
    {"portfolio", "knowledge", "operations", "content", "identity"}
)


@dataclass(frozen=True, slots=True)
class ImportRef:
    name: str
    line: int


def _absolute_module(path: Path, app_root: Path) -> str:
    relative = path.relative_to(app_root).with_suffix("")
    parts = list(relative.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(("oc_app", *parts))


def _resolve_relative(package_name: str, level: int, module: str | None) -> str:
    package = package_name.split(".")
    if level:
        keep = max(1, len(package) - level + 1)
        package = package[:keep]
    if module:
        package.extend(module.split("."))
    return ".".join(package)


def imports(path: Path, app_root: Path) -> tuple[ImportRef, ...]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    current = _absolute_module(path, app_root)
    package = current if path.name == "__init__.py" else current.rpartition(".")[0]
    found: list[ImportRef] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(ImportRef(alias.name, node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            name = (
                _resolve_relative(package, node.level, node.module)
                if node.level
                else (node.module or "")
            )
            if name:
                found.append(ImportRef(name, node.lineno))
    return tuple(found)


def _python_files(root: Path) -> Iterable[Path]:
    if not root.exists():
        return ()
    return (path for path in root.rglob("*.py") if "__pycache__" not in path.parts)


def _cache_only_module(path: Path) -> bool:
    found = False
    for entry in path.rglob("*"):
        if not entry.is_file():
            continue
        found = True
        if (entry.is_symlink() or "__pycache__" not in entry.relative_to(path).parts
                or entry.suffix not in {".pyc", ".pyo"}):
            return False
    return found


def _target_module(name: str) -> tuple[str, str | None] | None:
    parts = name.split(".")
    if len(parts) < 3 or parts[:2] != ["oc_app", "modules"]:
        return None
    components = COMPONENT_MODULES.get(parts[2])
    if components is not None and len(parts) >= 4 and parts[3] == "api" and "api" in components:
        # The module-level facade package is itself the api of the module.
        return f"{parts[2]}/api", "api"
    if components is not None and len(parts) >= 4 and parts[3] in components:
        return f"{parts[2]}/{parts[3]}", parts[4] if len(parts) >= 5 else None
    return parts[2], parts[3] if len(parts) >= 4 else None


def _owner_modules(modules: Path) -> Iterable[tuple[str, Path, frozenset[str]]]:
    """Every checked module as (name, directory, required layers)."""
    for module_dir in sorted(
        path for path in modules.iterdir()
        if path.is_dir() and not path.name.startswith("__") and not _cache_only_module(path)
    ):
        components = COMPONENT_MODULES.get(module_dir.name)
        if components is None:
            yield module_dir.name, module_dir, MODULE_LAYERS
            continue
        for component, layers in sorted(components.items()):
            yield f"{module_dir.name}/{component}", module_dir / component, frozenset(layers)


def _add(errors: list[str], repo: Path, path: Path, ref: ImportRef, reason: str) -> None:
    try:
        label = path.relative_to(repo)
    except ValueError:
        label = path
    errors.append(f"{label}:{ref.line}: {reason}: {ref.name}")


def _check_module_imports(repo: Path, app: Path, errors: list[str]) -> set[tuple[str, str]]:
    edges: set[tuple[str, str]] = set()
    modules = app / "modules"
    if not modules.exists():
        return edges
    for module, module_dir, required_layers in _owner_modules(modules):
        if not module_dir.is_dir():
            errors.append(f"oc_app/modules/{module}: missing component")
            continue
        present_layers = {path.name for path in module_dir.iterdir() if path.is_dir()}
        missing = sorted(required_layers - present_layers)
        if missing:
            errors.append(f"oc_app/modules/{module}: missing final layers {missing}")
        for path in _python_files(module_dir):
            relative = path.relative_to(module_dir)
            layer = relative.parts[0] if len(relative.parts) > 1 else None
            for ref in imports(path, app):
                target = _target_module(ref.name)
                if target is not None:
                    target_module, target_layer = target
                    if target_module != module:
                        edges.add((module, target_module))
                        if target_layer != "api":
                            _add(
                                errors,
                                repo,
                                path,
                                ref,
                                "cross-module import must target the other module's api",
                            )
                    elif layer == "api" and target_layer in {
                        "application",
                        "domain",
                        "adapters",
                    }:
                        _add(errors, repo, path, ref, "api contracts import module internals")
                    elif layer == "application" and target_layer == "adapters":
                        _add(errors, repo, path, ref, "application imports an adapter")
                    elif layer == "domain" and target_layer != "domain":
                        _add(errors, repo, path, ref, "domain imports a non-domain layer")
                if layer == "domain":
                    if ref.name == "contexture" or ref.name.startswith("contexture."):
                        _add(errors, repo, path, ref, "domain imports Contexture")
                    if ref.name.startswith(
                        (
                            "oc_app.capabilities", "oc_app.http_api", "oc_app.machine_api",
                            "oc_app.hosts", "oc_app.platform",
                        )
                    ):
                        _add(errors, repo, path, ref, "domain imports an outer layer")
    return edges


def _check_capabilities(repo: Path, app: Path, errors: list[str]) -> None:
    root = app / "capabilities"
    if not root.exists():
        return
    grouped = sorted(
        path.name for path in root.iterdir() if path.is_dir() and path.name in GROUPED_CAPABILITIES
    )
    if grouped:
        errors.append(f"oc_app/capabilities: grouped capability directories are forbidden: {grouped}")
    for path in _python_files(root):
        relative = path.relative_to(root)
        capability = relative.parts[0] if len(relative.parts) > 1 else None
        for ref in imports(path, app):
            target = _target_module(ref.name)
            if target is None:
                continue
            module, layer = target
            if layer != "api":
                _add(errors, repo, path, ref, "capability bypasses module api")
            if capability and module != capability:
                _add(
                    errors,
                    repo,
                    path,
                    ref,
                    f"capability {capability!r} imports non-matching module {module!r}",
                )


def _check_outer_layers(repo: Path, app: Path, errors: list[str]) -> None:
    for area in ("http_api", "hosts"):
        for path in _python_files(app / area):
            for ref in imports(path, app):
                target = _target_module(ref.name)
                if target is not None and target[1] != "api":
                    _add(errors, repo, path, ref, f"{area} bypasses module api")
                if area == "hosts" and target is not None:
                    _add(errors, repo, path, ref, "host imports a business module")
                if area == "http_api" and ref.name.startswith("oc_app.capabilities"):
                    _add(errors, repo, path, ref, f"{area} depends on Agent capability adapters")
                if area == "http_api" and ref.name in {
                    "contexture.web.RestSurface", "contexture.web.Route",
                }:
                    _add(errors, repo, path, ref, "HTTP API proxies Contexture Tool routes")
    for area in ("platform", "kernel"):
        for path in _python_files(app / area):
            for ref in imports(path, app):
                if ref.name.startswith(
                    (
                        "oc_app.modules", "oc_app.capabilities", "oc_app.http_api",
                        "oc_app.machine_api", "oc_app.hosts",
                    )
                ):
                    _add(errors, repo, path, ref, f"{area} depends on an outer/business layer")


def _check_bootstrap(repo: Path, app: Path, errors: list[str]) -> None:
    """Composition roots construct objects; Hosts own process interaction."""
    forbidden = {"argparse", "uvicorn", "subprocess"}
    for path in _python_files(app / "bootstrap"):
        for ref in imports(path, app):
            if ref.name.split(".", 1)[0] in forbidden:
                _add(errors, repo, path, ref, "bootstrap performs Host/process work")


def _check_runtime_tools(repo: Path, app: Path, errors: list[str]) -> None:
    """Keep repository tooling out of every production dependency graph."""
    def runtime_imports(path: Path) -> tuple[ImportRef, ...]:
        if path.is_relative_to(app):
            return imports(path, app)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        found: list[ImportRef] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.extend(ImportRef(alias.name, node.lineno) for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.append(ImportRef(node.module, node.lineno))
        return tuple(found)

    roots = [
        app / name for name in (
            "bootstrap", "capabilities", "http_api", "hosts",
            "modules",
        )
    ]
    roots.extend(
        repo / name
        for name in ("cockpit", "distribution", "external", "runner", "storage")
    )
    for root in roots:
        for path in _python_files(root):
            if "tests" in path.parts or "reference" in path.parts:
                continue
            for ref in runtime_imports(path):
                if ref.name == "tools" or ref.name.startswith("tools."):
                    _add(errors, repo, path, ref, "runtime code imports repository tools")

    command_pattern = re.compile(
        r"(?:/one-creator/tools/|\$\{?[A-Za-z_][A-Za-z0-9_]*\}?/tools/|"
        r"(?:python3?|bash|sh)\b[^#]*(?:\btools[./]|/tools/))"
    )
    command_roots = (
        repo / "cockpit", repo / "distribution" / "lifecycle", repo / "ops",
        repo / "runner", repo / "storage",
    )
    for root in command_roots:
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix not in {".sh", ".yaml", ".yml"}:
                continue
            if "tests" in path.parts or path.name.startswith("selftest"):
                continue
            for line, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if text.lstrip().startswith("#"):
                    continue
                if command_pattern.search(text):
                    errors.append(
                        f"{path.relative_to(repo)}:{line}: production command executes repository tools"
                    )


def _cycle(edges: set[tuple[str, str]]) -> list[str] | None:
    graph: dict[str, set[str]] = {}
    for source, target in edges:
        graph.setdefault(source, set()).add(target)
        graph.setdefault(target, set())
    visiting: set[str] = set()
    visited: set[str] = set()
    stack: list[str] = []

    def visit(node: str) -> list[str] | None:
        if node in visiting:
            start = stack.index(node)
            return stack[start:] + [node]
        if node in visited:
            return None
        visiting.add(node)
        stack.append(node)
        for target in sorted(graph.get(node, ())):
            found = visit(target)
            if found:
                return found
        stack.pop()
        visiting.remove(node)
        visited.add(node)
        return None

    for node in sorted(graph):
        found = visit(node)
        if found:
            return found
    return None


def _load_dispositions(repo: Path) -> dict[str, dict]:
    path = repo / "tools/architecture/contracts/oc_app/disposition.yaml"
    if not path.exists():
        return {}
    value = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {str(item.get("path")): item for item in value.get("items", ())}


def _check_legacy(repo: Path, app: Path, errors: list[str]) -> int:
    dispositions = _load_dispositions(repo)
    count = 0
    for name in sorted(LEGACY_TOP_LEVEL):
        path = app / name
        if not path.exists():
            continue
        count += 1
        ledger_path = f"oc_app/{name}"
        item = dispositions.get(ledger_path)
        if item is None:
            errors.append(f"{ledger_path}: legacy path has no disposition entry")
            continue
        missing = [key for key in ("owner", "action", "wave", "deletion_gate", "status") if not item.get(key)]
        if missing:
            errors.append(f"{ledger_path}: disposition entry missing {missing}")
        if item.get("status") == "complete":
            errors.append(f"{ledger_path}: retired top-level path reappeared after completion")
        if item.get("action") not in {"move", "refactor", "delete", "archive"}:
            errors.append(f"{ledger_path}: legacy path action must shrink it, got {item.get('action')!r}")
    return count


def check(repo: Path) -> tuple[list[str], dict[str, int]]:
    app = repo / "oc_app"
    errors: list[str] = []
    if not app.is_dir():
        return ([f"{app}: missing OC App package"], {})
    missing_roots = sorted(name for name in TARGET_TOP_LEVEL if not (app / name).exists())
    if missing_roots:
        errors.append(f"oc_app: missing target top-level paths {missing_roots}")
    edges = _check_module_imports(repo, app, errors)
    _check_capabilities(repo, app, errors)
    _check_outer_layers(repo, app, errors)
    _check_bootstrap(repo, app, errors)
    _check_runtime_tools(repo, app, errors)
    cycle = _cycle(edges)
    if cycle:
        errors.append("module dependency cycle: " + " -> ".join(cycle))
    legacy_count = _check_legacy(repo, app, errors)
    module_count = (
        sum(
            1 for path in (app / "modules").iterdir()
            if path.is_dir() and not path.name.startswith("__") and not _cache_only_module(path)
        )
        if (app / "modules").exists()
        else 0
    )
    return errors, {"modules": module_count, "edges": len(edges), "legacy_paths": legacy_count}


def self_test() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-architecture-") as temporary:
        repo = Path(temporary)
        app = repo / "oc_app"
        for name in TARGET_TOP_LEVEL:
            (app / name).mkdir(parents=True, exist_ok=True)
        for module in ("alpha", "beta"):
            for layer in MODULE_LAYERS:
                (app / "modules" / module / layer).mkdir(parents=True, exist_ok=True)
        bad = app / "modules/alpha/domain/bad.py"
        bad.write_text("from oc_app.modules.beta.adapters import Repo\n", encoding="utf-8")
        errors, _ = check(repo)
        if not any("cross-module" in error for error in errors):
            print("self-test FAILED: cross-module internal import was accepted")
            return 1
        bad.write_text("from oc_app.kernel import PermissionRequired\n", encoding="utf-8")
        errors, _ = check(repo)
        if errors:
            print("self-test FAILED: valid fixture was rejected")
            print("\n".join(errors))
            return 1
        cache = app / "modules/retired_cache/adapters/__pycache__"
        cache.mkdir(parents=True)
        (cache / "old.cpython-312.pyc").write_bytes(b"stale bytecode")
        errors, metrics = check(repo)
        if errors or metrics["modules"] != 2:
            print("self-test FAILED: cache-only retired module was treated as source")
            return 1
        live = cache.parent / "live.py"
        live.write_text("# A real source file must restore layout enforcement.\n", encoding="utf-8")
        errors, _ = check(repo)
        if not any("retired_cache" in error and "missing final layers" in error for error in errors):
            print("self-test FAILED: real source in a cached module bypassed layout enforcement")
            return 1
        live.unlink()
        ledger = repo / "tools/architecture/contracts/oc_app/disposition.yaml"
        ledger.parent.mkdir(parents=True)
        ledger.write_text(
            "items:\n"
            "- path: oc_app/domains\n"
            "  owner: modules\n"
            "  action: move\n"
            "  wave: 8\n"
            "  deletion_gate: retired\n"
            "  status: complete\n",
            encoding="utf-8",
        )
        retired = app / "domains"
        retired.mkdir()
        errors, _ = check(repo)
        if not any("reappeared after completion" in error for error in errors):
            print("self-test FAILED: completed legacy path was accepted")
            return 1
        retired.rmdir()
        runtime = repo / "distribution" / "run.py"
        runtime.parent.mkdir(parents=True)
        runtime.write_text("from tools.project import portfolio\n", encoding="utf-8")
        errors, _ = check(repo)
        if not any("runtime code imports repository tools" in error for error in errors):
            print("self-test FAILED: production dependency on tools was accepted")
            return 1
        runtime.write_text("", encoding="utf-8")
        command = repo / "storage" / "run.sh"
        command.parent.mkdir(parents=True)
        command.write_text('python3 "$REPO/tools/worker.py"\n', encoding="utf-8")
        errors, _ = check(repo)
        if not any("production command executes repository tools" in error for error in errors):
            print("self-test FAILED: production command under tools was accepted")
            return 1
    print("OC App architecture checker self-test: red and green fixtures pass")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    arguments = parser.parse_args(argv)
    if arguments.self_test:
        return self_test()
    errors, metrics = check(REPO)
    if errors:
        print("OC App target architecture: FAILED")
        print("\n".join(f"- {error}" for error in errors))
        return 1
    print(
        "OC App target architecture: PASS "
        f"({metrics['modules']} migrated module(s), {metrics['edges']} dependency edge(s), "
        f"{metrics['legacy_paths']} ledger-owned legacy path(s) remain)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
