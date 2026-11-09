"""Isolated Personal restore runtime and minimum product business probes."""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from deployment.config import load_config
from deployment.docker_environment import local_docker_environment
from deployment.openviking_bootstrap import load_openviking_client
from deployment.personal_first_run import load_personal_secrets
from deployment.release import Release
from ops.recovery.orchestrator import (
    load_config as load_recovery_config,
)
from ops.recovery.orchestrator import (
    load_openviking_destination,
    load_openviking_sources,
    openviking_destination_challenge,
)
from ops.recovery.orchestrator import (
    status as recovery_status,
)

CANDIDATE_SCHEMA = "contextoctopus.personal-restore-candidate/1"
_OPERATION_ID = re.compile(r"[0-9a-f]{32}")
_ENVIRONMENT_NAME = re.compile(r"[A-Z][A-Z0-9_]{0,127}")
_MAX_OUTPUT_BYTES = 1024 * 1024
_MAX_CONFIG_FILE_BYTES = 16 * 1024 * 1024
_MAX_CONFIG_TREE_BYTES = 64 * 1024 * 1024

Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]


class PersonalRestoreError(RuntimeError):
    """The isolated Personal runtime cannot prove product usability."""


def _run(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
        timeout=300,
        env=local_docker_environment(),
    )


def _invoke(
    runner: Runner,
    command: Sequence[str],
    cwd: Path,
    failure: str,
    *,
    allow_missing: bool = False,
) -> subprocess.CompletedProcess[str]:
    try:
        result = runner(command, cwd)
    except (OSError, subprocess.SubprocessError) as error:
        raise PersonalRestoreError(failure) from error
    if (
        len(result.stdout.encode(errors="replace")) > _MAX_OUTPUT_BYTES
        or len(result.stderr.encode(errors="replace")) > _MAX_OUTPUT_BYTES
        or result.returncode != 0 and not allow_missing
    ):
        raise PersonalRestoreError(failure)
    return result


