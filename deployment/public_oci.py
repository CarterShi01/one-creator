#!/usr/bin/env python3
"""Verify exact Personal-publication or official-control OCI image access."""

from __future__ import annotations

import argparse
import json
import re
import stat
import sys
import tarfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from email.message import Message
from io import BytesIO
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlencode, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.delivery import (
    DeliveryPolicyError,
    OFFICIAL_REGISTRY,
    official_image_prefix,
    parse_official_image,
)

PUBLIC_OCI_SCHEMA = "contextoctopus.public-oci-verification/1"
PUBLICATION_SCHEMA = "contextoctopus.personal-release-publication/1"
RELEASE_SCHEMA = "contextoctopus.release/1"

_VERSION = re.compile(
    r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?",
)
_INSTALLER_IMAGE = re.compile(
    re.escape(official_image_prefix("installer")) + r"@sha256:[0-9a-f]{64}",
)
_RELEASE_IMAGE_NAMES = (
    "edge", "oc-app", "kanboard", "omnigent", "postgres",
    "work-automation",
)
_MAX_PACKAGE_BYTES = 64 * 1024 * 1024
_MAX_RELEASE_BYTES = 32 * 1024 * 1024
_MAX_INSTALLER_BYTES = 1024 * 1024
_MAX_METADATA_BYTES = 64 * 1024
_MAX_TOKEN_BYTES = 16 * 1024
_TIMEOUT_SECONDS = 20
_MANIFEST_ACCEPT = ", ".join((
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
))
_MANIFEST_TYPES = frozenset(part.strip() for part in _MANIFEST_ACCEPT.split(","))
_TOKEN_HOSTS = {OFFICIAL_REGISTRY: frozenset({OFFICIAL_REGISTRY})}


class PublicOciError(RuntimeError):
    """The release cannot be proven anonymously retrievable by exact digest."""


@dataclass(frozen=True)
class HttpResult:
    status: int
    headers: dict[str, str]
    body: bytes


@dataclass(frozen=True)
class ImageReference:
    name: str
    reference: str
    registry: str
    repository: str
    digest: str


Transport = Callable[[urllib.request.Request, int, int], HttpResult]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PublicOciError("publication JSON contains a duplicate key")
        result[key] = value
    return result


def _json_object(raw: bytes, label: str) -> dict[str, Any]:
    if len(raw) > _MAX_METADATA_BYTES:
        raise PublicOciError(f"{label} exceeds its size limit")
    try:
        document = json.loads(raw, object_pairs_hook=_pairs)
    except PublicOciError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PublicOciError(f"{label} is not canonical JSON") from error
    if not isinstance(document, dict):
        raise PublicOciError(f"{label} must contain one JSON object")
    return document


def _bounded_members(raw: bytes, expected: set[str], label: str) -> dict[str, bytes]:
    members: dict[str, bytes] = {}
    try:
        with tarfile.open(fileobj=BytesIO(raw), mode="r:gz") as archive:
            for member in archive:
                if (
                    member.name not in expected
                    or member.name in members
                    or not member.isfile()
                    or member.size <= 0
                    or member.pax_headers
                ):
                    raise PublicOciError(f"{label} has unsafe or unexpected members")
                maximum = _MAX_RELEASE_BYTES if member.name.endswith(".tar.gz") else _MAX_INSTALLER_BYTES
                if member.name.endswith((".json", ".sha256")):
                    maximum = _MAX_METADATA_BYTES
                if member.size > maximum:
                    raise PublicOciError(f"{label} member exceeds its size limit")
                stream = archive.extractfile(member)
                if stream is None:
                    raise PublicOciError(f"{label} member is unreadable")
                content = stream.read(maximum + 1)
                if len(content) != member.size:
                    raise PublicOciError(f"{label} member size is inconsistent")
                members[member.name] = content
    except PublicOciError:
        raise
    except (OSError, tarfile.TarError) as error:
        raise PublicOciError(f"{label} is unreadable") from error
    if set(members) != expected:
        raise PublicOciError(f"{label} does not contain its closed artifact set")
    return members


def _parse_reference(name: str, reference: Any) -> ImageReference:
    try:
        repository, digest = parse_official_image(name, reference)
    except DeliveryPolicyError as error:
        raise PublicOciError(str(error)) from error
    return ImageReference(name, str(reference), OFFICIAL_REGISTRY, repository, digest)


