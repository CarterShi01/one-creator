"""Guarded first-install executor for a verified Personal release."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from deployment.compose import COMPOSE_PROJECT, command_prefix
from deployment.config import (
    RUNTIME_OWNED_NAMES,
    is_full_personal_release,
    load_config,
    release_owned_environment,
    runtime_owned_environment,
    write_environment,
    write_private_config,
)
from deployment.docker_environment import local_docker_environment
from deployment.instance import (
    initialize_instance,
    maintenance_lock,
    require_receipt_absent,
    stage_release,
    switch_release,
    write_receipt,
)
from deployment.lifecycle import plan_install
from deployment.model import DeploymentPlan
from deployment.pairing import ensure_instance_identity
from deployment.personal_first_run import (
    load_personal_runtime_environment,
    prepare_personal_runtime,
)
from deployment.platforms import current_architecture
from deployment.providers.digitalocean_ingress import (
    DigitalOceanIngressError,
    prepared_receipt_digest,
    validate_prepared_ingress_receipt,
)
from deployment.release import Release, load_release
from deployment.signature import (
    CERTIFICATE_IDENTITY,
    CERTIFICATE_ISSUER,
    SIGNATURE_SCHEMA,
)
from deployment.timestamps import validate_utc_timestamp

INSTALL_RECEIPT_SCHEMA = "contextoctopus.install-receipt/1"

Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]
Probe = Callable[[dict[str, Any]], bool]


class InstallError(RuntimeError):
    """An install phase failed; command output and secrets remain private."""


def _invoke(
    runner: Runner,
    command: Sequence[str],
    cwd: Path,
    phase: str,
) -> subprocess.CompletedProcess[str]:
    try:
        return runner(command, cwd)
    except (OSError, subprocess.SubprocessError) as error:
        raise InstallError(phase) from error


def _run(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
        timeout=600,
        env=local_docker_environment(),
    )


def _probe(probe: dict[str, Any]) -> bool:
    request = urllib.request.Request(probe["url"], method="GET")
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            return response.status in probe["statuses"]
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def _within(path: str, roots: tuple[Path, ...]) -> bool:
    candidate = Path(path)
    if not candidate.is_absolute():
        return False
    resolved = candidate.resolve(strict=False)
    return any(resolved == root or root in resolved.parents for root in roots)


def validate_compose_model(
    document: dict[str, Any],
    release: Release,
    placement: DeploymentPlan,
) -> dict[str, Any]:
    """Reject host-escaping or non-release services after Compose interpolation."""
    if not isinstance(document, dict) or not isinstance(document.get("services"), dict):
        raise InstallError("compose-model-invalid")
    services = document["services"]
    if not services:
        raise InstallError("compose-model-has-no-services")
    expected_images = {image["reference"] for image in release.images}
    actual_images: set[str] = set()
    published_ports: set[tuple[str, int]] = set()
    data_root = placement.instance_root / "data"
    config_root = placement.instance_root / "config"
    for service_name, spec in services.items():
        if not isinstance(spec, dict):
            raise InstallError("compose-service-invalid")
        image = spec.get("image")
        if not isinstance(image, str) or "@sha256:" not in image:
            raise InstallError("compose-service-image-not-pinned")
        actual_images.add(image)
        if any(key in spec for key in (
            "build", "container_name", "devices", "env_file", "label_file",
            "extends", "configs", "secrets",
        )):
            raise InstallError("compose-service-host-ownership-violation")
        if spec.get("privileged") is True:
            raise InstallError("compose-service-privileged")
        if spec.get("network_mode") == "host" or spec.get("pid") == "host" or spec.get("ipc") == "host":
            raise InstallError("compose-service-host-namespace")
        for volume in spec.get("volumes") or []:
            if not isinstance(volume, dict):
                raise InstallError("compose-volume-invalid")
            if volume.get("type") == "tmpfs":
                options = volume.get("tmpfs")
                allowed_tmpfs = {
                    "edge": {
                        "/etc/nginx/conf.d",
                        "/tmp",
                        "/var/cache/nginx",
                        "/var/run",
                    },
                    "panel": {"/tmp"},
                }
                if (
                    volume.get("source") is not None
                    or volume.get("target") not in allowed_tmpfs.get(service_name, set())
                    or not isinstance(options, dict)
                    or type(options.get("size")) is not int
                    or not 1 <= options["size"] <= 64 * 1024 * 1024
                    or options.get("mode") not in {0o777, 0o1777}
                ):
                    raise InstallError("compose-tmpfs-outside-closed-runtime-set")
                continue
            if volume.get("type") != "bind":
                raise InstallError("compose-volume-must-be-owned-bind-or-bounded-tmpfs")
            source = volume.get("source")
            if not isinstance(source, str) or not _within(source, (data_root, config_root)):
                raise InstallError("compose-bind-escapes-instance")
        for port in spec.get("ports") or []:
            if not isinstance(port, dict):
                raise InstallError("compose-port-invalid")
            host_ip = port.get("host_ip") or "0.0.0.0"
            try:
                published = int(port.get("published") or 0)
            except (TypeError, ValueError) as error:
                raise InstallError("compose-port-invalid") from error
            if port.get("protocol", "tcp") != "tcp":
                raise InstallError("compose-product-edge-must-use-tcp")
            if host_ip not in {"127.0.0.1", "::1"}:
                raise InstallError("compose-port-exposure-violates-target")
            published_ports.add((host_ip, published))
    if actual_images != expected_images:
        raise InstallError("compose-images-do-not-match-release")
    for network in (document.get("networks") or {}).values():
        if isinstance(network, dict) and network.get("external") is True:
            raise InstallError("compose-network-must-be-instance-owned")
    if document.get("volumes") or document.get("configs") or document.get("secrets"):
        raise InstallError("compose-top-level-storage-must-use-instance-binds")
    if not (
        len(published_ports) == 1
        and next(iter(published_ports))[0] in {"127.0.0.1", "::1"}
        and next(iter(published_ports))[1] == 8787
    ):
        raise InstallError("compose-must-expose-one-loopback-product-edge")
    return {
        "service_count": len(services),
        "image_count": len(actual_images),
        "published_edge_count": len(published_ports),
        "owned_bind_roots": [str(config_root), str(data_root)],
        "ok": True,
    }


def _install_owned(
    placement: DeploymentPlan,
    release: Release,
    signature: dict[str, Any],
    *,
    environment: dict[str, str],
    instance_id: str,
    installed_at: str,
    docker: Path,
    runner: Runner,
    probe: Probe,
    managed_ingress: dict[str, Any] | None,
) -> dict[str, Any]:
    require_receipt_absent(
        placement.instance_root,
        f"install-{release.release_id}.json",
    )
    staged_root = stage_release(placement.instance_root, release, apply=True)
    staged_release = load_release(staged_root)
    staged_bundle = staged_root / "release.sigstore.json"
    try:
        staged_bundle_sha256 = "sha256:" + hashlib.sha256(staged_bundle.read_bytes()).hexdigest()
    except OSError as error:
        raise InstallError("staged-signature-bundle-unreadable") from error
    if staged_bundle_sha256 != signature.get("bundle_sha256"):
        raise InstallError("staged-signature-bundle-mismatch")
    environment_file = placement.instance_root / "config" / "runtime.env"
    write_private_config(
        placement.instance_root / "config" / "instance.json",
        {
            name: value
            for name, value in environment.items()
            if name not in RUNTIME_OWNED_NAMES
        },
        apply=True,
    )
    write_environment(environment_file, environment, apply=True)
    prefix = command_prefix(docker, placement.instance_root, staged_release)

    rendered = _invoke(
        runner,
        (*prefix, "config", "--format", "json"),
        staged_root,
        "compose-config-execution-failed",
    )
    if rendered.returncode != 0:
        raise InstallError("compose-config-failed")
    try:
        compose_model = json.loads(rendered.stdout)
    except json.JSONDecodeError as error:
        raise InstallError("compose-config-output-invalid") from error
    compose_evidence = validate_compose_model(compose_model, staged_release, placement)

    pulled = _invoke(
        runner,
        (*prefix, "pull", "--policy", "always"),
        staged_root,
        "compose-pull-execution-failed",
    )
    if pulled.returncode != 0:
        raise InstallError("compose-pull-failed")
    up_attempted = False
    initialization = {"required": is_full_personal_release(staged_release), "phases": []}
    try:
        up_attempted = True
        if initialization["required"]:
            commands = (
                (
                    "sql-schema",
                    (*prefix, "run", "--rm", "--no-deps", "--entrypoint", "python", "oc-app",
                     "-m", "oc_app.hosts.cli.storage_sql", "init"),
                ),
                (
                    "sql-activation",
                    (*prefix, "run", "--rm", "--no-deps", "--entrypoint", "python", "oc-app",
                     "-m", "oc_app.hosts.cli.storage_sql", "activate",
                     "--storage-root", "/var/lib/contextoctopus/storage", "--mode", "fresh",
                     "--source-digest", staged_release.manifest_sha256, "--approved"),
                ),
                (
                    "sql-owners",
                    (*prefix, "run", "--rm", "--no-deps", "--entrypoint", "python", "oc-app",
                     "-m", "deployment.personal_owner_bootstrap"),
                ),
                (
                    "content-provider",
                    (*prefix, "up", "--detach", "--wait", "--wait-timeout", "180", "openviking"),
                ),
                (
                    "content-account",
                    (*prefix, "run", "--rm", "--no-deps", "--entrypoint", "python", "oc-app",
                     "-m", "deployment.openviking_bootstrap"),
                ),
                (
                    "content-binding",
                    (*prefix, "run", "--rm", "--no-deps", "--entrypoint", "python", "oc-app",
                     "-m", "storage.providers.openviking.operations", "migrate",
                     "--storage-root", "/var/lib/contextoctopus/storage", "--mode", "fresh"),
                ),
            )
            for phase, command in commands:
                result = _invoke(
                    runner,
                    command,
                    staged_root,
                    f"personal-{phase}-execution-failed",
                )
                if result.returncode != 0:
                    raise InstallError(f"personal-{phase}-failed")
                initialization["phases"].append({"id": phase, "ok": True})
                if phase == "content-account":
                    environment.update(load_personal_runtime_environment(placement.instance_root))
                    write_environment(
                        environment_file,
                        environment,
                        replace=True,
                        apply=True,
                    )
        up = _invoke(
            runner,
            (*prefix, "up", "--detach", "--wait", "--wait-timeout", "180"),
            staged_root,
            "compose-up-execution-failed",
        )
        if up.returncode != 0:
            raise InstallError("compose-up-failed")
        probe_evidence = [
            {"id": item["id"], "ok": bool(probe(item))}
            for item in staged_release.probes
        ]
        if not all(item["ok"] for item in probe_evidence):
            raise InstallError("release-probe-failed")
    except InstallError:
        if up_attempted:
            try:
                runner((*prefix, "down"), staged_root)
            except (OSError, subprocess.SubprocessError):
                pass
        raise

    pointer = switch_release(placement.instance_root, staged_release.release_id, apply=True)
    receipt = {
        "schema": INSTALL_RECEIPT_SCHEMA,
        "ok": True,
        "instance_id": instance_id,
        "target": placement.target,
        "installed_at": installed_at,
        "compose_project": COMPOSE_PROJECT,
        "release_id": staged_release.release_id,
        "version": staged_release.version,
        "data_format": staged_release.data_format,
        "manifest_sha256": staged_release.manifest_sha256,
        "signature_identity": signature.get("certificate_identity"),
        "signature_issuer": signature.get("certificate_issuer"),
        "compose": compose_evidence,
        "initialization": initialization,
        "probes": probe_evidence,
        "release_pointer": {
            "current": pointer["current"],
            "previous": pointer["previous"],
        },
        "agent_connection": "not-started",
    }
    if managed_ingress is not None:
        receipt["managed_ingress"] = managed_ingress
    write_receipt(
        placement.instance_root,
        f"install-{staged_release.release_id}.json",
        receipt,
        apply=True,
    )
    return receipt


def execute_install(
    placement: DeploymentPlan,
    doctor: dict[str, Any],
    release: Release,
    signature: dict[str, Any],
    *,
    private_config: Path,
    instance_id: str,
    installed_at: str,
    docker: Path,
    runner: Runner = _run,
    probe: Probe = _probe,
    managed_ingress: dict[str, Any] | None = None,
    apply: bool = False,
) -> dict[str, Any]:
    """Install with fixed Compose actions; no shell, hook or global Docker prune."""
    if apply is not True:
        raise InstallError("install-requires-apply")
    try:
        validate_utc_timestamp(installed_at, "installed_at")
    except ValueError as error:
        raise InstallError("install-time-must-be-utc-rfc3339") from error
    if not (
        signature.get("schema") == SIGNATURE_SCHEMA
        and signature.get("verified") is True
        and signature.get("release_id") == release.release_id
        and signature.get("manifest_sha256") == release.manifest_sha256
        and signature.get("certificate_identity") == CERTIFICATE_IDENTITY
        and signature.get("certificate_issuer") == CERTIFICATE_ISSUER
    ):
        raise InstallError("release-signature-not-verified")
    if placement.target == "recommended-cloud":
        try:
            ingress = validate_prepared_ingress_receipt(managed_ingress)
            ingress_digest = prepared_receipt_digest(ingress)
        except DigitalOceanIngressError as error:
            raise InstallError("managed-ingress-receipt-invalid") from error
        ingress_check = next(
            (
                check for check in doctor.get("checks", [])
                if isinstance(check, dict) and check.get("id") == "managed-ingress"
            ),
            None,
        )
        if not (
            isinstance(ingress_check, dict)
            and ingress_check.get("status") == "pass"
            and isinstance(ingress_check.get("observed"), dict)
            and ingress_check["observed"].get("receipt_sha256") == ingress_digest
        ):
            raise InstallError("doctor-managed-ingress-mismatch")
    elif managed_ingress is not None:
        raise InstallError("managed-ingress-not-allowed-for-target")
    else:
        ingress = None
    action = plan_install(
        placement, doctor, release, signature_verified=signature["verified"],
    )
    if not action["allowed"]:
        raise InstallError("install-plan-blocked")
    if not docker.is_absolute() or not docker.is_file() or not os.access(docker, os.X_OK):
        raise InstallError("docker-path-must-be-absolute")
    if current_architecture() not in release.architectures:
        raise InstallError("release-does-not-support-host-architecture")

    user_environment = load_config(private_config, release)
    initialize_instance(
        placement.instance_root,
        target=placement.target,
        instance_id=instance_id,
        created_at=installed_at,
        apply=True,
    )
    identity = ensure_instance_identity(placement.instance_root)
    environment = {
        **user_environment,
        **release_owned_environment(release),
        **runtime_owned_environment(
            placement.instance_root,
            instance_id=instance_id,
            instance_key_thumbprint=identity["public_key_thumbprint"],
        ),
    }
    with maintenance_lock(placement.instance_root):
        if is_full_personal_release(release):
            prepare_personal_runtime(
                placement.instance_root,
                environment,
                apply=True,
            )
            environment.update(load_personal_runtime_environment(
                placement.instance_root,
                allow_unprovisioned=True,
            ))
        return _install_owned(
            placement,
            release,
            signature,
            environment=environment,
            instance_id=instance_id,
            installed_at=installed_at,
            docker=docker,
            runner=runner,
            probe=probe,
            managed_ingress=ingress,
        )
