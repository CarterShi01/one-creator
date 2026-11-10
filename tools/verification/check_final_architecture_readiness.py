#!/usr/bin/env python3
"""Fail-closed gate for the OC App single-facade target architecture."""
from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

import yaml


REPO = Path(__file__).resolve().parents[2]
RETIRED_SERVICES = {
    "oc-private-edge", "oc-account-api", "oc-cockpit-backend", "oc-runner-relay",
    "omnigent-postgres", "omnigent-server", "oc-prefect", "oc-prefect-postgres", "oc-work-automation",
}
RETIRED_ENV_PREFIXES = ("OC_HANDS_PROVIDER=", "OC_OMNIGENT_", "OC_RUNTIME_PUBLIC_URL=",
                        "OC_WEB_WORKBENCH_ORIGIN=", "PREFECT_", "OC_AUTOMATION_")
RETIRED_PACKAGES = ("automation/", "hands/control/", "hands/task_sessions/", "hands/providers/")
RETIRED_VARS = re.compile(r"\b(?:OC_APP_MCP_URL|OC_DISTRIBUTION_URL|OC_COCKPIT_BACKEND_URL)\b")
RETIRED_PORTS = re.compile(r"(?<!\d)(?:8940|8941|8948|8949|8950|8970)(?!\d)")
TEXT_SUFFIXES = {".py", ".ts", ".js", ".mjs", ".sh", ".yaml", ".yml", ".json"}


def tracked() -> list[str]:
    return subprocess.run(
        ["git", "ls-files"], cwd=REPO, check=True, capture_output=True, text=True,
    ).stdout.splitlines()


def imports_under(root: Path, banned: set[str]) -> list[str]:
    failures: list[str] = []
    for path in sorted(root.rglob("*.py")):
        if {"tests", "__pycache__"}.intersection(path.parts):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            module = ""
            if isinstance(node, ast.ImportFrom):
                module = node.module or ""
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".", 1)[0] in banned:
                        failures.append(f"{path.relative_to(REPO)}:{node.lineno}: import {alias.name}")
            if module.split(".", 1)[0] in banned:
                failures.append(f"{path.relative_to(REPO)}:{node.lineno}: import {module}")
    return failures


def main() -> int:
    files = tracked()
    failures: list[str] = []
    retired_paths = [path for path in files if path.startswith("core_edge/") or path.startswith("cockpit/backend/")]
    if retired_paths:
        failures.append("retired Host paths tracked: " + ", ".join(retired_paths[:8]))

    compose = yaml.safe_load((REPO / "docker-compose.yml").read_text(encoding="utf-8")) or {}
    services = dict(compose.get("services") or {})
    for included in compose.get("include") or []:
        relative = included.get("path") if isinstance(included, dict) else included
        included_doc = yaml.safe_load((REPO / str(relative)).read_text(encoding="utf-8")) or {}
        services.update(included_doc.get("services") or {})
    leaked_services = sorted(RETIRED_SERVICES.intersection(services))
    if leaked_services:
        failures.append(f"retired services declared: {leaked_services}")
    if "oc-app" not in services:
        failures.append("oc-app service missing")
    else:
        ports = [str(value) for value in services["oc-app"].get("ports") or []]
        if len(ports) != 1 or "8932:8932" not in ports[0]:
            failures.append(f"oc-app must publish the sole facade on 8932: {ports}")
        volumes = {str(value) for value in services["oc-app"].get("volumes") or []}
        source_packages = {"distribution", "hands", "storage", "substrate"}
        missing_mounts = sorted(
            f"./{name}:/one-creator/{name}:ro" for name in source_packages
            if f"./{name}:/one-creator/{name}:ro" not in volumes
        )
        if missing_mounts:
            failures.append(f"oc-app imported source packages are not mounted read-only: {missing_mounts}")
        environment = [str(value) for value in services["oc-app"].get("environment") or []]
        retired_environment = sorted(
            value.split("=", 1)[0] for value in environment if value.startswith(RETIRED_ENV_PREFIXES)
        )
        if retired_environment:
            failures.append(f"oc-app declares retired runtime configuration: {retired_environment}")
        retired_dependencies = sorted(RETIRED_SERVICES.intersection(services["oc-app"].get("depends_on") or {}))
        if retired_dependencies:
            failures.append(f"oc-app waits for retired services: {retired_dependencies}")
    if "oc-runner-hermes" in services:
        failures.append("retired OC Runner service remains declared")

    operational = [
        REPO / name for name in ("README.md", ".env.example", "docker-compose.yml", "cockpit",
                                 "distribution", "hands", "oc_app", "ops", "substrate",
                                 "storage", "tools")
    ]
    for root in operational:
        candidates = [root] if root.is_file() else root.rglob("*")
        for path in candidates:
            relative = path.relative_to(REPO).as_posix()
            if (relative not in files or not path.is_file()
                    or path.resolve() == Path(__file__).resolve()
                    or path.suffix not in TEXT_SUFFIXES
                    or {"__pycache__", ".gen", "node_modules", "tests"}.intersection(path.parts)):
                continue
            body = path.read_text(encoding="utf-8", errors="replace")
            if RETIRED_VARS.search(body):
                failures.append(f"retired endpoint variable in {path.relative_to(REPO)}")
            if RETIRED_PORTS.search(body):
                failures.append(f"retired application port in {path.relative_to(REPO)}")

    if (REPO / "hands" / "runner").exists():
        failures.append("retired in-house Runner package remains")
    retired_sources = sorted({prefix for prefix in RETIRED_PACKAGES
                              for path in files
                              if path.startswith(prefix) and (REPO / path).exists()})
    if retired_sources:
        failures.append(f"retired Agent runtime packages remain tracked: {retired_sources}")
    if not (REPO / "oc_app" / "http_api" / "distribution.py").is_file():
        failures.append("OC App Distribution bootstrap facade missing")

    if failures:
        print("Final architecture readiness failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print("Final architecture readiness: single facade passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
