#!/usr/bin/env python3
"""Fail-closed gate for the OC App single-facade target architecture."""
from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path
import sys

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
        volumes = {str(value) for value in services["oc-app"].get("volumes") or []}
        source_packages = {"automation", "distribution", "hands", "hermes", "storage", "substrate"}
        missing_mounts = sorted(
            f"./{name}:/one-creator/{name}:ro" for name in source_packages
            if f"./{name}:/one-creator/{name}:ro" not in volumes
        )
        if missing_mounts:
            failures.append(f"oc-app imported source packages are not mounted read-only: {missing_mounts}")
        environment = {str(value) for value in services["oc-app"].get("environment") or []}
        for required in {
            "OC_HANDS_PROVIDER=omnigent",
            "OC_OMNIGENT_INTERNAL_URL=http://omnigent-server:8000",
        }:
            if required not in environment:
                failures.append(f"oc-app Omnigent provider configuration is missing: {required}")
        if "omnigent-server" not in (services["oc-app"].get("depends_on") or {}):
            failures.append("oc-app does not wait for the Omnigent provider")
    for name in ("oc-prefect", "oc-kanboard"):
        if services.get(name, {}).get("ports"):
            failures.append(f"{name} publishes a host port")
    if "oc-runner-hermes" in services:
        failures.append("retired OC Runner service remains declared")
    for name in ("omnigent-postgres", "omnigent-server"):
        if name not in services:
            failures.append(f"required Omnigent core service is missing: {name}")
        elif services[name].get("profiles"):
            failures.append(f"required Omnigent core service cannot be profile-optional: {name}")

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

    if (REPO / "hands" / "runner").exists():
        failures.append("retired in-house Runner package remains")
    for required in (REPO / "automation" / "prefect_flows.py",
                     REPO / "hands" / "task_sessions" / "application.py"):
        if not required.is_file():
            failures.append(f"Task automation seam missing: {required.relative_to(REPO)}")
    if not (REPO / "oc_app" / "http_api" / "distribution.py").is_file():
        failures.append("OC App Distribution bootstrap facade missing")
    image_recipe = (REPO / "distribution/package/oc_app/Dockerfile").read_text(
        encoding="utf-8"
    )
    if "COPY vendor/omnigent/omnigent /one-creator/vendor/omnigent/omnigent" not in image_recipe:
        failures.append("oc-app image lacks the official Omnigent auth refresh package")
    oc_app_runtime = (REPO / "oc_app/runtime/compose.yaml").read_text(encoding="utf-8")
    if "PYTHONPATH=/one-creator:/one-creator/vendor/omnigent:/opt/contexture" not in oc_app_runtime:
        failures.append("oc-app runtime cannot import the packaged Omnigent auth implementation")
    materializer = subprocess.run(
        [sys.executable, str(
            REPO / "hands/providers/omnigent/materialize_agents.py"
        ), "--check"],
        cwd=REPO, capture_output=True, text=True,
    )
    if materializer.returncode != 0:
        failures.append("Omnigent Agent materialization is stale: " + (
            materializer.stdout + materializer.stderr
        ).strip())
    generated_agents = sorted(
        (REPO / ".gen/omnigent/agents").glob("*/config.yaml")
    )
    for config_path in generated_agents:
        agent_config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        bundle = config_path.parent.name
        instructions = config_path.parent / str(agent_config.get("instructions") or "")
        if not instructions.is_file():
            failures.append(f"materialized Omnigent Agent {bundle} lacks instructions")
        oc_agent_mcp = ((agent_config.get("tools") or {}).get("oc-app") or {})
        if (oc_agent_mcp.get("type") != "mcp"
                or oc_agent_mcp.get("url") != "${OC_AGENT_MCP_URL}"):
            failures.append(f"materialized Omnigent Agent {bundle} lacks the OC MCP connection")
        authorization = (oc_agent_mcp.get("headers") or {}).get("Authorization")
        if authorization != "Bearer ${OC_AGENT_MCP_TOKEN}":
            failures.append(
                f"materialized Omnigent Agent {bundle} lacks its injected Hand credential"
            )
        sandbox = ((agent_config.get("os_env") or {}).get("sandbox") or {})
        read_paths = {str(path) for path in sandbox.get("read_paths") or ()}
        write_paths = {str(path) for path in sandbox.get("write_paths") or ()}
        if read_paths & write_paths:
            failures.append(
                f"materialized Omnigent Agent {bundle} overlays writable paths as read-only"
            )
    omnigent_runtime = (
        REPO / "hands/providers/omnigent/compose.yaml"
    ).read_text(encoding="utf-8")
    for variable in ("OC_AGENT_MCP_URL=", "OC_AGENT_MCP_TOKEN="):
        if variable not in omnigent_runtime:
            failures.append(f"Omnigent runtime does not inject {variable.rstrip('=')}")
    automation_runtime = yaml.safe_load((
        REPO / "automation/runtime/compose.yaml"
    ).read_text(encoding="utf-8"))
    automation_services = automation_runtime.get("services") or {}
    prefect_server = automation_services.get("oc-prefect") or {}
    prefect_environment = "\n".join(prefect_server.get("environment") or ())
    if "PREFECT_API_DATABASE_CONNECTION_URL=postgresql+asyncpg://" not in prefect_environment:
        failures.append("Prefect Server still uses the SQLite development database")
    if "oc-prefect-postgres" not in automation_services:
        failures.append("Task automation lacks its Prefect PostgreSQL service")
    operations_runbook = (
        REPO / "docs/runbooks/omnigent-pi-hy3-operations.md"
    ).read_text(encoding="utf-8")
    if "OMNIGENT_RUNNER_ENV_PASSTHROUGH=OC_AGENT_MCP_URL,OC_AGENT_MCP_TOKEN" not in operations_runbook:
        failures.append("registered Agent runbook omits the Host-to-Runner MCP credential seam")

    if failures:
        print("Final architecture readiness failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print("Final architecture readiness: single facade and Task/Prefect/Omnigent chain pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
