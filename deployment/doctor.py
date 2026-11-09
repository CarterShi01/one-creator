"""Read-only host checks for all ContextOctopus deployment paths."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import socket
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from deployment.compose import COMPOSE_PROJECT
from deployment.docker_environment import local_docker_environment
from deployment.instance import InstanceError, inspect_instance
from deployment.model import DOCTOR_SCHEMA, Check, DeploymentPlan
from deployment.platforms import normalize_architecture
from deployment.providers.digitalocean_ingress import (
    DigitalOceanIngressError,
    prepared_receipt_digest,
    validate_prepared_ingress_receipt,
)

Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]
GIB = 1024 ** 3


def _run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
        env=local_docker_environment(),
    )


def _safe_run(runner: Runner, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    try:
        return runner(command)
    except (OSError, subprocess.SubprocessError):
        return subprocess.CompletedProcess(command, 1, "", "")


def _machine() -> str:
    return normalize_architecture(platform.machine())


def _memory_bytes() -> int | None:
    system = platform.system().lower()
    if system == "linux":
        try:
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
        except (OSError, ValueError, IndexError):
            return None
    if system == "darwin":
        done = _run(("sysctl", "-n", "hw.memsize"))
        if done.returncode == 0:
            try:
                return int(done.stdout.strip())
            except ValueError:
                return None
    if system == "windows":
        try:
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("length", ctypes.c_ulong),
                    ("memory_load", ctypes.c_ulong),
                    ("total_physical", ctypes.c_ulonglong),
                    ("available_physical", ctypes.c_ulonglong),
                    ("total_page_file", ctypes.c_ulonglong),
                    ("available_page_file", ctypes.c_ulonglong),
                    ("total_virtual", ctypes.c_ulonglong),
                    ("available_virtual", ctypes.c_ulonglong),
                    ("available_extended_virtual", ctypes.c_ulonglong),
                ]

            status = MemoryStatus()
            status.length = ctypes.sizeof(status)
            windows_loader = "windll"
            windows = getattr(ctypes, windows_loader)
            if windows.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.total_physical)
        except (AttributeError, OSError):
            return None
    return None


def _existing_parent(path: Path) -> Path:
    current = path
    while not current.exists() and current != current.parent:
        current = current.parent
    return current


def _port_is_free(host: str, port: int) -> bool:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as candidate:
        candidate.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            candidate.bind((host, port))
        except OSError:
            return False
    return True


def _version(value: str) -> tuple[int, ...]:
    match = re.search(r"(?:^|[^0-9])(\d+)\.(\d+)(?:\.(\d+))?", value)
    if not match:
        return ()
    return tuple(int(part) for part in match.groups(default="0"))


def _compose_project_names(value: str) -> set[str]:
    try:
        document = json.loads(value)
        rows = document if isinstance(document, list) else [document]
    except json.JSONDecodeError:
        try:
            rows = [json.loads(line) for line in value.splitlines() if line.strip()]
        except json.JSONDecodeError:
            return set()
    if not all(isinstance(row, dict) for row in rows):
        return set()
    return {
        str(row.get("Name") or row.get("name"))
        for row in rows
        if row.get("Name") or row.get("name")
    }


def _capacity_check(
    check_id: str,
    value: float | None,
    minimum: int,
    recommended: int,
    unit: str,
    remediation: str,
) -> Check:
    if value is None:
        return Check(check_id, "fail", f"Could not determine {check_id}.", expected={
            "minimum": minimum, "recommended": recommended, "unit": unit,
        }, remediation=remediation)
    if value < minimum:
        return Check(check_id, "fail", f"{check_id} is below the minimum.", value, {
            "minimum": minimum, "recommended": recommended, "unit": unit,
        }, remediation)
    status = "pass" if value >= recommended else "warn"
    summary = (
        f"{check_id} meets the recommended size."
        if status == "pass"
        else f"{check_id} meets the minimum but not the recommended size."
    )
    return Check(check_id, status, summary, value, {
        "minimum": minimum, "recommended": recommended, "unit": unit,
    }, None if status == "pass" else remediation)


GRAPH_STORE = Path("data") / "oc" / "state" / "graph" / "runtime"


def _graph_store_check(instance_root: Path) -> Check:
    """The managed Runtime graph journal (Storage Catalog oc.runtime-graph).

    Personal binds ``<instance>/data/oc`` as the OC storage root, so the graph
    store lives at ``data/oc/state/graph/runtime``. Absent is fine: the OC
    service seeds an empty store once on first start. Present must be a real,
    writable directory (the journal has a single owner and appends records).
    """
    store = instance_root / GRAPH_STORE
    expected = "absent (seeded on first start) or a writable real directory"
    if not store.exists() and not store.is_symlink():
        return Check("managed-graph-store", "pass", "Managed Team graph store will be seeded on first start.",
                     "absent", expected)
    unsafe = store.is_symlink() or not store.is_dir() or not os.access(store, os.R_OK | os.W_OK | os.X_OK)
    return Check(
        "managed-graph-store", "fail" if unsafe else "pass",
        "Managed Team graph store is not a writable real directory." if unsafe
        else "Managed Team graph store is a writable directory.",
        str(store), expected,
        "Restore the store from backup or fix its ownership; never replace it with a link." if unsafe else None,
    )


def run_doctor(
    plan: DeploymentPlan,
    *,
    runner: Runner = _run,
    port_checker: Callable[[str, int], bool] = _port_is_free,
    release_available: bool = False,
    release_reason: str | None = None,
    managed_ingress: dict | None = None,
) -> dict:
    """Return a redacted report. No check mutates host or instance state."""
    checks: list[Check] = []
    system = platform.system().lower()
    machine = _machine()
    checks.append(Check(
        "operating-system",
        "pass" if system in plan.operating_systems else "fail",
        "Operating system is supported." if system in plan.operating_systems else "Operating system is unsupported for this target.",
        system,
        list(plan.operating_systems),
        None if system in plan.operating_systems else "Choose a supported host or use the local Docker Desktop path.",
    ))
    checks.append(Check(
        "architecture",
        "pass" if machine in plan.architectures else "fail",
        "CPU architecture is supported." if machine in plan.architectures else "CPU architecture is unsupported.",
        machine,
        list(plan.architectures),
        None if machine in plan.architectures else "Use an amd64 or arm64 host.",
    ))

    cpu_count = os.cpu_count()
    checks.append(_capacity_check(
        "cpu", cpu_count, plan.cpu.minimum, plan.cpu.recommended, plan.cpu.unit,
        "Choose a host with more CPU cores.",
    ))
    memory = _memory_bytes()
    memory_gib = None if memory is None else round(memory / GIB, 2)
    checks.append(_capacity_check(
        "memory", memory_gib, plan.memory.minimum, plan.memory.recommended, plan.memory.unit,
        "Choose a host with more memory for the ContextOctopus service containers.",
    ))

    parent = _existing_parent(plan.instance_root)
    try:
        free_gib = round(shutil.disk_usage(parent).free / GIB, 2)
    except OSError:
        free_gib = None
    checks.append(_capacity_check(
        "disk", free_gib, plan.disk.minimum, plan.disk.recommended, plan.disk.unit,
        "Free disk space or choose a larger data volume.",
    ))

    unsafe_root = (
        plan.instance_root == Path("/")
        or plan.instance_root.is_symlink()
        or (plan.instance_root.exists() and not plan.instance_root.is_dir())
    )
    checks.append(Check(
        "instance-root",
        "fail" if unsafe_root else "pass",
        "Instance root is a safe directory target." if not unsafe_root else "Instance root is unsafe.",
        str(plan.instance_root),
        "absolute non-root directory without a symlink at the final component",
        None if not unsafe_root else "Choose a dedicated absolute directory.",
    ))
    checks.append(Check(
        "instance-root-parent",
        "pass" if os.access(parent, os.W_OK | os.X_OK) else "fail",
        "Instance root parent is writable." if os.access(parent, os.W_OK | os.X_OK) else "Instance root parent is not writable by this user.",
        str(parent),
        "writable existing parent",
        None if os.access(parent, os.W_OK | os.X_OK) else "Choose a writable root or run the documented privileged bootstrap.",
    ))
    checks.append(_graph_store_check(plan.instance_root))
    if plan.instance_root.exists() and plan.instance_root.is_dir():
        entries = list(plan.instance_root.iterdir())
        marker = plan.instance_root / "state" / "instance.json"
        if marker.is_file():
            try:
                owned_instance = inspect_instance(plan.instance_root)
            except InstanceError:
                owned_instance = None
            resumable = (
                owned_instance is not None
                and owned_instance["target"] == plan.target
                and owned_instance["current_release_id"] is None
            )
            checks.append(Check(
                "instance-root-ownership",
                "warn" if resumable else "fail",
                (
                    "An incomplete owned install can be resumed."
                    if resumable
                    else "A managed instance already owns this root."
                ),
                "resumable-owned-install" if resumable else "managed-instance-present",
                "absent or an owned install without a current release",
                (
                    "Retry the same signed install to resume from its retained private state."
                    if resumable
                    else "Use status or update for the existing instance; choose another root for a new instance."
                ),
            ))
        elif entries:
            checks.append(Check(
                "instance-root-ownership",
                "fail",
                "The instance root contains unowned material.",
                {"entry_count": len(entries)},
                "empty or absent",
                "Choose a dedicated empty root; the installer will not delete or adopt these files.",
            ))

    docker_path = shutil.which("docker")
    checks.append(Check(
        "docker-cli",
        "pass" if docker_path else "fail",
        "Docker CLI is installed." if docker_path else "Docker CLI is missing.",
        docker_path or "missing",
        "docker command in PATH",
        None if docker_path else "Install Docker Engine or Docker Desktop from the official Docker packages.",
    ))
    if docker_path:
        engine = _safe_run(runner, (docker_path, "version", "--format", "{{.Server.Version}}"))
        engine_version = engine.stdout.strip() if engine.returncode == 0 else "unavailable"
        engine_ok = engine.returncode == 0 and _version(engine_version) >= (24, 0, 0)
        checks.append(Check(
            "docker-engine",
            "pass" if engine_ok else "fail",
            "Docker Engine is reachable and supported." if engine_ok else "Docker Engine is unavailable or too old.",
            engine_version,
            ">=24.0",
            None if engine_ok else "Start or upgrade Docker, then ensure this user can access the daemon.",
        ))
        compose = _safe_run(runner, (docker_path, "compose", "version", "--short"))
        compose_version = compose.stdout.strip() if compose.returncode == 0 else "unavailable"
        compose_ok = compose.returncode == 0 and _version(compose_version) >= (2, 24, 0)
        checks.append(Check(
            "docker-compose",
            "pass" if compose_ok else "fail",
            "Docker Compose is supported." if compose_ok else "Docker Compose is unavailable or too old.",
            compose_version,
            ">=2.24",
            None if compose_ok else "Install or upgrade the Docker Compose v2 plugin.",
        ))
        projects = _safe_run(runner, (docker_path, "compose", "ls", "--format", "json"))
        project_names = _compose_project_names(projects.stdout) if projects.returncode == 0 else set()
        collision = COMPOSE_PROJECT in project_names
        checks.append(Check(
            "compose-project-name",
            "fail" if projects.returncode != 0 or collision else "pass",
            (
                "The ContextOctopus Compose project name is available."
                if projects.returncode == 0 and not collision
                else "The ContextOctopus Compose project name cannot be safely claimed."
            ),
            {
                "existing_project_count": len(project_names),
                "contextoctopus_present": collision,
            },
            f"no existing {COMPOSE_PROJECT} project",
            (
                None
                if projects.returncode == 0 and not collision
                else "Inspect the existing Compose project; never rename, stop or adopt it automatically."
            ),
        ))

    for host, port in plan.observed_ports:
        available = port_checker(host, port)
        checks.append(Check(
            f"port-{port}",
            "pass" if available else "fail",
            f"Internal port {port} is available." if available else f"Internal port {port} is already in use.",
            "available" if available else "in-use",
            f"{host}:{port} available",
            None if available else "Stop the conflicting service or select a future supported port override.",
        ))
    for host, port in plan.required_ports:
        if (host, port) in plan.observed_ports:
            continue
        available = port_checker(host, port)
        checks.append(Check(
            f"ingress-port-{port}",
            "pass" if available else "fail",
            f"Ingress port {port} is available." if available else f"Ingress port {port} is already in use.",
            "available" if available else "in-use",
            f"{host}:{port} available",
            None if available else "Resolve the conflict before the recommended-cloud installer manages ingress.",
        ))
    if plan.target == "recommended-cloud":
        try:
            ingress = validate_prepared_ingress_receipt(managed_ingress)
            ingress_observation = {
                "schema": ingress["schema"],
                "public_origin": ingress["public_origin"],
                "receipt_sha256": prepared_receipt_digest(ingress),
            }
            ingress_error = None
        except DigitalOceanIngressError as error:
            ingress_observation = "missing-or-invalid"
            ingress_error = str(error)
        checks.append(Check(
            "managed-ingress",
            "pass" if ingress_error is None else "fail",
            (
                "The DigitalOcean managed ingress is prepared and fresh."
                if ingress_error is None
                else "The DigitalOcean managed ingress is not prepared."
            ),
            ingress_observation,
            "fresh owner-private contextoctopus.managed-ingress-prepared/1 receipt",
            (
                None
                if ingress_error is None
                else "Run the Marketplace first-login ingress preparation, then retry."
            ),
        ))
    elif managed_ingress is not None:
        checks.append(Check(
            "managed-ingress",
            "fail",
            "Managed cloud ingress cannot be applied to this placement.",
            "unexpected",
            "absent outside recommended-cloud",
            "Remove the managed ingress receipt for this placement.",
        ))
    if plan.target == "existing-server":
        occupied = [port for port in (80, 443) if not port_checker("0.0.0.0", port)]
        checks.append(Check(
            "existing-ingress",
            "warn" if occupied else "pass",
            (
                "An existing ingress may be reused; the installer must not replace it."
                if occupied else "No existing HTTP ingress was detected."
            ),
            {"occupied_ports": occupied},
            "existing ingress is allowed and remains user-owned",
            "Review the generated reverse-proxy snippet before changing the existing edge." if occupied else None,
        ))

    release_state = "trusted" if release_available else (release_reason or "not-supplied")
    checks.append(Check(
        "personal-release",
        "pass" if release_available else "fail",
        (
            "A trusted Personal release was supplied."
            if release_available
            else "No trusted Personal release was supplied."
        ),
        release_state,
        "trusted signed contextoctopus.release/1",
        (
            None
            if release_available
            else "Acquire or select a Personal release, then rerun doctor with --release-dir."
        ),
    ))

    failures = [check.id for check in checks if check.status == "fail"]
    warnings = [check.id for check in checks if check.status == "warn"]
    host_failures = [item for item in failures if item != "personal-release"]
    return {
        "schema": DOCTOR_SCHEMA,
        "product": "ContextOctopus",
        "profile": "personal",
        "target": plan.target,
        "instance_root": str(plan.instance_root),
        "read_only": True,
        "host_ready": not host_failures,
        "install_ready": not failures,
        "failures": failures,
        "warnings": warnings,
        "checks": [check.to_dict() for check in checks],
    }


def as_json(report: dict) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
