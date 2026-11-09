"""Validate an immutable ContextOctopus Personal release directory."""

from __future__ import annotations

import hashlib
import json
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml  # pyright: ignore[reportMissingModuleSource]

from deployment.delivery import (
    DeliveryPolicyError,
    OFFICIAL_IMAGE_REPOSITORIES,
    parse_official_image,
)
from deployment.timestamps import validate_utc_timestamp

RELEASE_SCHEMA = "contextoctopus.release/1"
INSPECTION_SCHEMA = "contextoctopus.release-inspection/1"
SUPPORTED_RECOVERY_OWNERS = frozenset({
    "kanboard-owned",
    "notebook-dr",
    "oc-owned",
    "personal-instance",
})
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?")
_ID = re.compile(r"[a-z][a-z0-9-]{0,63}")
_MAX_MANIFEST_BYTES = 1024 * 1024
_MAX_ARTIFACT_BYTES = 16 * 1024 * 1024
_CURRENT_IMAGE_NAMES = frozenset(OFFICIAL_IMAGE_REPOSITORIES) - {"installer"}
_LEGACY_PANEL_IMAGE_NAMES = _CURRENT_IMAGE_NAMES | {"panel"}


class ReleaseError(ValueError):
    """A release does not satisfy the closed product contract."""


@dataclass(frozen=True)
class Release:
    root: Path
    version: str
    data_format: int
    architectures: tuple[str, ...]
    compose_path: Path
    config_schema_path: Path
    images: tuple[dict[str, str], ...]
    probes: tuple[dict[str, Any], ...]
    recovery_owners: tuple[str, ...]
    manifest_sha256: str

    @property
    def release_id(self) -> str:
        return f"{self.version}-{self.manifest_sha256.removeprefix('sha256:')[:12]}"

    def inspection(
        self,
        *,
        signature_verified: bool = False,
        signature: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        blockers = [] if signature_verified else ["signature-not-verified"]
        return {
            "schema": INSPECTION_SCHEMA,
            "product": "ContextOctopus",
            "profile": "personal",
            "release_id": self.release_id,
            "version": self.version,
            "data_format": self.data_format,
            "architectures": list(self.architectures),
            "manifest_sha256": self.manifest_sha256,
            "images": list(self.images),
            "probes": list(self.probes),
            "recovery_owners": list(self.recovery_owners),
            "content_valid": True,
            "signature_verified": signature_verified,
            "signature": signature or {"verified": False, "reason": "not-checked"},
            "installable": not blockers,
            "blockers": blockers,
        }


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReleaseError("duplicate JSON key")
        result[key] = value
    return result


def _require(condition: object, message: str) -> None:
    if not condition:
        raise ReleaseError(message)


def _exact(document: dict[str, Any], fields: set[str], label: str) -> None:
    _require(set(document) == fields, f"invalid {label} fields")


def _relative_file(root: Path, value: Any, expected_digest: Any) -> Path:
    _require(isinstance(value, str) and value, "artifact path is required")
    path = Path(value)
    _require(
        not path.is_absolute()
        and "\\" not in value
        and all(part not in ("", ".", "..") for part in path.parts),
        "artifact path must be a safe relative path",
    )
    _require(isinstance(expected_digest, str) and _DIGEST.fullmatch(expected_digest), "invalid artifact digest")
    resolved = root / path
    try:
        info = resolved.lstat()
    except OSError as error:
        raise ReleaseError("release artifact is missing") from error
    _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "release artifact must be a single-link regular file")
    _require(info.st_size <= _MAX_ARTIFACT_BYTES, "release artifact exceeds size limit")
    actual = "sha256:" + hashlib.sha256(resolved.read_bytes()).hexdigest()
    _require(actual == expected_digest, "release artifact digest mismatch")
    return resolved


def _timestamp(value: Any, label: str) -> None:
    try:
        validate_utc_timestamp(value, label)
    except ValueError as error:
        raise ReleaseError(f"{label} must be UTC RFC3339") from error