def publication_images(package: Path) -> list[ImageReference]:
    """Read the closed publication and return its installer plus release images."""
    try:
        info = package.lstat()
    except OSError as error:
        raise PublicOciError("publication package is unavailable") from error
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_size <= 0
        or info.st_size > _MAX_PACKAGE_BYTES
    ):
        raise PublicOciError("publication package must be one bounded single-link file")
    try:
        raw = package.read_bytes()
    except OSError as error:
        raise PublicOciError("publication package is unreadable") from error

    # publication.json is read once to derive the exact versioned member names.
    try:
        with tarfile.open(fileobj=BytesIO(raw), mode="r:gz") as archive:
            candidates = []
            for count, member in enumerate(archive, start=1):
                if (
                    count > 5
                    or not member.isfile()
                    or member.size <= 0
                    or member.size > _MAX_RELEASE_BYTES
                    or member.pax_headers
                ):
                    raise PublicOciError("publication package has unsafe or excess members")
                if member.name == "publication.json":
                    candidates.append(member)
            if len(candidates) != 1 or not candidates[0].isfile() or candidates[0].size > _MAX_METADATA_BYTES:
                raise PublicOciError("publication metadata is missing or ambiguous")
            stream = archive.extractfile(candidates[0])
            if stream is None:
                raise PublicOciError("publication metadata is unreadable")
            publication = _json_object(stream.read(_MAX_METADATA_BYTES + 1), "publication metadata")
    except PublicOciError:
        raise
    except (OSError, tarfile.TarError) as error:
        raise PublicOciError("publication package is unreadable") from error
    version = publication.get("version")
    if publication.get("schema") != PUBLICATION_SCHEMA or not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise PublicOciError("publication metadata has an invalid identity")
    installer_name = f"contextoctopus-installer-{version}"
    release_name = f"contextoctopus-personal-{version}.tar.gz"
    outer_names = {
        "publication.json",
        installer_name,
        f"{installer_name}.sha256",
        release_name,
        f"{release_name}.sha256",
    }
    outer = _bounded_members(raw, outer_names, "publication package")

    try:
        installer_source = outer[installer_name].decode("utf-8")
    except UnicodeDecodeError as error:
        raise PublicOciError("installer launcher is not UTF-8") from error
    installer_matches = _INSTALLER_IMAGE.findall(installer_source)
    if len(installer_matches) != 1:
        raise PublicOciError("installer launcher does not contain one fixed runtime image")

    inner_expected = {"compose.yaml", "config.schema.json", "release.json", "release.signature.json"}
    release_members = _bounded_members(outer[release_name], inner_expected, "Personal release archive")
    release = _json_object(release_members["release.json"], "Personal release manifest")
    if (
        release.get("schema") != RELEASE_SCHEMA
        or release.get("product") != "ContextOctopus"
        or release.get("profile") != "personal"
        or release.get("version") != version
    ):
        raise PublicOciError("Personal release manifest does not match the publication")
    rows = release.get("images")
    if not isinstance(rows, list) or len(rows) != len(_RELEASE_IMAGE_NAMES):
        raise PublicOciError("Personal release manifest does not contain the fixed image set")
    by_name: dict[str, ImageReference] = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"name", "reference"}:
            raise PublicOciError("Personal release image row is invalid")
        row_name = row.get("name")
        if not isinstance(row_name, str) or row_name in by_name:
            raise PublicOciError("Personal release image names are invalid or duplicated")
        by_name[row_name] = _parse_reference(row_name, row.get("reference"))
    if tuple(by_name) != _RELEASE_IMAGE_NAMES:
        raise PublicOciError("Personal release image ordering or names changed")
    return [_parse_reference("installer", installer_matches[0]), *by_name.values()]


def _headers(message: Message) -> dict[str, str]:
    return {key.lower(): value.strip() for key, value in message.items()}


