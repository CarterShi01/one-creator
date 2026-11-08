"""DigitalOcean launch plan without cloud credentials or product logic."""

from __future__ import annotations

import ipaddress
import json
import re
from urllib.parse import urlparse

CLOUD_PLAN_SCHEMA = "contextoctopus.cloud-plan/1"
CLOUD_ACQUISITION_INTERFACE = "contextoctopus.installer-acquisition/1"
_SHA256 = re.compile(r"[0-9a-f]{64}")
_MAX_USER_DATA_BYTES = 64 * 1024


def launch_plan() -> dict:
    """Describe the provider-hosted one-click route; perform no API mutation."""
    return {
        "schema": CLOUD_PLAN_SCHEMA,
        "provider": "digitalocean",
        "target": "recommended-cloud",
        "profile": "personal",
        "status": "blocked",
        "blockers": [
            "personal-release-not-published",
            "first-login-wrapper-not-live-accepted",
            "marketplace-image-not-published",
        ],
        "user_flow": [
            "leave-contextoctopus-for-provider-checkout",
            "sign-in-or-create-digitalocean-account",
            "choose-region-and-recommended-size",
            "review-provider-price-and-backup-option",
            "create-contextoctopus-droplet",
            "wait-for-instance-ready",
            "return-to-private-instance-first-run",
        ],
        "minimum_host": {"vcpu": 2, "memory_gib": 8, "disk_free_gib": 20},
        "recommended_host": {"vcpu": 4, "memory_gib": 16, "disk_free_gib": 40},
        "billing": "user-pays-digitalocean-directly",
        "cloud_authorization": "provider-hosted-checkout",
        "contextoctopus_receives_cloud_token": False,
        "instance_data_authority": "user-owned-droplet",
        "marketplace_image": {
            "status": "not-published",
            "contents": [
                "docker-engine",
                "verified-installer",
                "trusted-release-verifier",
                "interactive-first-login-wrapper",
            ],
            "must_not_contain": [
                "instance-id", "owner-account", "model-key", "agent-token", "work-data",
            ],
        },
        "provider_backup": "optional-supplement-not-owner-recovery-replacement",
        "lifecycle": "same-signed-release-and-recovery-contract-as-other-targets",
        "release_acquisition": "bounded-official-https-archive-plus-pinned-oc-release-key",
        "cloud_init_bridge": "prepare-signed-release-only-not-install-or-first-run",
    }


def _https_url(value: str) -> str:
    try:
        parsed = urlparse(value)
        port = parsed.port
    except ValueError as error:
        raise ValueError("bootstrap URL is invalid") from error
    hostname = (parsed.hostname or "").lower()
    private_hostname = (
        hostname == "localhost"
        or hostname.endswith((".localhost", ".local"))
    )
    try:
        private_hostname = private_hostname or not ipaddress.ip_address(hostname).is_global
    except ValueError:
        pass
    if (
        parsed.scheme != "https"
        or not hostname
        or private_hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or (port is not None and not 1 <= port <= 65535)
        or any(character in value for character in ("\n", "\r", "'", '"'))
    ):
        raise ValueError("bootstrap URL must be credential-free public HTTPS")
    return value


def render_cloud_init(
    *,
    installer_url: str,
    installer_sha256: str,
    release_url: str,
    installer_interface: str | None = None,
) -> str:
    """Prepare one trusted release; installation waits for the first-login wrapper."""
    if installer_interface != CLOUD_ACQUISITION_INTERFACE:
        raise ValueError(
            "cloud bootstrap is blocked until the signed installer acquisition "
            "interface is ready",
        )
    installer_url = _https_url(installer_url)
    release_url = _https_url(release_url)
    if not _SHA256.fullmatch(installer_sha256):
        raise ValueError("installer SHA-256 must be lowercase hex")
    checksum_line = f"{installer_sha256}  /run/contextoctopus-installer"
    commands = [
        [
            "/usr/bin/curl", "--fail", "--show-error", "--silent", "--location",
            "--proto", "=https", "--proto-redir", "=https", "--tlsv1.2",
            "--output", "/run/contextoctopus-installer", installer_url,
        ],
        ["/usr/bin/sha256sum", "--check", "/run/contextoctopus-installer.sha256"],
        ["/usr/bin/chmod", "0700", "/run/contextoctopus-installer"],
        [
            "/usr/bin/install", "--directory", "--mode", "0700",
            "/opt/contextoctopus-bootstrap",
        ],
        [
            "/run/contextoctopus-installer", "acquire-release",
            "--release-url", release_url,
            "--release-destination", "/opt/contextoctopus-bootstrap/release",
            "--apply",
        ],
    ]
    rows = [
        "#cloud-config",
        "package_update: false",
        "write_files:",
        "  - path: /run/contextoctopus-installer.sha256",
        "    owner: root:root",
        "    permissions: '0600'",
        "    content: |",
        f"      {checksum_line}",
        "runcmd:",
    ]
    rows.extend("  - " + json.dumps(command, separators=(",", ":")) for command in commands)
    rendered = "\n".join(rows) + "\n"
    if len(rendered.encode()) > _MAX_USER_DATA_BYTES:
        raise ValueError("cloud-init exceeds provider user-data limit")
    return rendered
