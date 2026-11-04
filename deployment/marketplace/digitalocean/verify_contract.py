#!/usr/bin/env python3
"""Offline acceptance gate for the DigitalOcean Marketplace image contract."""

from __future__ import annotations

import ast
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from host_bundle import HOST_FILES, HostBundleError, build_bundle, extract_bundle

ROOT = Path(__file__).resolve().parent
REPOSITORY = ROOT.parents[2]
CONTRACT_PATH = ROOT / "image-contract.json"
HEX_40 = re.compile(r"[0-9a-f]{40}")
HEX_64 = re.compile(r"[0-9a-f]{64}")


class ContractError(RuntimeError):
    """The checked-in image sources disagree with the machine contract."""


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ContractError(f"required Marketplace source is unreadable: {path}") from error


def _sha256(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as error:
        raise ContractError(f"required Marketplace source is unreadable: {path}") from error


def _mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ContractError(f"{label} must be an object")
    return value


def _exact_keys(document: dict[str, Any], expected: set[str], label: str) -> None:
    if set(document) != expected:
        raise ContractError(f"{label} fields do not match the reviewed contract")


def _expect_in(text: str, values: list[str], label: str) -> None:
    missing = [value for value in values if value not in text]
    if missing:
        raise ContractError(f"{label} is missing: {', '.join(missing)}")


def _shell_syntax(path: Path) -> None:
    result = subprocess.run(
        ["bash", "-n", str(path)],
        check=False,
        text=True,
        capture_output=True,
    )
    if result.returncode:
        raise ContractError(f"shell syntax failed for {path.name}: {result.stderr.strip()}")


def _verify_contract_shape(document: dict[str, Any]) -> None:
    _exact_keys(document, {
        "schema", "status", "product", "provider", "architecture", "base_image",
        "minimum_runtime", "build_tools", "external_sources", "host_packages",
        "fixed_paths", "services", "firewall", "first_login", "secrets",
        "publication_gates",
    }, "image contract")
    if (
        document.get("schema") != "contextoctopus.digitalocean-marketplace-image/1"
        or document.get("status") != "build-candidate-not-published"
        or document.get("provider") != "digitalocean"
        or document.get("architecture") != "amd64"
        or document.get("base_image") != "ubuntu-24-04-x64"
    ):
        raise ContractError("image identity is invalid")
    minimum = _mapping(document["minimum_runtime"], "minimum_runtime")
    if minimum != {"vcpu": 2, "memory_gib": 8, "disk_gib": 20}:
        raise ContractError("minimum runtime no longer matches the product launch plan")
    secrets = _mapping(document["secrets"], "secrets")
    if secrets != {
        "baked": False,
        "cloud_api_token_persisted": False,
        "model_key_transport": "hidden-terminal-to-private-instance-only",
    }:
        raise ContractError("image secret boundary is invalid")
    gates = document["publication_gates"]
    required_gates = {
        "packer-build-success", "official-image-check-pass",
        "fresh-droplet-first-login-pass", "certificate-renewal-pass", "reboot-pass",
        "backup-restore-pass", "vendor-portal-approval",
    }
    if not isinstance(gates, list) or set(gates) != required_gates:
        raise ContractError("publication gates are incomplete")


def verify_contract() -> dict[str, Any]:
    try:
        document = json.loads(_read(CONTRACT_PATH))
    except json.JSONDecodeError as error:
        raise ContractError("image contract is not valid JSON") from error
    document = _mapping(document, "image contract")
    _verify_contract_shape(document)

    build_tools = _mapping(document["build_tools"], "build_tools")
    packer = _mapping(build_tools.get("packer"), "packer")
    plugin = _mapping(build_tools.get("digitalocean_plugin"), "digitalocean_plugin")
    if packer != {
        "version": "1.16.2",
        "linux_amd64_zip_sha256": "abbfe0cf74985084112659b53e3565f264f70a20914c3b7c4f789f54f61c2414",
    } or plugin != {
        "version": "1.4.2",
        "source": "github.com/digitalocean/digitalocean",
    }:
        raise ContractError("Packer build toolchain is not exactly pinned")

    external = _mapping(document["external_sources"], "external_sources")
    partners = _mapping(external.get("marketplace_partners"), "marketplace_partners")
    one_clicks = _mapping(external.get("droplet_one_clicks"), "droplet_one_clicks")
    for source in (partners, one_clicks):
        if not str(source.get("repository", "")).startswith("https://github.com/digitalocean/"):
            raise ContractError("Marketplace reference is not an official HTTPS source")
        if not HEX_40.fullmatch(str(source.get("revision", ""))):
            raise ContractError("Marketplace reference revision is not pinned")
    for name in ("image_check_sha256", "cleanup_reference_sha256"):
        if not HEX_64.fullmatch(str(partners.get(name, ""))):
            raise ContractError("Marketplace reference checksum is not pinned")

    packages = _mapping(document["host_packages"], "host_packages")
    requirements = ROOT / "host-requirements.lock"
    if packages.get("host_requirements_sha256") != _sha256(requirements):
        raise ContractError("host requirements lock checksum does not match")
    requirements_text = _read(requirements)
    for requirement in (
        "acme==5.4.0", "certbot==5.4.0", "cryptography==50.0.0",
        "pyyaml==6.0.3", "typing-extensions==4.15.0",
    ):
        if requirement not in requirements_text.lower():
            raise ContractError(f"host dependency is not pinned: {requirement}")
    if requirements_text.count("--hash=sha256:") < 24:
        raise ContractError("host dependency lock is not hash-complete")

    packer_text = _read(ROOT / "marketplace.pkr.hcl")
    _expect_in(packer_text, [
        'required_version = "= 1.16.2"', 'version = "= 1.4.2"',
        '"ubuntu-24-04-x64"', 'sensitive = true',
        "var.host_bundle_sha256", "var.installer_sha256", "var.release_sha256",
        "010-install-image.sh", "900-clean-image.sh", "990-validate-image.sh",
    ], "Packer template")
    if "latest" in packer_text.lower() or "api_token" not in packer_text:
        raise ContractError("Packer template is mutable or lacks build-only authorization")

    install_text = _read(ROOT / "scripts/010-install-image.sh")
    cleanup_text = _read(ROOT / "scripts/900-clean-image.sh")
    validation_text = _read(ROOT / "scripts/990-validate-image.sh")
    for script in ROOT.glob("scripts/*.sh"):
        _shell_syntax(script)
    _expect_in(install_text, [
        packages["docker_repository_key_sha256"], packages["docker_ce"],
        packages["docker_ce_cli"], packages["containerd_io"],
        packages["docker_buildx_plugin"], packages["docker_compose_plugin"],
        packages["host_requirements_sha256"],
        packages["caddy"]["amd64_deb_url"], packages["caddy"]["amd64_deb_sha256"],
        "contextoctopus acquire-release", "--release-archive", "--apply --json",
        "ufw default deny incoming", "ufw allow 22/tcp", "ufw allow 80/tcp",
        "ufw allow 443/tcp",
    ], "image installer")
    _expect_in(cleanup_text, [
        "CONTEXTOCTOPUS_PACKER_BUILD", "cloud-init clean --logs --machine-id",
        "ssh_host_*", "authorized_keys", "passwd -l root",
    ], "image cleanup")
    _expect_in(validation_text, [
        partners["revision"], partners["image_check_sha256"],
        "contextoctopus-img-check.sh", "systemd-analyze verify",
        "build image contains private instance state",
    ], "image validation")
    snapshot_build = _read(ROOT / "scripts/build-marketplace-snapshot.sh")
    _expect_in(snapshot_build, [
        "CONTEXTOCTOPUS_CREATE_BILLABLE_SNAPSHOT", "DIGITALOCEAN_API_TOKEN",
        "SOURCE_REVISION", "HOST_BUNDLE_SHA256", '"$PACKER" build',
        "digitalocean:[0-9]+", "GITHUB_OUTPUT",
    ], "billable snapshot build")

    caddy_unit = _read(ROOT / "files/etc/systemd/system/contextoctopus-caddy.service")
    certbot_unit = _read(ROOT / "files/etc/systemd/system/certbot.service")
    profile_hook = _read(ROOT / "files/etc/profile.d/contextoctopus-first-login.sh")
    _expect_in(caddy_unit, [
        "User=caddy", "Group=caddy", "NoNewPrivileges=true",
        "CapabilityBoundingSet=CAP_NET_BIND_SERVICE", "ProtectSystem=strict",
        "RuntimeDirectory=contextoctopus-caddy",
        "unix//run/contextoctopus-caddy/admin.sock",
    ], "Caddy unit")
    _expect_in(certbot_unit, [
        "Type=oneshot", "NoNewPrivileges=true", "ProtectSystem=strict",
        "/var/lib/contextoctopus-ingress/tls",
    ], "Certbot unit")
    _expect_in(profile_hook, [
        '"$(id -u)" -eq 0', "*i*", "[ -t 0 ]", "[ -t 1 ]",
        "SSH_CONNECTION",
        "/opt/contextoctopus-bootstrap/state/ready.json",
        "/usr/local/sbin/contextoctopus-first-login",
    ], "first-login profile hook")

    ingress_text = _read(REPOSITORY / "deployment/providers/digitalocean_ingress.py")
    first_login_text = _read(REPOSITORY / "deployment/providers/digitalocean_first_login.py")
    paths = _mapping(document["fixed_paths"], "fixed_paths")
    _expect_in(ingress_text, [paths["tls_root"], paths["caddy_admin"]], "ingress source")
    _expect_in(first_login_text, [paths["host_python"], "_first_login_lock"], "first-login source")
    textual_sources = "\n".join(
        _read(path)
        for path in ROOT.rglob("*")
        if (
            path.is_file()
            and path.name != "verify_contract.py"
            and path.suffix in {".hcl", ".in", ".json", ".lock", ".py", ".service", ".sh", ".timer"}
        )
    ).lower()
    if any(term in textual_sources for term in (
        "hermes-home", "prefect server", "model_api_key=",
    )):
        raise ContractError("Marketplace host package crossed the Personal runtime boundary")

    runtime = json.loads(_read(REPOSITORY / "deployment/personal-runtime.json"))
    blockers = {item["id"]: item["reason"] for item in runtime["blockers"]}
    ingress_blocker = blockers.get("personal-ingress", "")
    if (
        "no real snapshot" not in ingress_blocker
        or "certificate issuance/renewal/reboot drill" not in ingress_blocker
    ):
        raise ContractError("Personal ingress was unlocked without live provider evidence")

    with tempfile.TemporaryDirectory() as raw:
        temp = Path(raw)
        revision = "1" * 40
        first = temp / "first.tar.gz"
        second = temp / "second.tar.gz"
        first_result = build_bundle(
            REPOSITORY,
            first,
            source_revision=revision,
            _skip_git_check=True,
        )
        second_result = build_bundle(
            REPOSITORY,
            second,
            source_revision=revision,
            _skip_git_check=True,
        )
        if first_result["archive_sha256"] != second_result["archive_sha256"]:
            raise ContractError("host source bundle is not reproducible")
        destination = temp / "app"
        extracted = extract_bundle(
            first,
            destination,
            archive_sha256=first_result["archive_sha256"],
            source_revision=revision,
        )
        if tuple(extracted["files"]) != HOST_FILES:
            raise ContractError("host source bundle extraction changed its allowlist")
        for name in HOST_FILES:
            ast.parse(_read(destination / name), filename=name)
        damaged = temp / "damaged.tar.gz"
        damaged.write_bytes(first.read_bytes() + b"tampered")
        try:
            extract_bundle(
                damaged,
                temp / "damaged",
                archive_sha256=first_result["archive_sha256"],
                source_revision=revision,
            )
        except HostBundleError:
            pass
        else:
            raise ContractError("host source bundle accepted tampered bytes")

    packer_binary = shutil.which("packer")
    if packer_binary:
        version = subprocess.run(
            [packer_binary, "version"], check=False, text=True, capture_output=True,
        )
        if version.returncode or "1.16.2" not in version.stdout:
            raise ContractError("available Packer does not match the contract")
        formatted = subprocess.run(
            [packer_binary, "fmt", "-check", str(ROOT / "marketplace.pkr.hcl")],
            check=False, text=True, capture_output=True,
        )
        if formatted.returncode:
            raise ContractError("Packer template is not canonically formatted")

    return {
        "schema": "contextoctopus.digitalocean-marketplace-contract-verification/1",
        "ok": True,
        "status": document["status"],
        "host_files": len(HOST_FILES),
        "publication_gates": document["publication_gates"],
        "live_provider_evidence": False,
    }


def main() -> int:
    try:
        result = verify_contract()
    except (ContractError, HostBundleError, OSError, ValueError) as error:
        print(json.dumps({"ok": False, "reason": str(error)}, indent=2, sort_keys=True))
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
