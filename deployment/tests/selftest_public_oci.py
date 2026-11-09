#!/usr/bin/env python3
"""Offline acceptance for the anonymous exact-digest OCI publication guard."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.build_personal_installer import build_personal_installer
from deployment.public_oci import (
    HttpResult,
    PUBLIC_OCI_SCHEMA,
    PublicOciError,
    publication_images,
    verify_official_image,
    verify_publication_images,
)
from deployment.release_host import ReleaseHostError, build_publication_package

VERSION = "1.2.3-rc.1"
REVISION = "a" * 40
CREATED_AT = "2026-11-04T12:34:56Z"
INSTALLER = (
    "oc.enjoyapier.cloud/contextoctopus/personal/installer@sha256:" + "1" * 64
)
IMAGES = {
    "edge": "oc.enjoyapier.cloud/contextoctopus/personal/edge@sha256:" + "2" * 64,
    "oc-app": "oc.enjoyapier.cloud/contextoctopus/personal/oc-app@sha256:" + "4" * 64,
    "kanboard": "oc.enjoyapier.cloud/contextoctopus/mirror/kanboard@sha256:" + "5" * 64,
    "omnigent": "oc.enjoyapier.cloud/contextoctopus/personal/omnigent@sha256:" + "6" * 64,
    "postgres": "oc.enjoyapier.cloud/contextoctopus/mirror/postgres@sha256:" + "7" * 64,
    "work-automation": "oc.enjoyapier.cloud/contextoctopus/personal/work-automation@sha256:" + "8" * 64,
}
MANIFEST_TYPE = "application/vnd.oci.image.index.v1+json"


def tar_entry(archive: tarfile.TarFile, name: str, content: bytes, mode: int = 0o644) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(content)
    info.mode = mode
    info.mtime = 0
    archive.addfile(info, io.BytesIO(content))


def write_release(path: Path, images: dict[str, str] = IMAGES) -> None:
    release = {
        "schema": "contextoctopus.release/1",
        "product": "ContextOctopus",
        "profile": "personal",
        "version": VERSION,
        "images": [{"name": name, "reference": reference} for name, reference in images.items()],
    }
    members = {
        "compose.yaml": b"services: {}\n",
        "config.schema.json": b"{}\n",
        "release.json": (json.dumps(release, sort_keys=True) + "\n").encode(),
        "release.signature.json": b'{}\n',
    }
    with tarfile.open(path, "w:gz", format=tarfile.GNU_FORMAT) as archive:
        for name in sorted(members):
            tar_entry(archive, name, members[name])


def checksum(path: Path) -> None:
    import hashlib

    path.with_name(path.name + ".sha256").write_text(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n",
        encoding="utf-8",
    )


def publication(root: Path, images: dict[str, str] = IMAGES) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    candidate = root / "candidate"
    candidate.mkdir(mode=0o700)
    installer = candidate / f"contextoctopus-installer-{VERSION}"
    build_personal_installer(installer, version=VERSION, image=INSTALLER)
    release = candidate / f"contextoctopus-personal-{VERSION}.tar.gz"
    write_release(release, images)
    checksum(installer)
    checksum(release)
    result = root / "publication.tar.gz"
    build_publication_package(
        candidate,
        result,
        version=VERSION,
        source_revision=REVISION,
        created_at=CREATED_AT,
    )
    return result


class AnonymousRegistry:
    def __init__(self) -> None:
        self.requests: list[urllib.request.Request] = []
        self.wrong_digest_for: str | None = None
        self.deny_token_for: str | None = None
        self.bad_token_for: str | None = None
        self.unsafe_realm_for: str | None = None

    def __call__(self, request: urllib.request.Request, timeout: int, maximum: int) -> HttpResult:
        self.requests.append(request)
        assert timeout == 20
        parsed = urlsplit(request.full_url)
        authorization = request.get_header("Authorization")
        if parsed.path in {"/token", "/token/"}:
            assert request.method == "GET"
            assert authorization is None
            scope = unquote(parsed.query).split("scope=", 1)[-1]
            if self.deny_token_for and self.deny_token_for in scope:
                return HttpResult(401, {"content-type": "application/json"}, b'{}')
            token = "bad\ntoken" if self.bad_token_for and self.bad_token_for in scope else "anonymous-registry-token"
            body = json.dumps({"token": token}).encode()
            assert len(body) <= maximum
            return HttpResult(200, {"content-type": "application/json"}, body)

        assert request.method == "HEAD"
        marker = "/v2/"
        repository, digest = parsed.path.split(marker, 1)[1].split("/manifests/", 1)
        if authorization is None:
            realm_host = "oc.enjoyapier.cloud"
            if self.unsafe_realm_for and self.unsafe_realm_for in repository:
                realm_host = "127.0.0.1"
            challenge = (
                f'Bearer realm="https://{realm_host}/token",'
                f'service="{parsed.hostname}",scope="repository:{repository}:pull"'
            )
            return HttpResult(401, {"www-authenticate": challenge}, b"")
        assert authorization == "Bearer anonymous-registry-token"
        response_digest = "sha256:" + "0" * 64 if self.wrong_digest_for and self.wrong_digest_for in repository else digest
        return HttpResult(
            200,
            {"docker-content-digest": response_digest, "content-type": MANIFEST_TYPE},
            b"",
        )


def expect_error(action, message: str) -> None:
    try:
        action()
    except PublicOciError as error:
        assert message in str(error), (message, str(error))
    else:
        raise AssertionError(f"expected PublicOciError containing {message!r}")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="contextoctopus-public-oci-") as raw:
        root = Path(raw)
        cli = subprocess.run(
            [sys.executable, str(ROOT / "deployment/public_oci.py"), "--help"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        assert cli.returncode == 0, cli.stderr
        assert "--publication-package" in cli.stdout
        package = publication(root)
        images = publication_images(package)
        assert [image.name for image in images] == ["installer", *IMAGES]
        assert images[3].registry == "oc.enjoyapier.cloud"
        assert images[3].repository == "contextoctopus/mirror/kanboard"

        registry = AnonymousRegistry()
        verified = verify_publication_images(package, registry)
        assert verified["schema"] == PUBLIC_OCI_SCHEMA
        assert verified["ok"] is True
        assert verified["access"] == "anonymous-exact-digest"
        assert verified["image_count"] == 7
        assert len(verified["images"]) == 7
        assert len(registry.requests) == 21
        assert all("Basic " not in (request.get_header("Authorization") or "") for request in registry.requests)

        identity = (
            "oc.enjoyapier.cloud/contextoctopus/official/identity@sha256:"
            + "9" * 64
        )
        identity_registry = AnonymousRegistry()
        identity_result = verify_official_image(
            "official-identity", identity, identity_registry,
        )
        assert identity_result["image_count"] == 1
        assert identity_result["images"][0]["repository"] == "contextoctopus/official/identity"
        assert len(identity_registry.requests) == 3

        wrong = AnonymousRegistry()
        wrong.wrong_digest_for = "personal/oc-app"
        expect_error(
            lambda: verify_publication_images(package, wrong),
            "different manifest digest",
        )

        private = AnonymousRegistry()
        private.deny_token_for = "personal/edge"
        expect_error(
            lambda: verify_publication_images(package, private),
            "not anonymously pullable",
        )

        unsafe = AnonymousRegistry()
        unsafe.unsafe_realm_for = "personal/oc-app"
        expect_error(
            lambda: verify_publication_images(package, unsafe),
            "token realm is unsafe",
        )

        malformed_token = AnonymousRegistry()
        malformed_token.bad_token_for = "personal/edge"
        expect_error(
            lambda: verify_publication_images(package, malformed_token),
            "did not issue an anonymous pull token",
        )

        unsupported = dict(IMAGES)
        unsupported["kanboard"] = "registry.example/kanboard@sha256:" + "6" * 64
        try:
            publication(root / "unsupported", unsupported)
        except ReleaseHostError as error:
            assert "outside official OC custody" in str(error)
        else:
            raise AssertionError("release host accepted an external image registry")

        malformed = root / "malformed.tar.gz"
        malformed.write_bytes(b"not a publication")
        expect_error(lambda: publication_images(malformed), "unreadable")

    print("ContextOctopus public OCI selftest: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
