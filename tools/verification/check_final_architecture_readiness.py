#!/usr/bin/env python3
"""Fail-closed gate for the OC App single-facade target architecture."""
from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

import yaml


REPO = Path(__file__).resolve().parents[2]
RETIRED_SERVICES = {"oc-private-edge", "oc-account-api", "oc-cockpit-backend", "oc-runner-relay"}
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
    for name in ("oc-prefect", "oc-kanboard"):
        if services.get(name, {}).get("ports"):
            failures.append(f"{name} publishes a host port")
    if services.get("oc-runner-hermes", {}).get("ports"):
        failures.append("outbound-only Runner publishes a host port")

    operational = [
        REPO / name for name in ("README.md", ".env.example", "docker-compose.yml", "cockpit",
                                 "distribution", "hands", "hermes", "oc_app", "ops", "substrate",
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

    failures.extend("Runner must be REST-outbound-only: " + item for item in
                    imports_under(REPO / "hands" / "runner", {"oc_app", "oc_adapter"}))
    if not (REPO / "oc_app" / "machine_api" / "runner.py").is_file():
        failures.append("OC App Runner facade missing")
    else:
        runner_http = (REPO / "oc_app" / "machine_api" / "runner.py").read_text(encoding="utf-8")
        if "/v1/runner/heartbeat" not in runner_http or '"activity_api", "beat"' not in runner_http:
            failures.append("Runner Activity heartbeat is not owned by the OC App facade")
    presence = REPO / "hands" / "runner" / "oc_runner" / "presence.py"
    if not presence.is_file():
        failures.append("outbound Runner presence reporter missing")
    runner_runtime = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in sorted((REPO / "hands" / "runner" / "oc_runner").rglob("*.py"))
        if "__pycache__" not in path.parts
    )
    for retired in ("Brain MCP", "brain_signal", "work_signal", "_work_next_args"):
        if retired in runner_runtime:
            failures.append(f"retired Runner protocol term remains: {retired}")
    if not (REPO / "oc_app" / "http_api" / "distribution.py").is_file():
        failures.append("OC App Distribution bootstrap facade missing")

    if failures:
        print("Final architecture readiness failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print("Final architecture readiness: single facade, internal engines and outbound-only Runner pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