def _directory(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as error:
        raise PersonalRestoreError("candidate-directory-unavailable") from error
    if not (
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.geteuid()
        and stat.S_IMODE(info.st_mode) == 0o700
    ):
        raise PersonalRestoreError("candidate-directory-unsafe")


def _mkdir(path: Path) -> None:
    if path.exists() or path.is_symlink():
        _directory(path)
        return
    try:
        path.mkdir(mode=0o700)
    except OSError as error:
        raise PersonalRestoreError("candidate-directory-cannot-be-created") from error
    _directory(path)


def _write_private(path: Path, payload: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(path, 0o600, follow_symlinks=False)
    except OSError as error:
        raise PersonalRestoreError("candidate-private-file-cannot-be-created") from error


def _write_docker_environment(path: Path, environment: dict[str, str]) -> None:
    """Write Docker CLI env-file syntax; quotes are literal in this format."""
    lines = []
    for name in sorted(environment):
        value = environment[name]
        if not _ENVIRONMENT_NAME.fullmatch(name) or not isinstance(value, str):
            raise PersonalRestoreError("candidate-environment-invalid")
        if any(character in value for character in ("\0", "\n", "\r")):
            raise PersonalRestoreError("candidate-environment-invalid")
        lines.append(f"{name}={value}\n")
    _write_private(path, "".join(lines).encode())


def _copy_config_tree(source: Path, target: Path) -> None:
    _directory(source)
    _mkdir(target)
    total = 0
    for base, directories, files in os.walk(source, topdown=True, followlinks=False):
        base_path = Path(base)
        relative = base_path.relative_to(source)
        destination = target / relative
        _directory(base_path)
        for name in directories:
            child = base_path / name
            try:
                info = child.lstat()
            except OSError as error:
                raise PersonalRestoreError("candidate-config-unreadable") from error
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid():
                raise PersonalRestoreError("candidate-config-unsafe")
            _mkdir(destination / name)
        for name in files:
            child = base_path / name
            try:
                info = child.lstat()
            except OSError as error:
                raise PersonalRestoreError("candidate-config-unreadable") from error
            if not (
                stat.S_ISREG(info.st_mode)
                and info.st_uid == os.geteuid()
                and info.st_nlink == 1
                and info.st_size <= _MAX_CONFIG_FILE_BYTES
            ):
                raise PersonalRestoreError("candidate-config-unsafe")
            total += info.st_size
            if total > _MAX_CONFIG_TREE_BYTES:
                raise PersonalRestoreError("candidate-config-too-large")
            try:
                payload = child.read_bytes()
            except OSError as error:
                raise PersonalRestoreError("candidate-config-unreadable") from error
            if len(payload) != info.st_size:
                raise PersonalRestoreError("candidate-config-changed")
            _write_private(destination / name, payload)


def _mount(source: Path, target: str, *, readonly: bool = False) -> str:
    value = str(source)
    if not source.is_absolute() or "," in value or any(ord(character) < 32 for character in value):
        raise PersonalRestoreError("candidate-mount-path-unsafe")
    suffix = ",readonly" if readonly else ""
    return f"type=bind,src={value},dst={target}{suffix}"


def _images(release: Release) -> dict[str, str]:
    rows = {row["name"]: row["reference"] for row in release.images}
    if set(rows) != {"edge", "oc-app", "kanboard", "openviking"}:
        raise PersonalRestoreError("candidate-requires-full-personal-release")
    return rows


def _container_document(
    docker: Path,
    name: str,
    repository_root: Path,
    runner: Runner,
) -> dict[str, Any]:
    result = _invoke(
        runner,
        (str(docker), "inspect", name),
        repository_root,
        "candidate-container-inspection-failed",
    )
    try:
        rows = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise PersonalRestoreError("candidate-container-inspection-invalid") from error
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise PersonalRestoreError("candidate-container-inspection-invalid")
    return rows[0]


def _wait_healthy(
    docker: Path,
    name: str,
    repository_root: Path,
    runner: Runner,
    *,
    timeout_seconds: int = 180,
) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        document = _container_document(docker, name, repository_root, runner)
        state = document.get("State")
        if not isinstance(state, dict) or state.get("Running") is not True:
            raise PersonalRestoreError("candidate-container-stopped")
        health = state.get("Health")
        status = health.get("Status") if isinstance(health, dict) else None
        if status == "healthy":
            return
        if status == "unhealthy":
            raise PersonalRestoreError("candidate-container-unhealthy")
        time.sleep(1)
    raise PersonalRestoreError("candidate-container-health-timeout")


def _network_ip(document: dict[str, Any], network: str) -> str:
    settings = document.get("NetworkSettings")
    networks = settings.get("Networks") if isinstance(settings, dict) else None
    row = networks.get(network) if isinstance(networks, dict) else None
    address = row.get("IPAddress") if isinstance(row, dict) else None
    if not isinstance(address, str) or not address.startswith(("10.", "172.", "192.168.")):
        raise PersonalRestoreError("candidate-private-address-unavailable")
    return address


def _destination_approval(
    recovery_config: Path,
    capture_run_id: str,
    destination_path: Path,
) -> str:
    try:
        config = load_recovery_config(recovery_config)
        settings = config["jobs"]["openviking-content"]
        sources = load_openviking_sources(settings["sources"])
        receipt = recovery_status(config, capture_run_id)
        rows = [
            row for row in receipt.get("jobs", [])
            if isinstance(row, dict) and row.get("job_id") == "openviking-content"
        ]
        evidence = rows[0]["owner_evidence"] if len(rows) == 1 else None
        manifest = evidence.get("manifest_sha256") if isinstance(evidence, dict) else None
        destination = load_openviking_destination(destination_path)
        challenge = openviking_destination_challenge(sources, manifest, destination)
    except Exception as error:
        raise PersonalRestoreError("candidate-destination-approval-unavailable") from error
    if not isinstance(challenge, str) or not re.fullmatch(r"[0-9a-f]{64}", challenge):
        raise PersonalRestoreError("candidate-destination-approval-invalid")
    return challenge


def validate_probe_receipt(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    if result.returncode != 0:
        raise PersonalRestoreError("candidate-business-probes-failed")
    try:
        document = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise PersonalRestoreError("candidate-business-probe-receipt-invalid") from error
    checks = document.get("checks") if isinstance(document, dict) else None
    required = {"account", "project", "work", "experts", "content"}
    if not (
        isinstance(document, dict)
        and set(document) == {
            "schema", "ok", "checks", "credential_disclosed",
            "business_content_disclosed",
        }
        and document.get("schema") == "contextoctopus.restore-business-probe/1"
        and document.get("ok") is True
        and document.get("credential_disclosed") is False
        and document.get("business_content_disclosed") is False
        and isinstance(checks, dict)
        and set(checks) == required
        and all(
            isinstance(checks[name], dict) and checks[name].get("passed") is True
            for name in required
        )
    ):
        raise PersonalRestoreError("candidate-business-probe-receipt-invalid")
    fields = {
        "account": {"passed", "active_owners"},
        "project": {"passed", "count"},
        "work": {"passed", "provider_projects", "project_queries"},
        "experts": {"passed", "count"},
        "content": {"passed", "root_read", "project_queries"},
    }
    for name, allowed in fields.items():
        row = checks[name]
        if set(row) != allowed:
            raise PersonalRestoreError("candidate-business-probe-receipt-invalid")
        for key, value in row.items():
            if key in {"passed", "root_read"}:
                if value is not True:
                    raise PersonalRestoreError("candidate-business-probe-receipt-invalid")
            elif type(value) is not int or not 0 <= value <= 1_000_000_000:
                raise PersonalRestoreError("candidate-business-probe-receipt-invalid")
    return {
        "schema": document["schema"],
        "ok": True,
        "checks": {name: {key: checks[name][key] for key in sorted(fields[name])}
                   for name in sorted(required)},
        "credential_disclosed": False,
        "business_content_disclosed": False,
    }


@dataclass
class PersonalRestoreCandidate:
    instance_root: Path
    operation_root: Path
    release: Release
    repository_root: Path
    recovery_config: Path
    capture_run_id: str
    operation_id: str
    instance_id: str
    docker: Path
    runner: Runner = _run

    def __post_init__(self) -> None:
        if not _OPERATION_ID.fullmatch(self.operation_id):
            raise PersonalRestoreError("candidate-operation-invalid")
        if not self.docker.is_absolute() or not self.docker.is_file() or not os.access(self.docker, os.X_OK):
            raise PersonalRestoreError("candidate-docker-unavailable")
        _directory(self.instance_root)
        _directory(self.operation_root)
        _images(self.release)
        self.network = "co-restore-" + self.operation_id[:12]
        self.prefix = "co-restore-" + self.operation_id[:12]
        self.openviking_name = self.prefix + "-openviking"
        self.kanboard_name = self.prefix + "-kanboard"
        self.oc_app_name = self.prefix + "-oc-app"
        self.root = self.operation_root / "candidate"
        self.config_root = self.root / "config"
        self.openviking_data = self.root / "openviking-data"
        self.destination_path = self.root / "openviking-destination.json"
        self.destination_key = self.root / "openviking-api-key"
        self.kanboard_environment = self.root / "kanboard.env"
        self.oc_app_environment = self.root / "oc-app.env"
        self.endpoint: str | None = None
        self.destination_approval: str | None = None
        self.created_containers: list[str] = []
        self.network_created = False

    def _health_options(self, command: str, *, start_period: str = "5s") -> tuple[str, ...]:
        return (
            "--health-cmd", command,
            "--health-interval", "5s",
            "--health-timeout", "4s",
            "--health-retries", "36",
            "--health-start-period", start_period,
        )

    def prepare(self) -> dict[str, Any]:
        if self.root.exists() or self.root.is_symlink():
            raise PersonalRestoreError("candidate-root-must-be-absent")
        _mkdir(self.root)
        _copy_config_tree(self.instance_root / "config", self.config_root)
        _mkdir(self.openviking_data)
        images = _images(self.release)
        try:
            _invoke(
                self.runner,
                (
                    str(self.docker), "network", "create",
                    "--label", "com.contextoctopus.restore=" + self.operation_id,
                    self.network,
                ),
                self.repository_root,
                "candidate-network-create-failed",
            )
            self.network_created = True
            command = (
                str(self.docker), "run", "--detach", "--name", self.openviking_name,
                "--network", self.network, "--network-alias", "openviking",
                "--label", "com.contextoctopus.restore=" + self.operation_id,
                "--user", f"{os.geteuid()}:{os.getegid()}",
                "--env", "HOME=/var/lib/openviking",
                "--env", "OPENVIKING_CONFIG_FILE=/etc/openviking/ov.conf",
                "--env", "OPENVIKING_SERVER_HOST=0.0.0.0",
                "--env", "OPENVIKING_WITH_BOT=0",
                "--mount", _mount(self.openviking_data, "/var/lib/openviking"),
                "--mount", _mount(self.config_root / "openviking.json", "/etc/openviking/ov.conf", readonly=True),
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
                *self._health_options(
                    "python -c \"import http.client; c=http.client.HTTPConnection('127.0.0.1',1933,timeout=3); c.request('GET','/ready'); r=c.getresponse(); raise SystemExit(0 if r.status==200 else 1)\"",
                    start_period="20s",
                ),
                images["openviking"], "--without-bot",
            )
            _invoke(
                self.runner, command, self.repository_root,
                "candidate-openviking-start-failed",
            )
            self.created_containers.append(self.openviking_name)
            _wait_healthy(
                self.docker, self.openviking_name, self.repository_root, self.runner,
            )
            document = _container_document(
                self.docker, self.openviking_name, self.repository_root, self.runner,
            )
            address = _network_ip(document, self.network)
            self.endpoint = f"http://{address}:1933"
            _invoke(
                self.runner,
                (
                    str(self.docker), "run", "--rm",
                    "--network", self.network,
                    "--label", "com.contextoctopus.restore=" + self.operation_id,
                    "--user", f"{os.geteuid()}:{os.getegid()}",
                    "--env", "CONTEXTOCTOPUS_INSTANCE_ROOT=/var/lib/contextoctopus",
                    "--env", "OC_OPENVIKING_BOOTSTRAP_MODE=isolated",
                    "--env", "OC_OPENVIKING_URL=" + self.endpoint,
                    "--env", "OC_TENANT_ID=" + self.instance_id,
                    "--mount", _mount(self.root, "/var/lib/contextoctopus"),
                    "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
                    "--entrypoint", "python", images["oc-app"],
                    "-m", "deployment.openviking_bootstrap",
                ),
                self.repository_root,
                "candidate-openviking-account-provision-failed",
            )
            key = load_openviking_client(self.root)
            _write_private(self.destination_key, (key + "\n").encode("ascii"))
            _write_private(
                self.destination_path,
                (json.dumps({
                    "schema": "oc.openviking-restore-destination/1",
                    "endpoint": self.endpoint,
                    "root_uri": "viking://resources/oc-content",
                    "api_key_file": str(self.destination_key),
                }, sort_keys=True, separators=(",", ":")) + "\n").encode(),
            )
            self.destination_approval = _destination_approval(
                self.recovery_config, self.capture_run_id, self.destination_path,
            )
        except Exception:
            self.cleanup()
            raise
        return {
            "schema": CANDIDATE_SCHEMA,
            "state": "content-provider-ready",
            "network": "private-unpublished",
            "published_ports": 0,
            "credential_disclosed": False,
        }

    def restore_destination(self) -> tuple[Path, str]:
        if self.endpoint is None or self.destination_approval is None:
            raise PersonalRestoreError("candidate-not-prepared")
        return self.destination_path, self.destination_approval

    def _app_environment(self) -> dict[str, str]:
        if self.endpoint is None:
            raise PersonalRestoreError("candidate-not-prepared")
        user = load_config(self.instance_root / "config" / "instance.json", self.release)
        generated = load_personal_secrets(self.root)
        official = user["OC_OFFICIAL_HOME_ORIGIN"]
        private = user["OC_PRIVATE_PUBLIC_ORIGIN"]
        return {
            "OC_RUNTIME_PROFILE": "personal",
            "OC_STORAGE_ROOT": "/var/lib/contextoctopus/storage",
            "OC_TENANT_ID": self.instance_id,
            "OC_CONTENT_PROVIDER": "openviking",
            "OC_OPENVIKING_URL": self.endpoint,
            "OC_OPENVIKING_API_KEY": load_openviking_client(self.root),
            "OC_OPENVIKING_ROOT_URI": "viking://resources/oc-content",
            "OC_OPENVIKING_COORDINATION_DIR": "/var/lib/contextoctopus/storage/providers/openviking/coordination",
            "OC_MESSAGE_RECIPIENT_REF": user.get("OC_MESSAGE_RECIPIENT_REF", "principal://owner"),
            "KANBOARD_URL": "http://kanboard/jsonrpc.php",
            "OC_WORK_STORE": "kanboard",
            "KANBOARD_API_TOKEN": generated["OC_KANBOARD_API_TOKEN"],
            "OC_ACCOUNT_SESSION_SECRET": generated["OC_ACCOUNT_SESSION_SECRET"],
            "OC_IDENTITY_ASSERTION_SECRET": generated["OC_IDENTITY_ASSERTION_SECRET"],
            "OC_IDENTITY_ISSUER": user.get("OC_IDENTITY_ISSUER", "https://api.workos.com/"),
            "OC_ACCOUNT_SESSION_TTL_SECONDS": "43200",
            "OC_APP_HOST": "0.0.0.0",
            "OC_APP_PORT": "8932",
            "OC_APP_AUTH_ISSUER": private,
            "OC_APP_AUTH_RESOURCE": private + "/mcp",
            "OC_APP_ALLOWED_HOSTS": "127.0.0.1:8932,oc-app:8932",
            "OC_APP_ALLOWED_ORIGINS": "",
            "OC_DEVICE_VERIFICATION_URL": official + "/link",
            "CONTEXTOCTOPUS_INSTANCE_ROOT": "/var/lib/contextoctopus",
            "CONTEXTOCTOPUS_CONFIG_ROOT": "/var/lib/contextoctopus/config",
            "OC_PLAN_ENFORCED": "1",
            "OC_PLAN_AUTO_REFRESH": "0",
            "OC_AUTHORIZATION_ENFORCED": "1",
        }

    def probe(self, owner_targets: dict[str, Path]) -> dict[str, Any]:
        if set(owner_targets) != {"oc-owned", "kanboard-owned", "openviking-content"}:
            raise PersonalRestoreError("candidate-owner-set-incomplete")
        if self.endpoint is None:
            raise PersonalRestoreError("candidate-not-prepared")
        for target in owner_targets.values():
            _directory(target)
        images = _images(self.release)
        oc_target = owner_targets["oc-owned"]
        coordination = owner_targets["openviking-content"] / "providers/openviking/coordination"
        _directory(coordination)
        mountpoint = oc_target / "providers/openviking/coordination"
        try:
            mountpoint.mkdir(mode=0o700, parents=True, exist_ok=True)
            if mountpoint.is_symlink() or not mountpoint.is_dir():
                raise PersonalRestoreError("candidate-coordination-mountpoint-unsafe")
        except OSError as error:
            raise PersonalRestoreError("candidate-coordination-mountpoint-unavailable") from error

        generated = load_personal_secrets(self.root)
        _write_docker_environment(
            self.kanboard_environment,
            {"API_AUTHENTICATION_TOKEN": generated["OC_KANBOARD_API_TOKEN"]},
        )
        _write_docker_environment(self.oc_app_environment, self._app_environment())
        try:
            _invoke(
                self.runner,
                (
                    str(self.docker), "run", "--detach", "--name", self.kanboard_name,
                    "--network", self.network, "--network-alias", "kanboard",
                    "--label", "com.contextoctopus.restore=" + self.operation_id,
                    "--env-file", str(self.kanboard_environment),
                    "--mount", _mount(owner_targets["kanboard-owned"], "/var/www/app/data"),
                    "--security-opt", "no-new-privileges:true",
                    *self._health_options("wget -q --spider http://127.0.0.1/jsonrpc.php", start_period="10s"),
                    images["kanboard"],
                ),
                self.repository_root,
                "candidate-kanboard-start-failed",
            )
            self.created_containers.append(self.kanboard_name)
            _wait_healthy(
                self.docker, self.kanboard_name, self.repository_root, self.runner,
            )
            _invoke(
                self.runner,
                (
                    str(self.docker), "run", "--detach", "--name", self.oc_app_name,
                    "--network", self.network, "--network-alias", "oc-app",
                    "--label", "com.contextoctopus.restore=" + self.operation_id,
                    "--user", f"{os.geteuid()}:{os.getegid()}",
                    "--env-file", str(self.oc_app_environment),
                    "--mount", _mount(oc_target, "/var/lib/contextoctopus/storage"),
                    "--mount", _mount(self.config_root, "/var/lib/contextoctopus/config"),
                    "--mount", _mount(
                        coordination,
                        "/var/lib/contextoctopus/storage/providers/openviking/coordination",
                        readonly=True,
                    ),
                    "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
                    *self._health_options(
                        "python -c \"import urllib.request; urllib.request.urlopen('http://127.0.0.1:8932/health/live',timeout=3).read()\"",
                        start_period="20s",
                    ),
                    images["oc-app"],
                ),
                self.repository_root,
                "candidate-oc-app-start-failed",
            )
            self.created_containers.append(self.oc_app_name)
            _wait_healthy(
                self.docker, self.oc_app_name, self.repository_root, self.runner,
            )
            result = _invoke(
                self.runner,
                (
                    str(self.docker), "exec", self.oc_app_name,
                    "python", "-B", "-m", "deployment.restore_business_probe",
                ),
                self.repository_root,
                "candidate-business-probes-failed",
            )
            receipt = validate_probe_receipt(result)
        finally:
            self.cleanup(kanboard_target=owner_targets["kanboard-owned"])
        return receipt

    def cleanup(self, *, kanboard_target: Path | None = None) -> None:
        failures = []
        for name in reversed(self.created_containers):
            result = _invoke(
                self.runner,
                (str(self.docker), "rm", "--force", name),
                self.repository_root,
                "candidate-container-cleanup-failed",
                allow_missing=True,
            )
            if result.returncode != 0:
                failures.append("container")
        self.created_containers.clear()
        if kanboard_target is not None and kanboard_target.exists():
            images = _images(self.release)
            result = _invoke(
                self.runner,
                (
                    str(self.docker), "run", "--rm", "--user", "0:0",
                    "--entrypoint", "/bin/chown",
                    "--mount", _mount(kanboard_target, "/var/www/app/data"),
                    images["kanboard"], "-R", "-h",
                    f"{os.geteuid()}:{os.getegid()}", "/var/www/app/data",
                ),
                self.repository_root,
                "candidate-kanboard-data-handoff-failed",
                allow_missing=True,
            )
            if result.returncode != 0:
                failures.append("kanboard-owner")
        if self.network_created:
            result = _invoke(
                self.runner,
                (str(self.docker), "network", "rm", self.network),
                self.repository_root,
                "candidate-network-cleanup-failed",
                allow_missing=True,
            )
            if result.returncode != 0:
                failures.append("network")
            self.network_created = False
        if failures:
            raise PersonalRestoreError("candidate-cleanup-incomplete")


__all__ = [
    "CANDIDATE_SCHEMA",
    "PersonalRestoreCandidate",
    "PersonalRestoreError",
    "validate_probe_receipt",
]
