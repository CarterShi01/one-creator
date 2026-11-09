"""Closed customer-facing delivery policy for ContextOctopus releases.

Git hosting and CI are implementation details.  A Personal installer, release
manifest, or runtime image may only direct a customer to the official OC
origin.  The official origin exposes both immutable release files and the OCI
Distribution API; no customer credential is required for reads.
"""

from __future__ import annotations

import re
from typing import Final

OFFICIAL_ORIGIN: Final = "https://oc.enjoyapier.cloud"
OFFICIAL_REGISTRY: Final = "oc.enjoyapier.cloud"
OFFICIAL_IMAGE_REPOSITORIES: Final[dict[str, str]] = {
    "installer": "contextoctopus/personal/installer",
    "edge": "contextoctopus/personal/edge",
    "oc-app": "contextoctopus/personal/oc-app",
    "kanboard": "contextoctopus/mirror/kanboard",
    "omnigent": "contextoctopus/personal/omnigent",
    "postgres": "contextoctopus/mirror/postgres",
    "work-automation": "contextoctopus/personal/work-automation",
}
OFFICIAL_CONTROL_IMAGE_REPOSITORIES: Final[dict[str, str]] = {
    "official-identity": "contextoctopus/official/identity",
}
# Historical Personal releases carried Panel as a separate image.  It is not
# part of the current publication set, but an already-installed signed release
# must remain readable so that backup, update and rollback can retire it safely.
LEGACY_OFFICIAL_IMAGE_REPOSITORIES: Final[dict[str, str]] = {
    "panel": "contextoctopus/personal/panel",
}

_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_REFERENCE = re.compile(
    rf"{re.escape(OFFICIAL_REGISTRY)}/"
    r"(?P<repository>[a-z0-9]+(?:[._-][a-z0-9]+)*(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)*)"
    r"@(?P<digest>sha256:[0-9a-f]{64})",
)


class DeliveryPolicyError(ValueError):
    """A customer-facing artifact points outside official OC custody."""


def official_repository(name: str) -> str:
    try:
        return {
            **OFFICIAL_IMAGE_REPOSITORIES,
            **OFFICIAL_CONTROL_IMAGE_REPOSITORIES,
        }[name]
    except KeyError as error:
        raise DeliveryPolicyError("unknown official image name") from error


def official_image_prefix(name: str) -> str:
    return f"{OFFICIAL_REGISTRY}/{official_repository(name)}"


def parse_official_image(
    name: str,
    reference: object,
    *,
    allow_legacy: bool = False,
) -> tuple[str, str]:
    """Return repository and digest for one exact official image reference."""
    if not isinstance(reference, str):
        raise DeliveryPolicyError(f"{name} image reference is not a string")
    match = _REFERENCE.fullmatch(reference)
    if match is None or not _DIGEST.fullmatch(match.group("digest")):
        raise DeliveryPolicyError(
            f"{name} image must use the official OC registry and a sha256 digest",
        )
    try:
        expected = official_repository(name)
    except DeliveryPolicyError:
        if not allow_legacy or name not in LEGACY_OFFICIAL_IMAGE_REPOSITORIES:
            raise
        expected = LEGACY_OFFICIAL_IMAGE_REPOSITORIES[name]
    if match.group("repository") != expected:
        raise DeliveryPolicyError(f"{name} image uses the wrong official repository")
    return match.group("repository"), match.group("digest")


def official_image_reference(name: str, digest: str) -> str:
    if not isinstance(digest, str) or _DIGEST.fullmatch(digest) is None:
        raise DeliveryPolicyError("official image digest is invalid")
    return f"{official_image_prefix(name)}@{digest}"


__all__ = [
    "DeliveryPolicyError",
    "LEGACY_OFFICIAL_IMAGE_REPOSITORIES",
    "OFFICIAL_CONTROL_IMAGE_REPOSITORIES",
    "OFFICIAL_IMAGE_REPOSITORIES",
    "OFFICIAL_ORIGIN",
    "OFFICIAL_REGISTRY",
    "official_image_prefix",
    "official_image_reference",
    "official_repository",
    "parse_official_image",
]