def _validate_compose_source(path: Path) -> None:
    """Reject Compose features that read files before rendered-model review."""
    try:
        document = yaml.safe_load(path.read_bytes())
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        raise ReleaseError("release compose source is unreadable") from error
    _require(isinstance(document, dict), "release compose source must be an object")
    _require("include" not in document, "release compose cannot include external files")
    _require(
        not any(name in document for name in ("configs", "secrets")),
        "release compose cannot declare external file inputs",
    )
    services = document.get("services")
    _require(isinstance(services, dict) and services, "release compose requires services")
    file_inputs = {"env_file", "label_file", "extends", "configs", "secrets"}
    for service_name, service in services.items():
        _require(
            isinstance(service_name, str) and "hermes" not in service_name.lower(),
            "Personal release cannot contain a resident Hermes service",
        )
        _require(isinstance(service, dict), "release compose service must be an object")
        _require(
            not file_inputs.intersection(service),
            "release compose service cannot read external files",
        )


def load_release(root: Path, *, allow_legacy_panel: bool = False) -> Release:
    """Validate bytes and semantics without executing release-provided content."""
    _require(root.is_absolute(), "release root must be absolute")
    _require(root.is_dir() and not root.is_symlink(), "release root must be a real directory")
    manifest_path = root / "release.json"
    try:
        info = manifest_path.lstat()
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "release manifest must be a single-link regular file")
        _require(info.st_size <= _MAX_MANIFEST_BYTES, "release manifest exceeds size limit")
        raw = manifest_path.read_bytes()
        document = json.loads(raw, object_pairs_hook=_pairs)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ReleaseError("release manifest is unreadable") from error
    _require(isinstance(document, dict), "release manifest must be an object")
    _exact(document, {
        "schema", "product", "profile", "version", "created_at", "data_format",
        "architectures", "compose", "config_schema", "images", "probes", "recovery",
    }, "release manifest")
    _require(document["schema"] == RELEASE_SCHEMA, "unsupported release schema")
    _require(document["product"] == "ContextOctopus", "unexpected product")
    _require(document["profile"] == "personal", "unexpected release profile")
    _require(isinstance(document["version"], str) and _VERSION.fullmatch(document["version"]), "invalid release version")
    _timestamp(document["created_at"], "created_at")
    _require(isinstance(document["data_format"], int) and document["data_format"] >= 1, "invalid data format")

    architectures = document["architectures"]
    _require(
        isinstance(architectures, list)
        and architectures
        and len(architectures) == len(set(architectures))
        and set(architectures) <= {"amd64", "arm64"},
        "invalid architectures",
    )
    compose = document["compose"]
    config_schema = document["config_schema"]
    _require(isinstance(compose, dict), "compose artifact is required")
    _require(isinstance(config_schema, dict), "config schema artifact is required")
    _exact(compose, {"path", "sha256"}, "compose artifact")
    _exact(config_schema, {"path", "sha256"}, "config schema artifact")
    compose_path = _relative_file(root, compose["path"], compose["sha256"])
    config_schema_path = _relative_file(root, config_schema["path"], config_schema["sha256"])
    _validate_compose_source(compose_path)

    images = document["images"]
    _require(
        isinstance(images, list) and 1 <= len(images) <= 64,
        "release requires between one and 64 images",
    )
    image_names: set[str] = set()
    normalized_images = []
    for image in images:
        _require(isinstance(image, dict), "image must be an object")
        _exact(image, {"name", "reference"}, "image")
        _require(isinstance(image["name"], str) and _ID.fullmatch(image["name"]), "invalid image name")
        _require(image["name"] not in image_names, "duplicate image name")
        _require(
            "hermes" not in image["name"].lower(),
            "Personal release cannot contain a resident Hermes image",
        )
        image_names.add(image["name"])
        reference = image["reference"]
        _require(
            isinstance(reference, str)
            and "@sha256:" in reference
            and _DIGEST.fullmatch("sha256:" + reference.rsplit("@sha256:", 1)[1]),
            "image reference must be pinned by sha256 digest",
        )
        _require(
            "hermes" not in reference.lower(),
            "Personal release cannot contain a resident Hermes image",
        )
        try:
            parse_official_image(
                image["name"], reference, allow_legacy=allow_legacy_panel,
            )
        except DeliveryPolicyError as error:
            raise ReleaseError(str(error)) from error
        normalized_images.append({"name": image["name"], "reference": reference})
    allowed_image_sets = {_CURRENT_IMAGE_NAMES}
    if allow_legacy_panel:
        allowed_image_sets.add(_LEGACY_PANEL_IMAGE_NAMES)
    _require(
        image_names in allowed_image_sets,
        "Personal release must contain the exact official image set",
    )

    probes = document["probes"]
    _require(
        isinstance(probes, list) and 1 <= len(probes) <= 32,
        "release requires between one and 32 probes",
    )
    probe_ids: set[str] = set()
    normalized_probes = []
    for probe in probes:
        _require(isinstance(probe, dict), "probe must be an object")
        _exact(probe, {"id", "url", "statuses"}, "probe")
        _require(isinstance(probe["id"], str) and _ID.fullmatch(probe["id"]), "invalid probe id")
        _require(probe["id"] not in probe_ids, "duplicate probe id")
        probe_ids.add(probe["id"])
        _require(isinstance(probe["url"], str), "probe URL must be a string")
        try:
            parsed = urlparse(probe["url"])
            port = parsed.port
        except ValueError as error:
            raise ReleaseError("probe URL is invalid") from error
        _require(
            parsed.scheme == "http"
            and parsed.hostname in {"127.0.0.1", "::1"}
            and port == 8787
            and parsed.username is None
            and parsed.password is None,
            "probe URL must use the loopback product edge without credentials",
        )
        _require(
            parsed.path.startswith("/")
            and not parsed.path.startswith("//")
            and not parsed.params
            and not parsed.query
            and not parsed.fragment,
            "probe URL must be a local path without parameters",
        )
        statuses = probe["statuses"]
        _require(
            isinstance(statuses, list)
            and 1 <= len(statuses) <= 16
            and all(
                isinstance(status, int)
                and not isinstance(status, bool)
                and 100 <= status <= 599
                for status in statuses
            )
            and len(statuses) == len(set(statuses)),
            "invalid probe statuses",
        )
        normalized_probes.append({"id": probe["id"], "url": probe["url"], "statuses": statuses})

    recovery = document["recovery"]
    _require(isinstance(recovery, dict), "recovery contract is required")
    _exact(recovery, {"complete", "owners", "last_tested_at"}, "recovery")
    _require(recovery["complete"] is True, "release recovery coverage is incomplete")
    _timestamp(recovery["last_tested_at"], "recovery last_tested_at")
    owners = recovery["owners"]
    _require(
        isinstance(owners, list)
        and 1 <= len(owners) <= len(SUPPORTED_RECOVERY_OWNERS)
        and len(owners) == len(set(owners))
        and all(isinstance(owner, str) and _ID.fullmatch(owner) for owner in owners),
        "invalid recovery owners",
    )
    _require(set(owners) <= SUPPORTED_RECOVERY_OWNERS, "unsupported recovery owner")
    _require(
        "oc-owned" in owners or "personal-instance" in owners,
        "complete OC recovery ownership is required",
    )

    return Release(
        root=root,
        version=document["version"],
        data_format=document["data_format"],
        architectures=tuple(architectures),
        compose_path=compose_path,
        config_schema_path=config_schema_path,
        images=tuple(normalized_images),
        probes=tuple(normalized_probes),
        recovery_owners=tuple(owners),
        manifest_sha256="sha256:" + hashlib.sha256(raw).hexdigest(),
    )


def load_installed_release(root: Path) -> Release:
    """Read a current or rollback release, including the retired Panel shape.

    Acquisition, inspection and release building continue to call
    :func:`load_release` and therefore cannot introduce a new Panel release.
    This compatibility path is only for lifecycle state that was installed by
    an earlier trusted product version.
    """
    return load_release(root, allow_legacy_panel=True)


def rejected_inspection(error: ReleaseError) -> dict[str, Any]:
    """Return a stable, path-free error instead of leaking arbitrary input."""
    return {
        "schema": INSPECTION_SCHEMA,
        "product": "ContextOctopus",
        "profile": "personal",
        "content_valid": False,
        "signature_verified": False,
        "installable": False,
        "blockers": ["release-invalid"],
        "error": str(error),
    }
