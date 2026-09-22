#!/usr/bin/env python3
"""One managed entry for planning, checking, applying and verifying OC runtime."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
from typing import Iterable
import urllib.error
import urllib.request

import yaml


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ops import generate_runtime  # noqa: E402
from ops import source_manager  # noqa: E402


ENVIRONMENTS = ROOT / "ops" / "environments"
STATE = ROOT / "ops" / ".state"


class DeployError(RuntimeError):
    pass


@dataclass(frozen=True)
class Project:
    id: str
    compose_files: tuple[Path, ...]
    profiles: tuple[str, ...]

    @property
    def project_name(self) -> str:
        return "one-creator" if self.id == "one-creator" else f"one-creator-{self.id}"


@dataclass(frozen=True)
class Plan:
    environment: str
    host_mode: str
    deployment_source: dict
    deployment_strategy: dict
    capacity: dict
    features: tuple[str, ...]
    projects: tuple[Project, ...]
    exclusions: tuple[dict, ...]
    functional_probes: tuple[dict, ...]
    source_ids: tuple[str, ...]
    required_env: tuple[str, ...]
    required_paths: tuple[str, ...]
    required_files: tuple[str, ...]
    managed_paths: tuple[str, ...]
    post_apply: tuple[str, ...]
    required_commands: tuple[str, ...]
    env_rules: dict
    managed_build_bases: tuple[dict, ...]


def _environment(name: str) -> dict:
    path = ENVIRONMENTS / f"{name}.yaml"
    if not path.is_file():
        raise DeployError(f"unknown environment: {name}")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _project(payload: dict) -> Project:
    project_id = str(payload.get("id") or "")
    files = tuple(ROOT / str(path) for path in payload.get("compose_files") or [])
    if not project_id or not files:
        raise DeployError(f"invalid deployment project: {payload!r}")
    for path in files:
        if not path.is_file():
            raise DeployError(f"missing Compose file for {project_id}: {path}")
    profiles = tuple(str(profile) for profile in payload.get("profiles") or [])
    if "test" in profiles:
        raise DeployError(f"test profile cannot enter production project: {project_id}")
    return Project(project_id, files, profiles)


def build_plan(environment: str, requested_features: Iterable[str]) -> Plan:
    selection = _environment(environment)
    host = selection.get("host") or {}
    host_mode = str(host.get("mode") or "converged")
    if host_mode not in {"converged", "dedicated"}:
        raise DeployError(f"unsupported host mode: {host_mode}")
    deployment = selection.get("deployment") or {}
    feature_specs = deployment.get("optional_features") or {}
    requested = {item for item in requested_features if item}
    if "all" in requested:
        requested = set(feature_specs)
    unknown = requested - set(feature_specs)
    if unknown:
        raise DeployError(f"unknown features: {', '.join(sorted(unknown))}")

    core_payload = dict(deployment.get("core_project") or {})
    core_files = list(core_payload.get("compose_files") or [])
    core_profiles = list(core_payload.get("profiles") or [])
    projects: list[Project] = []
    project_profiles: dict[str, list[str]] = {}
    source_ids = list(core_payload.get("source_ids") or [])
    required_env: list[str] = [str(item) for item in core_payload.get("required_env") or []]
    required_paths: list[str] = [str(item) for item in core_payload.get("required_paths") or []]
    required_files: list[str] = [str(item) for item in core_payload.get("required_files") or []]
    managed_paths: list[str] = [str(item) for item in core_payload.get("managed_paths") or []]
    for feature in sorted(requested):
        spec = feature_specs[feature] or {}
        source_ids.extend(spec.get("source_ids") or [])
        required_env.extend(str(item) for item in spec.get("required_env") or [])
        required_paths.extend(str(item) for item in spec.get("required_paths") or [])
        required_files.extend(str(item) for item in spec.get("required_files") or [])
        core_profiles.extend(spec.get("core_profiles") or [])
        for overlay in spec.get("core_overlays") or []:
            core_files.append(overlay["file"])
            core_profiles.extend(overlay.get("profiles") or [])
    core_payload["compose_files"] = list(dict.fromkeys(core_files))
    core_payload["profiles"] = list(dict.fromkeys(core_profiles))
    projects.append(_project(core_payload))

    for item in deployment.get("required_projects") or []:
        projects.append(_project(item))
        required_env.extend(str(value) for value in item.get("required_env") or [])
        required_paths.extend(str(value) for value in item.get("required_paths") or [])
        required_files.extend(str(value) for value in item.get("required_files") or [])
        managed_paths.extend(str(value) for value in item.get("managed_paths") or [])
    for feature in sorted(requested):
        for project_id, profiles in ((feature_specs[feature] or {}).get("project_profiles") or {}).items():
            project_profiles.setdefault(str(project_id), []).extend(str(item) for item in profiles)
        projects.extend(
            _project(item)
            for item in (feature_specs[feature] or {}).get("projects") or []
        )
    if project_profiles:
        revised: list[Project] = []
        for project in projects:
            extra = project_profiles.pop(project.id, [])
            revised.append(Project(
                project.id,
                project.compose_files,
                tuple(dict.fromkeys((*project.profiles, *extra))),
            ))
        if project_profiles:
            raise DeployError(
                "feature profiles reference unknown projects: "
                + ", ".join(sorted(project_profiles))
            )
        projects = revised
    ids = [project.id for project in projects]
    if len(ids) != len(set(ids)):
        raise DeployError("deployment plan contains duplicate project ids")
    return Plan(
        environment=environment,
        host_mode=host_mode,
        deployment_source=dict(host.get("deployment_source") or {}),
        deployment_strategy=dict(host.get("deployment_strategy") or {}),
        capacity=dict(host.get("capacity") or {}),
        features=tuple(sorted(requested)),
        projects=tuple(projects),
        exclusions=tuple(deployment.get("exclusions") or []),
        functional_probes=tuple(deployment.get("functional_probes") or []),
        source_ids=tuple(dict.fromkeys(str(item) for item in source_ids)),
        required_env=tuple(dict.fromkeys(required_env)),
        required_paths=tuple(dict.fromkeys(required_paths)),
        required_files=tuple(dict.fromkeys(required_files)),
        managed_paths=tuple(dict.fromkeys(managed_paths)),
        post_apply=tuple(str(item) for item in deployment.get("post_apply") or []),
        required_commands=tuple(str(item) for item in deployment.get("required_commands") or []),
        env_rules=dict(deployment.get("env_rules") or {}),
        managed_build_bases=tuple(deployment.get("managed_build_bases") or []),
    )


def _compose_prefix(
    project: Project, env_file: Path, *, project_name: str | None = None
) -> list[str]:
    command = [
        "docker", "compose", "--env-file", str(env_file),
        "-p", project_name or project.project_name,
    ]
    for path in project.compose_files:
        command.extend(("-f", str(path)))
    for profile in project.profiles:
        command.extend(("--profile", profile))
    return command


def _run(command: list[str], *, capture: bool = False) -> str:
    done = subprocess.run(
        command,
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=capture,
    )
    return done.stdout.strip() if capture else ""


def _render_plan(plan: Plan) -> dict:
    return {
        "schema": "oc.deploy-selection/1",
        "environment": plan.environment,
        "host_mode": plan.host_mode,
        "deployment_source": plan.deployment_source,
        "deployment_strategy": plan.deployment_strategy,
        "capacity": plan.capacity,
        "features": list(plan.features),
        "projects": [
            {
                "id": project.id,
                "project_name": project.project_name,
                "compose_files": [str(path.relative_to(ROOT)) for path in project.compose_files],
                "profiles": list(project.profiles),
            }
            for project in plan.projects
        ],
        "exclusions": list(plan.exclusions),
        "functional_probes": list(plan.functional_probes),
        "source_ids": list(plan.source_ids),
        "required_env": list(plan.required_env),
        "required_paths": list(plan.required_paths),
        "required_files": list(plan.required_files),
        "managed_paths": list(plan.managed_paths),
        "post_apply": list(plan.post_apply),
        "required_commands": list(plan.required_commands),
        "env_rules": plan.env_rules,
    }


def _service_models(plan: Plan) -> list[tuple[str, dict]]:
    outputs = generate_runtime.compile_environment(plan.environment)
    stack = yaml.safe_load(outputs[str(generate_runtime.OUTPUT)]) or {}
    core_profiles = set(plan.projects[0].profiles)
    services = [
        (f"core:{name}", spec)
        for name, spec in (stack.get("services") or {}).items()
        if not spec.get("profiles") or core_profiles.intersection(spec.get("profiles") or [])
    ]
    seen = {plan.projects[0].compose_files[0].resolve(), generate_runtime.OUTPUT.resolve()}
    for project in plan.projects:
        for path in project.compose_files:
            if path.resolve() in seen or path.name == "docker-compose.yml" and path.parent == ROOT:
                continue
            seen.add(path.resolve())
            payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            active_profiles = set(project.profiles)
            services.extend(
                (f"{project.id}:{name}", spec)
                for name, spec in (payload.get("services") or {}).items()
                if "test" not in (spec.get("profiles") or [])
                and (not spec.get("profiles") or active_profiles.intersection(spec.get("profiles") or []))
            )
    return services


def _floating_images(plan: Plan) -> list[str]:
    failures: list[str] = []
    for service, spec in _service_models(plan):
        image = str(spec.get("image") or "")
        if not image or spec.get("build") or image.startswith("one-creator/"):
            continue
        reference = image.rsplit("/", 1)[-1]
        if "@sha256:" in image:
            continue
        tag = reference.rsplit(":", 1)[1] if ":" in reference else ""
        if tag in ("", "latest", "stable"):
            failures.append(f"{service}={image}")
    return failures


GIB = 1024 ** 3


def _git_evidence(plan: Plan) -> dict:
    policy = plan.deployment_source
    remote = str(policy.get("remote") or "origin")
    branch = str(policy.get("branch") or "master")
    remote_ref = f"refs/remotes/{remote}/{branch}"
    head = _run(["git", "rev-parse", "HEAD"], capture=True)
    current_branch = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture=True)
    remote_head = _run(["git", "rev-parse", remote_ref], capture=True)
    dirty_lines = _run(
        ["git", "status", "--porcelain", "--untracked-files=normal"], capture=True
    ).splitlines()
    checks = {
        "branch": current_branch == branch,
        "remote_head": not policy.get("require_remote_head", True) or head == remote_head,
        "clean": not policy.get("require_clean", True) or not dirty_lines,
    }
    return {
        "mode": plan.host_mode,
        "branch": current_branch,
        "expected_branch": branch,
        "head": head,
        "remote_ref": remote_ref,
        "remote_head": remote_head,
        "dirty_paths": dirty_lines,
        "checks": checks,
        "ok": all(checks.values()),
    }


def _memory_total_bytes() -> int:
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        if line.startswith("MemTotal:"):
            return int(line.split()[1]) * 1024
    raise DeployError("cannot determine host memory from /proc/meminfo")


def _valid_deployment_receipt(plan: Plan) -> bool:
    path = STATE / "deployment-receipt.json"
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    selection = receipt.get("selection") or {}
    evidence = receipt.get("evidence") or []
    return bool(
        receipt.get("schema") == "oc.deployment-receipt/1"
        and (receipt.get("scope") or {}).get("mode", "full") == "full"
        and selection.get("environment") == plan.environment
        and evidence
        and all(item.get("ok") is True for item in evidence)
    )


def _capacity_evidence(plan: Plan, phase: str = "pre_replace") -> dict:
    policy = plan.capacity
    disk_path = Path(str(policy.get("disk_path") or "/"))
    usage = shutil.disk_usage(disk_path)
    if phase not in {
        "pre_replace", "post_replace", "pre_up", "targeted_build", "targeted_restart",
    }:
        raise DeployError(f"unsupported capacity phase: {phase}")
    disk_key = f"{phase}_minimum_free_gib"
    minimum_free_gib = float(policy.get(disk_key) or 0)
    recommended_free_gib = float(policy.get("recommended_free_gib") or minimum_free_gib)
    minimum_memory_gib = float(policy.get("minimum_memory_gib") or 0)
    minimum_cpu_count = int(policy.get("minimum_cpu_count") or 0)
    free_gib = usage.free / GIB
    memory_gib = _memory_total_bytes() / GIB
    cpu_count = os.cpu_count() or 0
    checks = {
        "disk": free_gib >= minimum_free_gib,
        "memory": memory_gib >= minimum_memory_gib,
        "cpu": cpu_count >= minimum_cpu_count,
    }
    return {
        "phase": phase,
        "disk_path": str(disk_path),
        "disk_free_gib": round(free_gib, 2),
        "disk_minimum_free_gib": minimum_free_gib,
        "disk_recommended_free_gib": recommended_free_gib,
        "memory_total_gib": round(memory_gib, 2),
        "memory_minimum_gib": minimum_memory_gib,
        "cpu_count": cpu_count,
        "cpu_minimum_count": minimum_cpu_count,
        "checks": checks,
        "ok": all(checks.values()),
    }


def _required_environment(plan: Plan) -> set[str]:
    required = set(plan.required_env)
    for _, spec in _service_models(plan):
        for match in generate_runtime.ENV_REF.finditer(yaml.safe_dump(spec)):
            name, operator = match.groups()
            if operator in (None, ":?", "?"):
                required.add(name)
    return required


def _environment_policy(plan: Plan, values: dict[str, str], required: set[str]) -> dict:
    missing = sorted(name for name in required if not values.get(name))
    placeholders = sorted(
        name for name in required
        if "example.com" in values.get(name, "").lower()
        or "/home/your-user" in values.get(name, "")
        or values.get(name, "").lower() in {"changeme", "replace-me"}
    )
    too_short = sorted(
        name for name, minimum in (plan.env_rules.get("minimum_lengths") or {}).items()
        if len(values.get(name, "")) < int(minimum)
    )
    invalid_hex = sorted(
        name for name, minimum_bytes in (plan.env_rules.get("hex_min_bytes") or {}).items()
        if len(values.get(name, "")) < int(minimum_bytes) * 2
        or len(values.get(name, "")) % 2
        or not re.fullmatch(r"[0-9a-fA-F]+", values.get(name, ""))
    )
    invalid_credentials: list[str] = []
    recipient_ref = values.get("OC_MESSAGE_RECIPIENT_REF", "")
    if recipient_ref and not re.fullmatch(
        r"principal://[A-Za-z0-9][A-Za-z0-9_.:@-]{0,127}",
        recipient_ref,
    ):
        invalid_credentials.append(
            "OC_MESSAGE_RECIPIENT_REF -> canonical principal:// reference"
        )
    team_token = values.get("OC_TEAM_TOKEN", "")
    if team_token:
        try:
            token_entries = json.loads(values.get("OC_APP_TOKENS_JSON", "{}"))
        except (TypeError, ValueError):
            token_entries = None
        entry = token_entries.get(team_token) if isinstance(token_entries, dict) else None
        claims = entry.get("claims") if isinstance(entry, dict) else None
        scopes = entry.get("scopes") if isinstance(entry, dict) else None
        permissions = claims.get("permissions") if isinstance(claims, dict) else None
        if (
            not isinstance(entry, dict)
            or not isinstance(claims, dict)
            or claims.get("credential_kind") != "hand"
            or not isinstance(scopes, list)
            or "oc:mcp" not in scopes
            or not isinstance(permissions, list)
            or "team.optimize" not in permissions
        ):
            invalid_credentials.append("OC_TEAM_TOKEN -> OC_APP_TOKENS_JSON Team Hand grant")
    cron_token = values.get("OC_CRON_TOKEN", "")
    if cron_token:
        try:
            token_entries = json.loads(values.get("OC_APP_TOKENS_JSON", "{}"))
        except (TypeError, ValueError):
            token_entries = None
        entry = token_entries.get(cron_token) if isinstance(token_entries, dict) else None
        claims = entry.get("claims") if isinstance(entry, dict) else None
        scopes = entry.get("scopes") if isinstance(entry, dict) else None
        permissions = claims.get("permissions") if isinstance(claims, dict) else None
        if (not isinstance(entry, dict) or not isinstance(claims, dict)
                or claims.get("credential_kind") != "hand"
                or not isinstance(scopes, list) or "oc:mcp" not in scopes
                or not isinstance(permissions, list) or "team.optimize" not in permissions):
            invalid_credentials.append("OC_CRON_TOKEN -> OC_APP_TOKENS_JSON Cron Hand grant")
    notebook_token = values.get("OC_NOTEBOOK_TOKEN", "")
    if notebook_token:
        try:
            token_entries = json.loads(values.get("OC_APP_TOKENS_JSON", "{}"))
        except (TypeError, ValueError):
            token_entries = None
        entry = token_entries.get(notebook_token) if isinstance(token_entries, dict) else None
        claims = entry.get("claims") if isinstance(entry, dict) else None
        scopes = entry.get("scopes") if isinstance(entry, dict) else None
        contexture_select = claims.get("contexture_select") if isinstance(claims, dict) else None
        if (not isinstance(entry, dict) or not isinstance(claims, dict)
                or claims.get("credential_kind") != "hand"
                or not isinstance(scopes, list) or "oc:mcp" not in scopes
                or contexture_select != ["notebook", "team/notebook-editor"]):
            invalid_credentials.append(
                "OC_NOTEBOOK_TOKEN -> OC_APP_TOKENS_JSON Notebook Hand grant"
            )
    information_token = values.get("OC_INFORMATION_TOKEN", "")
    if information_token:
        try:
            token_entries = json.loads(values.get("OC_APP_TOKENS_JSON", "{}"))
        except (TypeError, ValueError):
            token_entries = None
        entry = token_entries.get(information_token) if isinstance(token_entries, dict) else None
        claims = entry.get("claims") if isinstance(entry, dict) else None
        scopes = entry.get("scopes") if isinstance(entry, dict) else None
        permissions = claims.get("permissions") if isinstance(claims, dict) else None
        contexture_select = claims.get("contexture_select") if isinstance(claims, dict) else None
        if (not isinstance(entry, dict) or not isinstance(claims, dict)
                or claims.get("credential_kind") != "hand"
                or not isinstance(scopes, list) or "oc:mcp" not in scopes
                or not isinstance(permissions, list) or "information.manage" not in permissions
                or contexture_select != [
                    "information", "team", "goal", "project", "work", "notebook", "memory"
                ]):
            invalid_credentials.append(
                "OC_INFORMATION_TOKEN -> OC_APP_TOKENS_JSON Information Hand grant"
            )
    producer_token = values.get("OC_MESSAGE_PRODUCER_TOKEN", "")
    if producer_token:
        try:
            token_entries = json.loads(values.get("OC_APP_TOKENS_JSON", "{}"))
        except (TypeError, ValueError):
            token_entries = None
        entry = token_entries.get(producer_token) if isinstance(token_entries, dict) else None
        claims = entry.get("claims") if isinstance(entry, dict) else None
        if (not isinstance(entry, dict) or not isinstance(claims, dict)
                or claims.get("credential_kind") != "producer"
                or claims.get("producer_id") != "idea_factory.daily"):
            invalid_credentials.append(
                "OC_MESSAGE_PRODUCER_TOKEN -> OC_APP_TOKENS_JSON Idea producer grant"
            )
    return {
        "missing": missing,
        "placeholders": placeholders,
        "too_short": too_short,
        "invalid_hex": invalid_hex,
        "invalid_credentials": invalid_credentials,
        "ok": not any((missing, placeholders, too_short, invalid_hex, invalid_credentials)),
    }


def readiness(plan: Plan, env_file: Path) -> dict:
    """Return a redacted, read-only deployment readiness report."""
    values = {**_dotenv(env_file), **os.environ}
    required = _required_environment(plan)
    env_status = {name: bool(values.get(name)) for name in sorted(required)}
    env_policy = _environment_policy(plan, values, required)
    required_paths = {
        raw: _host_path(raw, env_file).exists()
        for raw in plan.required_paths
    }
    required_files = {
        raw: _host_path(raw, env_file).is_file()
        for raw in plan.required_files
    }
    managed_paths = {
        raw: {
            "resolved": str(Path(_expand(raw, env_file)).expanduser()),
            "absolute": Path(_expand(raw, env_file)).expanduser().is_absolute(),
            "exists": Path(_expand(raw, env_file)).expanduser().exists(),
        }
        for raw in plan.managed_paths
    }
    git = _git_evidence(plan)
    capacity = _capacity_evidence(plan)
    ok = (
        env_file.is_file()
        and env_policy["ok"]
        and all(required_paths.values())
        and all(required_files.values())
        and all(item["absolute"] for item in managed_paths.values())
        and git["ok"]
        and capacity["ok"]
    )
    return {
        "schema": "oc.deployment-readiness/1",
        "environment": plan.environment,
        "host_mode": plan.host_mode,
        "env_file": {"path": str(env_file), "exists": env_file.is_file()},
        "environment_values_present": env_status,
        "environment_policy": env_policy,
        "required_paths": required_paths,
        "required_files": required_files,
        "managed_paths": managed_paths,
        "git": git,
        "capacity": capacity,
        "ok": ok,
    }


def preflight(
    plan: Plan, env_file: Path, *, offline: bool, require_sources: bool,
    capacity_phase: str = "pre_replace",
) -> None:
    locks = {lock.id: lock for lock in source_manager.load_locks(plan.environment)}
    unknown_sources = set(plan.source_ids) - set(locks)
    if unknown_sources:
        raise DeployError("deployment references unknown source locks: " + ", ".join(sorted(unknown_sources)))
    outputs = generate_runtime.compile_environment(plan.environment)
    stale = [
        path for path, content in outputs.items()
        if not Path(path).is_file() or Path(path).read_text(encoding="utf-8") != content
    ]
    if stale:
        raise DeployError("stale generated runtime artifacts: " + ", ".join(stale))
    if "omnigent" in plan.source_ids:
        agent_bundles = subprocess.run(
            [sys.executable, str(
                Path(__file__).resolve().parents[2]
                / "hands/providers/omnigent/materialize_agents.py"
            ), "--check"],
            cwd=ROOT, capture_output=True, text=True,
        )
        if agent_bundles.returncode != 0:
            detail = (agent_bundles.stdout + agent_bundles.stderr).strip()
            raise DeployError("stale Omnigent Agent bundles: " + detail)
    floating = _floating_images(plan)
    if floating:
        raise DeployError("floating production images: " + ", ".join(floating))
    if require_sources:
        for source_id in plan.source_ids:
            source_manager.validate_checkout(locks[source_id])
    if offline:
        return
    git = _git_evidence(plan)
    if not git["ok"]:
        failed = ", ".join(name for name, ok in git["checks"].items() if not ok)
        raise DeployError(
            f"deployment source policy failed ({failed}); deploy only from a clean "
            f"{git['remote_ref']} checkout"
        )
    capacity = _capacity_evidence(plan, phase=capacity_phase)
    if not capacity["ok"]:
        failed = ", ".join(name for name, ok in capacity["checks"].items() if not ok)
        raise DeployError(
            f"host capacity policy failed ({failed}); phase={capacity['phase']}, "
            f"disk_free={capacity['disk_free_gib']}GiB/"
            f"{capacity['disk_minimum_free_gib']}GiB, "
            f"memory={capacity['memory_total_gib']}GiB/"
            f"{capacity['memory_minimum_gib']}GiB, "
            f"cpu={capacity['cpu_count']}/{capacity['cpu_minimum_count']}"
        )
    if not shutil.which("docker"):
        raise DeployError("docker CLI is missing")
    missing_commands = [name for name in plan.required_commands if not shutil.which(name)]
    if missing_commands:
        raise DeployError("missing required host commands: " + ", ".join(missing_commands))
    _run(["docker", "info"], capture=True)
    _run(["docker", "compose", "version"], capture=True)
    if not env_file.is_file():
        raise DeployError(f"missing environment file: {env_file}")
    values = {**_dotenv(env_file), **os.environ}
    required = _required_environment(plan)
    policy = _environment_policy(plan, values, required)
    missing = policy["missing"]
    if missing:
        raise DeployError("missing required environment values: " + ", ".join(missing))
    placeholders = policy["placeholders"]
    if placeholders:
        raise DeployError("placeholder environment values: " + ", ".join(placeholders))
    too_short = policy["too_short"]
    if too_short:
        raise DeployError("environment values below minimum length: " + ", ".join(too_short))
    invalid_hex = policy["invalid_hex"]
    if invalid_hex:
        raise DeployError("environment values must be sufficiently long hex: " + ", ".join(invalid_hex))
    invalid_credentials = policy["invalid_credentials"]
    if invalid_credentials:
        raise DeployError("invalid cross-service credentials: " + ", ".join(invalid_credentials))
    missing_paths = [
        raw for raw in plan.required_paths
        if not _host_path(raw, env_file).exists()
    ]
    if missing_paths:
        raise DeployError("missing required host paths: " + ", ".join(missing_paths))
    missing_files = [
        raw for raw in plan.required_files
        if not _host_path(raw, env_file).is_file()
    ]
    if missing_files:
        raise DeployError("missing required host files: " + ", ".join(missing_files))
    invalid_managed_paths = [
        raw for raw in plan.managed_paths
        if not Path(_expand(raw, env_file)).expanduser().is_absolute()
    ]
    if invalid_managed_paths:
        raise DeployError("managed paths must be absolute: " + ", ".join(invalid_managed_paths))
    for project in plan.projects:
        _run([*_compose_prefix(project, env_file), "config", "--quiet"], capture=True)


def _parse_ps(raw: str) -> list[dict]:
    if not raw.strip():
        return []
    try:
        payload = json.loads(raw)
        return payload if isinstance(payload, list) else [payload]
    except json.JSONDecodeError:
        return [json.loads(line) for line in raw.splitlines() if line.strip()]


EXPANSION = re.compile(r"\$\{([A-Z][A-Z0-9_]*)(?:(:-|-|:\?|\?)([^}]*))?\}")


def _host_path(raw: str, env_file: Path) -> Path:
    path = Path(_expand(raw, env_file)).expanduser()
    return path if path.is_absolute() else ROOT / path


def _dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        values[name.strip()] = value.strip()
    return values


def _expand(value: str, env_file: Path) -> str:
    values = {**_dotenv(env_file), **os.environ}

    def replace(match: re.Match[str]) -> str:
        name, operator, operand = match.groups()
        present = name in values
        selected = values.get(name, "")
        if operator is None:
            return selected
        if operator == ":-":
            return selected if present and selected else operand
        if operator == "-":
            return selected if present else operand
        if operator == ":?" and (not present or not selected):
            raise DeployError(operand or f"{name} is required")
        if operator == "?" and not present:
            raise DeployError(operand or f"{name} is required")
        return selected

    return EXPANSION.sub(replace, value)


def _http_probe(probe: dict, env_file: Path) -> tuple[int, str]:
    url = _expand(str(probe["url"]), env_file)
    timeout = float(probe.get("timeout_seconds") or 8)
    if timeout <= 0 or timeout > 60:
        raise DeployError(
            f"functional probe {probe.get('id')!r} has invalid timeout_seconds"
        )
    headers = {
        str(name): _expand(str(value), env_file)
        for name, value in (probe.get("headers") or {}).items()
    }
    body = None
    if probe["kind"] == "mcp":
        headers.setdefault("Content-Type", "application/json")
        headers.setdefault("Accept", "application/json, text/event-stream")
        body = json.dumps({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "oc-deploy-probe", "version": "1"},
            },
        }).encode()
    request = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return response.status, url
    except urllib.error.HTTPError as error:
        return error.code, url


def functional_probe_evidence(plan: Plan, env_file: Path) -> list[dict]:
    evidence: list[dict] = []
    failures: list[str] = []
    project_ids = {project.id for project in plan.projects}
    for probe in plan.functional_probes:
        feature = probe.get("feature")
        if feature and feature not in plan.features:
            continue
        if probe.get("project") not in project_ids:
            continue
        probe_id = str(probe.get("id") or "")
        kind = str(probe.get("kind") or "")
        try:
            if kind in ("http", "mcp"):
                status, target = _http_probe(probe, env_file)
                ok = status in [int(item) for item in probe.get("statuses") or [200]]
                detail = f"HTTP {status} {target}"
            elif kind == "tcp":
                host = _expand(str(probe["host"]), env_file)
                port = int(probe["port"])
                timeout = float(probe.get("timeout_seconds") or 5)
                if timeout <= 0 or timeout > 60:
                    raise DeployError(
                        f"functional probe {probe_id!r} has invalid timeout_seconds"
                    )
                with socket.create_connection((host, port), timeout=timeout):
                    pass
                ok = True
                detail = f"TCP {host}:{port} connected"
            else:
                raise DeployError(f"unknown functional probe kind: {kind}")
        except (OSError, ValueError, urllib.error.URLError) as error:
            ok = False
            detail = str(error)
        evidence.append({
            "probe": probe_id,
            "project": probe.get("project"),
            "kind": kind,
            "ok": ok,
            "detail": detail,
        })
        if not ok:
            failures.append(f"{probe_id}: {detail}")
    if failures:
        raise DeployError("functional probes failed: " + "; ".join(failures))
    return evidence


def verify(plan: Plan, env_file: Path) -> list[dict]:
    evidence: list[dict] = []
    failures: list[str] = []
    for project in plan.projects:
        prefix = _compose_prefix(project, env_file)
        expected = set(_run([*prefix, "config", "--services"], capture=True).splitlines())
        rows = _parse_ps(_run([*prefix, "ps", "--all", "--format", "json"], capture=True))
        by_service = {str(row.get("Service")): row for row in rows}
        for service in sorted(expected):
            row = by_service.get(service) or {}
            state = str(row.get("State") or "missing").lower()
            health = str(row.get("Health") or "").lower()
            ok = state == "running" and health not in ("starting", "unhealthy")
            evidence.append({
                "project": project.id,
                "service": service,
                "container_id": row.get("ID") or None,
                "image": row.get("Image") or None,
                "state": state,
                "health": health or None,
                "ok": ok,
            })
            if not ok:
                failures.append(f"{project.id}/{service}: state={state}, health={health or 'none'}")
    if failures:
        raise DeployError("runtime verification failed: " + "; ".join(failures))
    evidence.extend(functional_probe_evidence(plan, env_file))
    return evidence


def _image_evidence(
    plan: Plan, env_file: Path, selected_images: Iterable[str] | None = None,
) -> list[dict]:
    references = set(selected_images or ())
    if not references:
        for project in plan.projects:
            references.update(
                item for item in _run(
                    [*_compose_prefix(project, env_file), "config", "--images"], capture=True
                ).splitlines()
                if item
            )
    if not references:
        return []
    payload = json.loads(_run(
        ["docker", "image", "inspect", *sorted(references)], capture=True
    ))
    return [
        {
            "id": item.get("Id"),
            "repo_tags": item.get("RepoTags") or [],
            "repo_digests": item.get("RepoDigests") or [],
        }
        for item in payload
    ]


def _write_receipt(
    plan: Plan, evidence: list[dict], image_evidence: list[dict] | None = None,
    targets: dict[str, tuple[str, ...]] | None = None,
    selected_images: tuple[str, ...] = (),
) -> Path:
    locks = {lock.id: lock for lock in source_manager.load_locks(plan.environment)}
    receipt = {
        "schema": "oc.deployment-receipt/1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "git_commit": _run(["git", "rev-parse", "HEAD"], capture=True),
        "scope": {
            "mode": "image" if selected_images else "full",
            "images": list(selected_images),
            "services": {
                project_id: list(services)
                for project_id, services in (targets or {}).items()
            },
        },
        "selection": _render_plan(plan),
        "sources": [
            {"id": locks[source_id].id, "commit": locks[source_id].commit}
            for source_id in plan.source_ids
        ],
        "images": image_evidence or [],
        "evidence": evidence,
    }
    STATE.mkdir(parents=True, exist_ok=True)
    path = STATE / (
        "image-deployment-receipt.json" if selected_images else "deployment-receipt.json"
    )
    path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _prepare_managed_paths(plan: Plan, env_file: Path) -> list[dict]:
    evidence: list[dict] = []
    for raw in plan.managed_paths:
        path = Path(_expand(raw, env_file)).expanduser()
        if not path.is_absolute():
            raise DeployError(f"managed path must be absolute: {raw}")
        path.mkdir(parents=True, exist_ok=True)
        evidence.append({"hook": "managed-path", "path": str(path), "ok": True})
    return evidence


def _reconcile_cron_schedules(plan: Plan, env_file: Path) -> dict:
    projects = {project.id: project for project in plan.projects}
    project = projects.get("one-creator")
    if project is None:
        raise DeployError("cron-schedules hook requires one-creator project")
    _run([
        *_compose_prefix(project, env_file), "exec", "-T",
        "--user", f"{os.getuid()}:{os.getgid()}", "cron-hermes",
        "/opt/hermes/.venv/bin/python",
        "/one-creator/hermes/instances/cron/system_jobs/reconcile.py",
    ])
    _run([
        *_compose_prefix(project, env_file), "exec", "-T", "oc-app",
        "python", "-m", "oc_app.modules.schedule.adapters.adopt_system_jobs",
        "--database", "/var/lib/one-creator/storage/state/oc.db",
    ])
    _run([
        *_compose_prefix(project, env_file), "exec", "-T", "hermes-agent",
        "/opt/hermes/.venv/bin/python",
        "/one-creator/hermes/instances/cron/retire_conversation_jobs.py",
    ])
    return {"hook": "cron-schedules", "ok": True}


def _post_apply(plan: Plan, env_file: Path) -> list[dict]:
    evidence: list[dict] = []
    for hook in plan.post_apply:
        if hook == "cron-schedules":
            evidence.append(_reconcile_cron_schedules(plan, env_file))
            continue
        elif hook == "host-cron":
            _run([
                sys.executable, str(ROOT / "ops" / "deploy" / "reconcile_host_cron.py"),
                "--env-file", str(env_file),
            ])
        else:
            raise DeployError(f"unsupported post-apply hook: {hook}")
        evidence.append({"hook": hook, "ok": True})
    return evidence


BASE_BUILD_IMAGES = (
    "one-creator/hermes-agent:base",
    "one-creator/hermes-webui:base",
)


def _replacement_mode(plan: Plan) -> dict:
    strategy = plan.deployment_strategy
    if strategy.get("mode") != "replace-before-build":
        raise DeployError(
            "unsupported deployment strategy: "
            + str(strategy.get("mode") or "missing")
        )
    if int(strategy.get("build_parallelism") or 0) != 1:
        raise DeployError(
            "replace-before-build currently requires build_parallelism=1"
        )
    return strategy


def _prune_build_cache(plan: Plan, phase: str) -> list[dict]:
    if not _replacement_mode(plan).get("prune_build_cache"):
        return []
    _run(["docker", "builder", "prune", "--all", "--force"])
    return [{
        "hook": "build-cache-prune", "phase": phase,
        "scope": "host-buildkit-cache", "volumes_removed": False, "ok": True,
    }]


def _local_build_images(plan: Plan, env_file: Path) -> set[str]:
    references = set(BASE_BUILD_IMAGES)
    references.update(
        str(item) for item in plan.deployment_strategy.get("reclaim_images") or []
    )
    for project in plan.projects:
        payload = json.loads(_run(
            [*_compose_prefix(project, env_file), "config", "--format", "json"],
            capture=True,
        ))
        for service_name, service in (payload.get("services") or {}).items():
            if not service.get("build"):
                continue
            references.add(
                str(service.get("image") or f"{project.project_name}-{service_name}")
            )
    return references


def _serial_build_services(
    project: Project, env_file: Path, seen: set[str] | None = None,
) -> list[str]:
    """Return one service for each distinct local image build.

    Compose delegates a multi-service build to Bake when available.  Compose's
    global ``--parallel 1`` does not serialize Bake targets, so low-capacity
    hosts must invoke each target separately.  Several services intentionally
    share an identical image/build definition; building one representative
    avoids doing the same work twice.
    """
    payload = json.loads(_run(
        [*_compose_prefix(project, env_file), "config", "--format", "json"],
        capture=True,
    ))
    selected: list[str] = []
    signatures = seen if seen is not None else set()
    for service_name, service in sorted((payload.get("services") or {}).items()):
        build = service.get("build")
        if not build:
            continue
        signature = json.dumps(
            {"image": service.get("image"), "build": build},
            sort_keys=True,
            separators=(",", ":"),
        )
        if signature in signatures:
            continue
        signatures.add(signature)
        selected.append(str(service_name))
    return selected


def _remove_image_if_present(reference: str) -> dict:
    done = subprocess.run(
        ["docker", "image", "rm", reference],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    return {
        "hook": "replace-image",
        "image": reference,
        "removed": done.returncode == 0,
        # An absent or still-shared image is safe: Docker refuses to remove a
        # layer used by another container, and the subsequent build can reuse it.
        "ok": True,
    }


def _replace_before_build(plan: Plan, env_file: Path) -> list[dict]:
    strategy = _replacement_mode(plan)
    legacy = strategy.get("legacy_compose_projects") or {}
    projects = {project.id: project for project in plan.projects}
    unknown = set(legacy) - set(projects)
    if unknown:
        raise DeployError(
            "legacy Compose projects reference unknown project ids: "
            + ", ".join(sorted(unknown))
        )

    # Resolve every build image before downtime, while the generated Compose
    # configuration has already passed preflight validation.
    local_images = _local_build_images(plan, env_file)
    evidence: list[dict] = []
    for project in reversed(plan.projects):
        for legacy_name in legacy.get(project.id) or []:
            _run([
                *_compose_prefix(project, env_file, project_name=str(legacy_name)),
                "down",
            ])
            evidence.append({
                "hook": "replace-down", "project": str(legacy_name),
                "volumes_removed": False, "ok": True,
            })
        _run([
            *_compose_prefix(project, env_file),
            "down",
        ])
        evidence.append({
            "hook": "replace-down", "project": project.project_name,
            "volumes_removed": False, "ok": True,
        })

    evidence.extend(_remove_image_if_present(reference) for reference in sorted(local_images))
    _run(["docker", "image", "prune", "--force"])
    evidence.append({
        "hook": "replace-prune", "scope": "dangling-images",
        "volumes_removed": False, "ok": True,
    })
    evidence.extend(_prune_build_cache(plan, "post-replace"))
    capacity = _capacity_evidence(plan, phase="post_replace")
    evidence.append({"hook": "post-replace-capacity", **capacity})
    if not capacity["ok"]:
        raise DeployError(
            "host capacity remains insufficient after managed runtime replacement; "
            f"disk_free={capacity['disk_free_gib']}GiB/"
            f"{capacity['disk_minimum_free_gib']}GiB"
        )
    return evidence


def _build_and_up(plan: Plan, env_file: Path, wait_seconds: int) -> list[dict]:
    parallelism = int(_replacement_mode(plan)["build_parallelism"])
    evidence: list[dict] = []
    prefixes: list[tuple[Project, list[str]]] = []
    seen_builds: set[str] = set()
    for project in plan.projects:
        prefix = _compose_prefix(project, env_file)
        prefixes.append((project, prefix))
        services = _serial_build_services(project, env_file, seen_builds)
        for service in services:
            _run([*prefix, "build", service])
            evidence.append({
                "hook": "compose-build", "project": project.project_name,
                "service": service, "parallelism": parallelism, "ok": True,
            })

    # BuildKit can consume all free space even though the tagged runtime images
    # themselves fit.  Release its reproducible cache before any container needs
    # writable startup space (notably Hermes WebUI's source staging and uv cache).
    _run(["docker", "image", "prune", "--force"])
    evidence.append({
        "hook": "pre-up-prune", "scope": "dangling-images",
        "volumes_removed": False, "ok": True,
    })
    evidence.extend(_prune_build_cache(plan, "pre-up"))
    capacity = _capacity_evidence(plan, phase="pre_up")
    evidence.append({"hook": "pre-up-capacity", **capacity})
    if not capacity["ok"]:
        raise DeployError(
            "host capacity is insufficient to start the built runtime; "
            f"disk_free={capacity['disk_free_gib']}GiB/"
            f"{capacity['disk_minimum_free_gib']}GiB"
        )

    for project, prefix in prefixes:
        _run([
            *prefix, "--parallel", str(parallelism),
            "up", "-d", "--no-build",
            "--wait", "--wait-timeout", str(wait_seconds),
        ])
        evidence.append({
            "hook": "compose-up", "project": project.project_name,
            "parallelism": parallelism, "ok": True,
        })
    return evidence


def _requested_images(raw_images: Iterable[str]) -> tuple[str, ...]:
    selected: list[str] = []
    for raw_group in raw_images:
        selected.extend(
            item.strip() for item in str(raw_group).split(",") if item.strip()
        )
    return tuple(dict.fromkeys(selected))


def _image_targets(
    plan: Plan, env_file: Path, selected_images: tuple[str, ...],
) -> dict[str, tuple[str, ...]]:
    """Resolve image references to every managed Compose consumer.

    Images are the public deployment unit. Project and service names remain an
    internal implementation detail so callers cannot accidentally update only
    part of a shared runtime artifact.
    """
    consumers: dict[str, list[tuple[str, str]]] = {}
    for project in plan.projects:
        payload = json.loads(_run(
            [*_compose_prefix(project, env_file), "config", "--format", "json"],
            capture=True,
        ))
        for service, spec in sorted((payload.get("services") or {}).items()):
            image = str(spec.get("image") or "")
            if image:
                consumers.setdefault(image, []).append((project.id, str(service)))

    unknown = [image for image in selected_images if image not in consumers]
    if unknown:
        raise DeployError(
            "unknown --image target(s): " + ", ".join(unknown)
            + "; use the exact image reference declared by Compose"
        )

    targets: dict[str, list[str]] = {}
    for image in selected_images:
        for project_id, service in consumers[image]:
            targets.setdefault(project_id, []).append(service)
    return {
        project_id: tuple(dict.fromkeys(services))
        for project_id, services in targets.items()
    }


def _image_build_and_up(
    plan: Plan, env_file: Path, targets: dict[str, tuple[str, ...]],
    selected_images: tuple[str, ...], wait_seconds: int, *, acquire: bool,
    force_recreate: bool = False,
) -> list[dict]:
    evidence: list[dict] = []
    specs: dict[str, list[tuple[Project, str, dict]]] = {
        image: [] for image in selected_images
    }
    for project in plan.projects:
        services = targets.get(project.id)
        if not services:
            continue
        prefix = _compose_prefix(project, env_file)
        payload = json.loads(_run([*prefix, "config", "--format", "json"], capture=True))
        for service in services:
            spec = (payload.get("services") or {}).get(service) or {}
            image = str(spec.get("image") or "")
            if image not in specs:
                raise DeployError(
                    f"resolved service {project.id}:{service} does not consume a selected image"
                )
            specs[image].append((project, service, spec))

    # Acquire each selected artifact exactly once before replacing any consumer.
    # Multiple consumers may declare the same build, but conflicting definitions
    # for one tag would make the image target non-deterministic and are rejected.
    if acquire:
        for image in selected_images:
            candidates = specs[image]
            build_candidates = [item for item in candidates if item[2].get("build")]
            signatures = {
                json.dumps(item[2]["build"], sort_keys=True, separators=(",", ":"))
                for item in build_candidates
            }
            if len(signatures) > 1:
                raise DeployError(
                    f"image {image!r} has conflicting Compose build definitions"
                )
            project, service, _ = (build_candidates or candidates)[0]
            prefix = _compose_prefix(project, env_file)
            action = "build" if build_candidates else "pull"
            _run([*prefix, action, service])
            evidence.append({
                "hook": f"image-{action}", "image": image,
                "project": project.project_name, "service": service, "ok": True,
            })

    for project in plan.projects:
        services = targets.get(project.id)
        if not services:
            continue
        prefix = _compose_prefix(project, env_file)
        up_command = [
            *prefix, "up", "-d", "--no-build", "--no-deps",
            "--wait", "--wait-timeout", str(wait_seconds),
        ]
        if force_recreate:
            up_command.append("--force-recreate")
        _run([*up_command, *services])
        evidence.extend(
            {
                "hook": "image-up",
                "image": next(
                    image for image, rows in specs.items()
                    if any(row[0].id == project.id and row[1] == service for row in rows)
                ),
                "project": project.project_name,
                "service": service,
                "dependencies_touched": False,
                "force_recreate": force_recreate,
                "ok": True,
            }
            for service in services
        )
    return evidence


def _image_base_builds(
    plan: Plan, selected_images: tuple[str, ...],
) -> list[dict]:
    """Build only managed bases required by the selected service images.

    An image deployment must not replace the whole runtime merely because a
    selected image has a pinned upstream base. The running containers retain
    their current image IDs; only selected services are recreated later.
    """
    locks = {lock.id: lock for lock in source_manager.load_locks(plan.environment)}
    evidence: list[dict] = []
    seen: set[str] = set()
    for raw in plan.managed_build_bases:
        consumer_image = str(raw.get("consumer_image") or "")
        base_image = str(raw.get("base_image") or "")
        source_id = str(raw.get("source_id") or "")
        if consumer_image not in selected_images:
            continue
        if not base_image or source_id not in locks:
            raise DeployError(f"invalid managed build base for {consumer_image!r}")
        signature = f"{base_image}\0{source_id}"
        if signature in seen:
            continue
        seen.add(signature)
        source = source_manager.materialize(locks[source_id])
        _run(["docker", "build", "-t", base_image, str(source)])
        evidence.append({
            "hook": "image-base-build", "consumer_image": consumer_image,
            "base_image": base_image, "source_id": source_id, "ok": True,
        })
    return evidence


def _verify_targets(
    plan: Plan, env_file: Path, targets: dict[str, tuple[str, ...]],
) -> list[dict]:
    evidence: list[dict] = []
    failures: list[str] = []
    for project in plan.projects:
        services = targets.get(project.id)
        if not services:
            continue
        prefix = _compose_prefix(project, env_file)
        rows = _parse_ps(_run([*prefix, "ps", "--all", "--format", "json"], capture=True))
        by_service = {str(row.get("Service")): row for row in rows}
        for service in services:
            row = by_service.get(service) or {}
            state = str(row.get("State") or "missing").lower()
            health = str(row.get("Health") or "").lower()
            ok = state == "running" and health not in ("starting", "unhealthy")
            evidence.append({
                "project": project.id, "service": service,
                "container_id": row.get("ID") or None,
                "image": row.get("Image") or None,
                "state": state, "health": health or None, "ok": ok,
            })
            if not ok:
                failures.append(f"{project.id}/{service}: state={state}, health={health or 'none'}")
    if failures:
        raise DeployError("image runtime verification failed: " + "; ".join(failures))
    return evidence


def apply_images(
    plan: Plan, env_file: Path, wait_seconds: int,
    selected_images: tuple[str, ...], targets: dict[str, tuple[str, ...]], *, acquire: bool,
    force_recreate: bool = False,
) -> Path:
    locks = {lock.id: lock for lock in source_manager.load_locks(plan.environment)}
    for source_id in plan.source_ids:
        lock = locks[source_id]
        source_manager.fetch_checkout(lock)
        source_manager.materialize(lock)
    outputs = generate_runtime.compile_environment(plan.environment)
    for raw, content in outputs.items():
        path = Path(raw)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    evidence = _prepare_managed_paths(plan, env_file)
    if acquire:
        evidence.extend(_image_base_builds(plan, selected_images))
    evidence.extend(_image_build_and_up(
        plan, env_file, targets, selected_images, wait_seconds, acquire=acquire,
        force_recreate=force_recreate,
    ))
    evidence.extend(_verify_targets(plan, env_file, targets))
    if "cron-hermes" in targets.get("one-creator", ()):
        evidence.append(_reconcile_cron_schedules(plan, env_file))
    return _write_receipt(
        plan, evidence, _image_evidence(plan, env_file, selected_images),
        targets=targets, selected_images=selected_images,
    )


def apply_all(plan: Plan, env_file: Path, wait_seconds: int) -> Path:
    locks = {lock.id: lock for lock in source_manager.load_locks(plan.environment)}
    for source_id in plan.source_ids:
        lock = locks[source_id]
        source_manager.fetch_checkout(lock)
        source_manager.materialize(lock)
    outputs = generate_runtime.compile_environment(plan.environment)
    for raw, content in outputs.items():
        path = Path(raw)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    evidence = _prepare_managed_paths(plan, env_file)
    evidence.extend(_replace_before_build(plan, env_file))

    agent = locks["hermes-agent"]
    webui = locks["hermes-webui"]
    _run(["docker", "build", "-t", "one-creator/hermes-agent:base", str(source_manager.materialize(agent))])
    _run(["docker", "build", "-t", "one-creator/hermes-webui:base", str(source_manager.materialize(webui))])
    if "happy-relay" in plan.features:
        happy = locks["happy"]
        happy_source = source_manager.materialize(happy)
        _run(["docker", "build", "-t", "one-creator/happy-server:v3", str(happy_source)])
    evidence.extend(_build_and_up(plan, env_file, wait_seconds))
    evidence.extend(verify(plan, env_file))
    evidence.extend(_post_apply(plan, env_file))
    evidence.extend(verify(plan, env_file))
    _run(["docker", "image", "prune", "--force"])
    evidence.append({
        "hook": "post-apply-prune", "scope": "dangling-images",
        "volumes_removed": False, "ok": True,
    })
    evidence.extend(_prune_build_cache(plan, "post-apply"))
    return _write_receipt(plan, evidence, _image_evidence(plan, env_file))


def _features(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("plan", "readiness", "preflight", "verify", "apply"))
    parser.add_argument("--environment", default="core")
    parser.add_argument("--features", default="")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--require-sources", action="store_true")
    parser.add_argument("--confirm-apply", action="store_true")
    parser.add_argument(
        "--image", action="append", default=[], metavar="IMAGE",
        help="publish every consumer of an exact Compose image; repeat or comma-separate",
    )
    parser.add_argument(
        "--all", action="store_true",
        help="explicitly replace and publish the entire selected environment",
    )
    parser.add_argument(
        "--skip-build", action="store_true",
        help="with --image, use the existing local image without build or pull",
    )
    parser.add_argument(
        "--force-recreate", action="store_true",
        help="with --image, replace all consumers even when Compose sees no change",
    )
    parser.add_argument("--wait-seconds", type=int, default=300)
    args = parser.parse_args()
    try:
        plan = build_plan(args.environment, _features(args.features))
        selected_images = _requested_images(args.image)
        if args.all and selected_images:
            raise DeployError("choose either --image or --all, not both")
        targets = (
            _image_targets(plan, args.env_file, selected_images)
            if selected_images else {}
        )
        if args.skip_build and not selected_images:
            raise DeployError("--skip-build requires --image")
        if args.force_recreate and not selected_images:
            raise DeployError("--force-recreate requires --image")
        capacity_phase = (
            "targeted_restart" if selected_images and args.skip_build
            else "targeted_build" if selected_images
            else "pre_replace"
        )
        if args.command == "plan":
            rendered = _render_plan(plan)
            rendered["scope"] = {
                "mode": "image" if selected_images else "full" if args.all else "unselected",
                "images": list(selected_images),
                "services": {key: list(value) for key, value in targets.items()},
            }
            print(json.dumps(rendered, ensure_ascii=False, indent=2))
        elif args.command == "readiness":
            report = readiness(plan, args.env_file)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            if not report["ok"]:
                return 1
        elif args.command == "preflight":
            preflight(
                plan, args.env_file, offline=args.offline,
                require_sources=args.require_sources, capacity_phase=capacity_phase,
            )
            print(f"Preflight: PASS ({plan.environment}, features={','.join(plan.features) or 'none'})")
        elif args.command == "verify":
            evidence = (
                _verify_targets(plan, args.env_file, targets)
                if selected_images else verify(plan, args.env_file)
            )
            print(f"Runtime verification: PASS ({len(evidence)} services)")
        else:
            if not args.confirm_apply:
                raise DeployError("apply requires --confirm-apply")
            if not selected_images and not args.all:
                raise DeployError("apply requires --image IMAGE; use --all only for explicit full convergence")
            preflight(
                plan, args.env_file, offline=False, require_sources=False,
                capacity_phase=capacity_phase,
            )
            receipt = apply_images(
                plan, args.env_file, args.wait_seconds, selected_images, targets,
                acquire=not args.skip_build,
                force_recreate=args.force_recreate,
            ) if selected_images else apply_all(plan, args.env_file, args.wait_seconds)
            print(f"Deployment: PASS; receipt={receipt}")
        return 0
    except (DeployError, source_manager.SourceError, subprocess.CalledProcessError, OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