def _network_transport(request: urllib.request.Request, timeout: int, maximum: int) -> HttpResult:
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        response = opener.open(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        body = error.read(maximum + 1) if maximum else b""
        if len(body) > maximum:
            raise PublicOciError("registry error response exceeds its size limit") from error
        return HttpResult(error.code, _headers(error.headers), body)
    except (OSError, urllib.error.URLError) as error:
        raise PublicOciError("public OCI registry is unreachable") from error
    with response:
        body = response.read(maximum + 1) if maximum else b""
        if len(body) > maximum:
            raise PublicOciError("registry response exceeds its size limit")
        return HttpResult(response.status, _headers(response.headers), body)


def _challenge(value: str, image: ImageReference) -> str:
    scheme, separator, raw = value.partition(" ")
    if not separator or scheme.lower() != "bearer":
        raise PublicOciError(f"{image.name} registry did not offer anonymous Bearer access")
    try:
        params = urllib.request.parse_keqv_list(urllib.request.parse_http_list(raw))
    except (AttributeError, ValueError) as error:
        raise PublicOciError(f"{image.name} registry challenge is invalid") from error
    if set(params) != {"realm", "service", "scope"}:
        raise PublicOciError(f"{image.name} registry challenge has unexpected fields")
    expected_scope = f"repository:{image.repository}:pull"
    if params["scope"] != expected_scope or not params["service"] or len(params["service"]) > 200:
        raise PublicOciError(f"{image.name} registry challenge changed the pull scope")
    parsed = urlsplit(params["realm"])
    allowed_hosts = _TOKEN_HOSTS[image.registry]
    if (
        parsed.scheme != "https"
        or parsed.hostname not in allowed_hosts
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in {None, 443}
        or parsed.query
        or parsed.fragment
    ):
        raise PublicOciError(f"{image.name} registry token realm is unsafe")
    query = urlencode({"service": params["service"], "scope": expected_scope})
    return urlunsplit(("https", parsed.netloc, parsed.path, query, ""))


def _token(document: bytes, image: ImageReference) -> str:
    parsed = _json_object(document, f"{image.name} registry token response")
    if set(parsed) - {"token", "access_token", "expires_in", "issued_at"}:
        raise PublicOciError(f"{image.name} registry token response has unexpected fields")
    token = parsed.get("token", parsed.get("access_token"))
    if (
        not isinstance(token, str)
        or not token
        or len(token) > 8192
        or any(ord(character) < 0x21 or ord(character) > 0x7E for character in token)
    ):
        raise PublicOciError(f"{image.name} registry did not issue an anonymous pull token")
    return token


def _manifest_request(image: ImageReference, token: str | None = None) -> urllib.request.Request:
    url = f"https://{image.registry}/v2/{image.repository}/manifests/{image.digest}"
    headers = {"Accept": _MANIFEST_ACCEPT, "User-Agent": "ContextOctopus-Publication-Guard/1"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    return urllib.request.Request(url, headers=headers, method="HEAD")


def verify_image(image: ImageReference, transport: Transport = _network_transport) -> dict[str, str]:
    first = transport(_manifest_request(image), _TIMEOUT_SECONDS, 0)
    response = first
    if first.status == 401:
        challenge = first.headers.get("www-authenticate", "")
        token_url = _challenge(challenge, image)
        token_request = urllib.request.Request(
            token_url,
            headers={"Accept": "application/json", "User-Agent": "ContextOctopus-Publication-Guard/1"},
            method="GET",
        )
        token_response = transport(token_request, _TIMEOUT_SECONDS, _MAX_TOKEN_BYTES)
        if token_response.status != 200:
            raise PublicOciError(f"{image.name} image is not anonymously pullable")
        response = transport(
            _manifest_request(image, _token(token_response.body, image)),
            _TIMEOUT_SECONDS,
            0,
        )
    if response.status != 200:
        raise PublicOciError(f"{image.name} image is not anonymously pullable")
    if response.headers.get("docker-content-digest", "") != image.digest:
        raise PublicOciError(f"{image.name} registry returned a different manifest digest")
    media_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type not in _MANIFEST_TYPES:
        raise PublicOciError(f"{image.name} registry returned an unsupported manifest type")
    return {
        "name": image.name,
        "registry": image.registry,
        "repository": image.repository,
        "digest": image.digest,
    }


def verify_publication_images(
    package: Path,
    transport: Transport = _network_transport,
) -> dict[str, object]:
    images = publication_images(package)
    verified = [verify_image(image, transport) for image in images]
    return {
        "schema": PUBLIC_OCI_SCHEMA,
        "ok": True,
        "access": "anonymous-exact-digest",
        "image_count": len(verified),
        "images": verified,
    }


def verify_official_image(
    name: str,
    reference: str,
    transport: Transport = _network_transport,
) -> dict[str, object]:
    """Prove one non-Personal official image is anonymously readable by digest."""
    image = _parse_reference(name, reference)
    verified = verify_image(image, transport)
    return {
        "schema": PUBLIC_OCI_SCHEMA,
        "ok": True,
        "access": "anonymous-exact-digest",
        "image_count": 1,
        "images": [verified],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publication-package", type=Path)
    parser.add_argument("--image-name")
    parser.add_argument("--image-reference")
    args = parser.parse_args(argv)
    if (args.image_name is None) != (args.image_reference is None):
        parser.error("--image-name and --image-reference must be supplied together")
    if args.publication_package is None and args.image_name is None:
        parser.error("one publication package or official image is required")
    if args.publication_package is not None and args.image_name is not None:
        parser.error("publication and single-image verification are separate operations")
    try:
        if args.publication_package is not None:
            result = verify_publication_images(args.publication_package)
        else:
            result = verify_official_image(args.image_name, args.image_reference)
    except PublicOciError as error:
        print(json.dumps({"schema": PUBLIC_OCI_SCHEMA, "ok": False, "reason": str(error)}, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
