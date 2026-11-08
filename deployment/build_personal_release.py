#!/usr/bin/env python3
"""Assemble one unsigned Personal release directory from pinned OCI images."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.delivery import DeliveryPolicyError, parse_official_image
from deployment.release import ReleaseError, load_release
from deployment.timestamps import validate_utc_timestamp

BUILD_RESULT_SCHEMA = "contextoctopus.personal-release-build/1"
_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?")
_REFERENCE = re.compile(r"[^\s@]+@sha256:[0-9a-f]{64}")
_IMAGE_NAMES = (
    "edge", "panel", "oc-app", "kanboard", "omnigent", "postgres",
    "work-automation",
)


class PersonalReleaseBuildError(RuntimeError):
    """Release inputs cannot produce the closed Personal artifact."""


def _digest(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _reference(value: str, name: str) -> dict[str, str]:
    if not _REFERENCE.fullmatch(value) or "hermes" in value.lower():
        raise PersonalReleaseBuildError(f"{name} image must be digest-pinned")
    try:
        parse_official_image(name, value)
    except DeliveryPolicyError as error:
        raise PersonalReleaseBuildError(str(error)) from error
    return {"name": name, "reference": value}


def build_personal_release(
    destination: Path,
    *,
    version: str,
    created_at: str,
    recovery_tested_at: str,
    images: dict[str, str],
    source_root: Path = ROOT,
) -> dict[str, object]:
    """Copy reviewed portable inputs and emit a self-validating manifest."""
    if not destination.is_absolute() or destination == Path("/"):
        raise PersonalReleaseBuildError("release destination must be absolute and non-root")
    if destination.exists() or destination.is_symlink():
        raise PersonalReleaseBuildError("release destination must be absent")
    if not _VERSION.fullmatch(version):
        raise PersonalReleaseBuildError("release version is invalid")
    try:
        validate_utc_timestamp(created_at, "created_at")
        validate_utc_timestamp(recovery_tested_at, "recovery_tested_at")
    except ValueError as error:
        raise PersonalReleaseBuildError("release timestamps must be UTC RFC3339") from error
    if set(images) != set(_IMAGE_NAMES):
        raise PersonalReleaseBuildError("release requires the exact Personal image set")
    compose_source = source_root / "deployment/personal/compose.yaml"
    schema_source = source_root / "deployment/personal/config.schema.json"
    if not compose_source.is_file() or not schema_source.is_file():
        raise PersonalReleaseBuildError("reviewed Personal inputs are unavailable")

    try:
        destination.mkdir(mode=0o700)
        compose = destination / "compose.yaml"
        config_schema = destination / "config.schema.json"
        shutil.copyfile(compose_source, compose)
        shutil.copyfile(schema_source, config_schema)
        manifest = {
            "schema": "contextoctopus.release/1",
            "product": "ContextOctopus",
            "profile": "personal",
            "version": version,
            "created_at": created_at,
            "data_format": 1,
            "architectures": ["amd64", "arm64"],
            "compose": {"path": compose.name, "sha256": _digest(compose)},
            "config_schema": {
                "path": config_schema.name,
                "sha256": _digest(config_schema),
            },
            "images": [_reference(images[name], name) for name in _IMAGE_NAMES],
            "probes": [{
                "id": "product-edge-ready",
                "url": "http://127.0.0.1:8787/healthz",
                "statuses": [200],
            }],
            "recovery": {
                "complete": True,
                "owners": ["personal-instance"],
                "last_tested_at": recovery_tested_at,
            },
        }
        manifest_path = destination / "release.json"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        release = load_release(destination)
    except PersonalReleaseBuildError:
        shutil.rmtree(destination, ignore_errors=True)
        raise
    except (OSError, ReleaseError) as error:
        shutil.rmtree(destination, ignore_errors=True)
        raise PersonalReleaseBuildError("Personal release assembly failed") from error
    return {
        "schema": BUILD_RESULT_SCHEMA,
        "ok": True,
        "release_id": release.release_id,
        "version": release.version,
        "manifest_sha256": release.manifest_sha256,
        "architectures": list(release.architectures),
        "image_count": len(release.images),
        "signed": False,
        "destination": str(destination),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--created-at", required=True)
    parser.add_argument("--recovery-tested-at", required=True)
    for name in _IMAGE_NAMES:
        parser.add_argument("--" + name + "-image", required=True)
    args = parser.parse_args(argv)
    try:
        document = build_personal_release(
            args.destination,
            version=args.version,
            created_at=args.created_at,
            recovery_tested_at=args.recovery_tested_at,
            images={name: getattr(args, name.replace("-", "_") + "_image") for name in _IMAGE_NAMES},
        )
    except PersonalReleaseBuildError as error:
        print(json.dumps({
            "schema": BUILD_RESULT_SCHEMA,
            "ok": False,
            "reason": str(error),
        }, sort_keys=True))
        return 1
    print(json.dumps(document, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
