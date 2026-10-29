"""Verify release provenance with a fixed ContextOctopus CI identity."""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from deployment.release import Release

SIGNATURE_SCHEMA = "contextoctopus.release-signature/1"
CERTIFICATE_ISSUER = "https://token.actions.githubusercontent.com"
CERTIFICATE_IDENTITY = (
    "https://github.com/CarterShi01/one-creator/"
    ".github/workflows/release.yml@refs/heads/master"
)
_MAX_BUNDLE_BYTES = 8 * 1024 * 1024

Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


def _run(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
        env={"PATH": os.environ.get("PATH", "")},
    )


def verify_release_signature(
    release: Release,
    *,
    cosign: Path | None = None,
    runner: Runner = _run,
) -> dict[str, Any]:
    """Verify release.json; never return verifier stdout or arbitrary stderr."""
    bundle = release.root / "release.sigstore.json"
    try:
        info = bundle.lstat()
    except OSError:
        return {
            "schema": SIGNATURE_SCHEMA,
            "verified": False,
            "reason": "signature-bundle-missing",
        }
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > _MAX_BUNDLE_BYTES:
        return {
            "schema": SIGNATURE_SCHEMA,
            "verified": False,
            "reason": "signature-bundle-unsafe",
        }
    executable = cosign
    if executable is None:
        located = shutil.which("cosign")
        executable = Path(located) if located else None
    if executable is None or not executable.is_absolute() or not executable.is_file():
        return {
            "schema": SIGNATURE_SCHEMA,
            "verified": False,
            "reason": "trusted-verifier-unavailable",
        }
    command = (
        str(executable),
        "verify-blob",
        "--bundle",
        str(bundle),
        "--certificate-identity",
        CERTIFICATE_IDENTITY,
        "--certificate-oidc-issuer",
        CERTIFICATE_ISSUER,
        str(release.root / "release.json"),
    )
    try:
        result = runner(command)
    except (OSError, subprocess.SubprocessError):
        return {
            "schema": SIGNATURE_SCHEMA,
            "verified": False,
            "reason": "signature-verifier-failed",
        }
    try:
        bundle_sha256 = "sha256:" + hashlib.sha256(bundle.read_bytes()).hexdigest()
    except OSError:
        return {
            "schema": SIGNATURE_SCHEMA,
            "verified": False,
            "reason": "signature-bundle-unreadable",
        }
    return {
        "schema": SIGNATURE_SCHEMA,
        "verified": result.returncode == 0,
        "reason": "verified" if result.returncode == 0 else "signature-invalid",
        "release_id": release.release_id,
        "manifest_sha256": release.manifest_sha256,
        "certificate_identity": CERTIFICATE_IDENTITY,
        "certificate_issuer": CERTIFICATE_ISSUER,
        "bundle_sha256": bundle_sha256,
    }
