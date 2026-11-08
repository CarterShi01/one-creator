"""Stable plans and result models for ContextOctopus instance placement."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

PLAN_SCHEMA = "contextoctopus.deployment-plan/1"
DOCTOR_SCHEMA = "contextoctopus.deployment-doctor/1"
TARGETS = ("local", "recommended-cloud", "existing-server")


@dataclass(frozen=True)
class Requirement:
    minimum: int
    recommended: int
    unit: str


@dataclass(frozen=True)
class DeploymentPlan:
    target: str
    instance_root: Path
    placement: str
    ingress: str
    agent_connection: str
    operating_systems: tuple[str, ...]
    architectures: tuple[str, ...]
    cpu: Requirement
    memory: Requirement
    disk: Requirement
    required_ports: tuple[tuple[str, int], ...]
    observed_ports: tuple[tuple[str, int], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": PLAN_SCHEMA,
            "product": "ContextOctopus",
            "profile": "personal",
            "target": self.target,
            "instance_root": str(self.instance_root),
            "placement": self.placement,
            "ingress": self.ingress,
            "agent_connection": self.agent_connection,
            "requirements": {
                "operating_systems": list(self.operating_systems),
                "architectures": list(self.architectures),
                "cpu": asdict(self.cpu),
                "memory": asdict(self.memory),
                "disk": asdict(self.disk),
                "required_ports": [
                    {"host": host, "port": port} for host, port in self.required_ports
                ],
                "observed_ports": [
                    {"host": host, "port": port} for host, port in self.observed_ports
                ],
                "docker_engine_minimum": "24.0",
                "docker_compose_minimum": "2.24",
            },
            "data_authority": "private-instance",
            "official_account": "optional-pairing",
            "included_lifecycle": [
                "install",
                "status",
                "doctor",
                "update",
                "rollback-when-data-compatible",
                "backup",
                "isolated-restore",
                "connect-agent",
            ],
            "steps": [
                "doctor",
                "install",
                "first-run-owner",
                "connect-agent",
                "use",
            ],
            "release": {
                "status": "not-supplied",
                "reason": "release-input-required",
                "detail": (
                    "Select a verified signed Personal release. A placement plan "
                    "does not establish public release availability."
                ),
            },
        }


@dataclass(frozen=True)
class Check:
    id: str
    status: str
    summary: str
    observed: Any = None
    expected: Any = None
    remediation: str | None = None

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        return {key: value for key, value in result.items() if value is not None}


def default_instance_root(target: str, home: Path) -> Path:
    if target == "local":
        return home / ".contextoctopus" / "instance"
    return Path("/opt/contextoctopus")


def build_plan(target: str, instance_root: Path) -> DeploymentPlan:
    if target not in TARGETS:
        raise ValueError(f"unknown deployment target: {target}")
    if not instance_root.is_absolute():
        raise ValueError("instance root must be absolute")
    if instance_root == Path("/"):
        raise ValueError("instance root cannot be the filesystem root")

    common = {
        "instance_root": instance_root,
        "architectures": ("amd64", "arm64"),
        "cpu": Requirement(2, 4, "logical-cores"),
        "memory": Requirement(8, 16, "GiB"),
        "disk": Requirement(20, 40, "GiB-free"),
    }
    if target == "local":
        return DeploymentPlan(
            target=target,
            placement="this-computer",
            ingress="loopback-only",
            agent_connection="same-machine-distribution",
            # Native Windows lacks the POSIX ownership/lock contract. The
            # supported Windows route runs this Linux installer inside WSL2.
            operating_systems=("linux", "darwin"),
            required_ports=(("127.0.0.1", 8787),),
            observed_ports=(("127.0.0.1", 8787),),
            **common,
        )
    if target == "recommended-cloud":
        return DeploymentPlan(
            target=target,
            placement="new-user-owned-cloud-host",
            ingress="managed-host-https-to-loopback-edge",
            agent_connection="remote-distribution",
            operating_systems=("linux",),
            required_ports=(("0.0.0.0", 80), ("0.0.0.0", 443)),
            # The signed release probes the same loopback edge on every
            # placement. Only 443 is remotely reachable on this target.
            observed_ports=(("127.0.0.1", 8787),),
            **common,
        )
    return DeploymentPlan(
        target=target,
        placement="existing-user-owned-server",
        ingress="existing-https-edge-or-approved-private-network",
        agent_connection="remote-distribution",
        operating_systems=("linux",),
        # Existing ingress may already own 80/443; it is observed, not required free.
        required_ports=(),
        observed_ports=(("127.0.0.1", 8787),),
        **common,
    )
