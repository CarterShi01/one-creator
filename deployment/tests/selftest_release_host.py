#!/usr/bin/env python3
"""Executable offline acceptance for the immutable Personal release host."""

from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.build_personal_installer import build_personal_installer
from deployment.release_host import (
    PUBLIC_VERIFICATION_SCHEMA,
    PUBLICATION_SCHEMA,
    RECEIPT_SCHEMA,
    ReleaseHostError,
    build_publication_package,
    load_publication,
    receive_publication,
    verify_publication,
    verify_receipt,
)

VERSION = "1.2.3-rc.1"
REVISION = "a" * 40
CREATED_AT = "2026-11-04T12:34:56Z"
IMAGE = (
    "oc.enjoyapier.cloud/contextoctopus/personal/installer@sha256:"
    + "b" * 64
)
IMAGES = {
    "edge": "oc.enjoyapier.cloud/contextoctopus/personal/edge@sha256:" + "1" * 64,
    "panel": "oc.enjoyapier.cloud/contextoctopus/personal/panel@sha256:" + "2" * 64,
    "oc-app": "oc.enjoyapier.cloud/contextoctopus/personal/oc-app@sha256:" + "3" * 64,
    "kanboard": "oc.enjoyapier.cloud/contextoctopus/mirror/kanboard@sha256:" + "4" * 64,
    "omnigent": "oc.enjoyapier.cloud/contextoctopus/personal/omnigent@sha256:" + "5" * 64,
    "postgres": "oc.enjoyapier.cloud/contextoctopus/mirror/postgres@sha256:" + "6" * 64,
    "work-automation": "oc.enjoyapier.cloud/contextoctopus/personal/work-automation@sha256:" + "7" * 64,
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tar_entry(archive: tarfile.TarFile, name: str, content: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(content)
    info.mode = 0o644
    info.mtime = 0
    archive.addfile(info, io.BytesIO(content))


def write_release(path: Path, version: str = VERSION) -> None:
    release = {
        "schema": "contextoctopus.release/1",
        "product": "ContextOctopus",
        "profile": "personal",
        "version": version,
        "images": [
            {"name": name, "reference": reference}
            for name, reference in IMAGES.items()
        ],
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


def portable_checksum(path: Path) -> None:
    path.with_name(path.name + ".sha256").write_text(
        f"{sha256(path)}  {path.name}\n",
        encoding="utf-8",
    )


def candidate(root: Path, *, installer_suffix: str = "") -> Path:
    root.mkdir(mode=0o700)
    installer = root / f"contextoctopus-installer-{VERSION}"
    build_personal_installer(installer, version=VERSION, image=IMAGE)
    if installer_suffix:
        installer.write_text(installer.read_text() + installer_suffix, encoding="utf-8")
    release = root / f"contextoctopus-personal-{VERSION}.tar.gz"
    write_release(release)
    portable_checksum(installer)
    portable_checksum(release)
    return root


def package(candidate_root: Path, destination: Path) -> dict[str, object]:
    return build_publication_package(
        candidate_root,
        destination,
        version=VERSION,
        source_revision=REVISION,
        created_at=CREATED_AT,
    )


def expect_error(action, message: str) -> None:
    try:
        action()
    except ReleaseHostError as error:
        assert message in str(error), (message, str(error))
    else:
        raise AssertionError(f"expected ReleaseHostError containing {message!r}")


def main() -> int:
    registry_root = ROOT / "deployment" / "release-registry"
    registry_installer = (registry_root / "install-host.sh").read_text(encoding="utf-8")
    nginx_ordering = (registry_root / "nginx-after-release-registry.conf").read_text(
        encoding="utf-8"
    )
    assert "nginx-after-release-registry.conf" in registry_installer
    assert "/etc/systemd/system/nginx.service.d/contextoctopus-release-registry.conf" in registry_installer
    assert "After=docker.service contextoctopus-release-registry.service" in nginx_ordering

    with tempfile.TemporaryDirectory(prefix="contextoctopus-release-host-") as raw:
        base = Path(raw)
        source = candidate(base / "candidate")
        first = base / "publication-first.tar.gz"
        second = base / "publication-second.tar.gz"
        first_result = package(source, first)
        package(source, second)
        assert first.read_bytes() == second.read_bytes()
        assert first_result["package_sha256"] == sha256(first)
        assert first_result["schema"] == PUBLICATION_SCHEMA

        with tarfile.open(first, "r:gz") as archive:
            members = archive.getmembers()
        names = {member.name for member in members}
        assert names == {
            "publication.json",
            f"contextoctopus-installer-{VERSION}",
            f"contextoctopus-installer-{VERSION}.sha256",
            f"contextoctopus-personal-{VERSION}.tar.gz",
            f"contextoctopus-personal-{VERSION}.tar.gz.sha256",
        }
        assert all(member.isfile() and not member.pax_headers for member in members)

        release_root = base / "public"
        release_root.mkdir(mode=0o700)
        receipt = receive_publication(io.BytesIO(first.read_bytes()), release_root)
        assert receipt["schema"] == RECEIPT_SCHEMA
        assert receipt["status"] == "published"
        assert receipt["installer_url"] == (
            f"https://oc.enjoyapier.cloud/releases/personal/{VERSION}/"
            f"contextoctopus-installer-{VERSION}"
        )
        published = release_root / "personal" / VERSION
        document = load_publication(published)
        assert document["source_revision"] == REVISION
        assert stat.S_IMODE(published.stat().st_mode) == 0o555
        assert stat.S_IMODE((published / f"contextoctopus-installer-{VERSION}").stat().st_mode) == 0o555
        assert not list((release_root / ".incoming").glob("receive-*"))

        retry = receive_publication(io.BytesIO(first.read_bytes()), release_root)
        assert retry["status"] == "already-published"

        receipt_path = base / "receipt.json"
        receipt_path.write_text(json.dumps(receipt, sort_keys=True) + "\n", encoding="utf-8")
        assert verify_receipt(receipt_path, first) == receipt
        tampered_receipt = dict(receipt)
        tampered_receipt["installer_sha256"] = "0" * 64
        receipt_path.write_text(json.dumps(tampered_receipt) + "\n", encoding="utf-8")
        expect_error(
            lambda: verify_receipt(receipt_path, first),
            "does not match",
        )
        receipt_path.write_text(json.dumps(receipt, sort_keys=True) + "\n", encoding="utf-8")

        with tarfile.open(first, "r:gz") as archive:
            package_bytes = {
                member.name: archive.extractfile(member).read()  # type: ignore[union-attr]
                for member in archive.getmembers()
            }
        url_bytes = {
            receipt["publication_url"]: package_bytes["publication.json"],
            receipt["installer_url"]: package_bytes[f"contextoctopus-installer-{VERSION}"],
            f"{receipt['installer_url']}.sha256": package_bytes[
                f"contextoctopus-installer-{VERSION}.sha256"
            ],
            receipt["release_url"]: package_bytes[f"contextoctopus-personal-{VERSION}.tar.gz"],
            f"{receipt['release_url']}.sha256": package_bytes[
                f"contextoctopus-personal-{VERSION}.tar.gz.sha256"
            ],
        }

        class PublicResponse(io.BytesIO):
            def __init__(self, content: bytes, url: str, *, secure_headers: bool = True):
                super().__init__(content)
                self.status = 200
                self._url = url
                self.headers = {
                    "Content-Length": str(len(content)),
                    "Cache-Control": "public, max-age=31536000, immutable",
                    "Strict-Transport-Security": "max-age=31536000",
                    "X-Content-Type-Options": "nosniff",
                }
                if not secure_headers:
                    self.headers.pop("Strict-Transport-Security")

            def geturl(self) -> str:
                return self._url

        def public_opener(request, timeout):
            assert timeout == 60
            return PublicResponse(url_bytes[request.full_url], request.full_url)

        public_verification = verify_publication(
            receipt_path,
            first,
            opener=public_opener,
        )
        assert public_verification["schema"] == PUBLIC_VERIFICATION_SCHEMA
        assert public_verification["artifact_count"] == 5
        assert all(not row["redirected"] for row in public_verification["artifacts"])

        def redirecting_opener(request, timeout):
            return PublicResponse(url_bytes[request.full_url], request.full_url + "?redirected")

        expect_error(
            lambda: verify_publication(receipt_path, first, opener=redirecting_opener),
            "redirected",
        )

        def weak_headers_opener(request, timeout):
            return PublicResponse(url_bytes[request.full_url], request.full_url, secure_headers=False)

        expect_error(
            lambda: verify_publication(receipt_path, first, opener=weak_headers_opener),
            "HSTS",
        )

        divergent_source = candidate(base / "divergent", installer_suffix="\n# divergent\n")
        divergent = base / "divergent.tar.gz"
        package(divergent_source, divergent)
        expect_error(
            lambda: receive_publication(io.BytesIO(divergent.read_bytes()), release_root),
            "different bytes",
        )

        invalid_checksum_source = candidate(base / "absolute-checksum")
        invalid_installer = invalid_checksum_source / f"contextoctopus-installer-{VERSION}"
        invalid_installer.with_name(invalid_installer.name + ".sha256").write_text(
            f"{sha256(invalid_installer)}  /runner/dist/{invalid_installer.name}\n",
            encoding="utf-8",
        )
        expect_error(
            lambda: package(invalid_checksum_source, base / "invalid-checksum.tar.gz"),
            "portable SHA-256 line",
        )

        traversal = base / "traversal.tar.gz"
        with tarfile.open(traversal, "w:gz", format=tarfile.GNU_FORMAT) as archive:
            tar_entry(archive, "../escaped", b"bad")
        isolated_root = base / "isolated"
        isolated_root.mkdir(mode=0o700)
        expect_error(
            lambda: receive_publication(io.BytesIO(traversal.read_bytes()), isolated_root),
            "unsafe member",
        )
        assert not (base / "escaped").exists()

        cli_root = base / "cli-root"
        cli_root.mkdir(mode=0o700)
        command = [
            sys.executable,
            str(ROOT / "deployment/release_host.py"),
            "receive",
            "--release-root",
            str(cli_root),
        ]
        rejected = subprocess.run(command, input=first.read_bytes(), capture_output=True, check=False)
        assert rejected.returncode == 1
        assert b"exact forced SSH command" in rejected.stdout
        accepted = subprocess.run(
            command,
            input=first.read_bytes(),
            capture_output=True,
            check=False,
            env={**os.environ, "SSH_ORIGINAL_COMMAND": "publish-personal-release"},
        )
        assert accepted.returncode == 0, accepted.stdout + accepted.stderr
        assert json.loads(accepted.stdout)["status"] == "published"

        concurrent_root = base / "concurrent-root"
        concurrent_root.mkdir(mode=0o700)
        concurrent_command = [
            sys.executable,
            str(ROOT / "deployment/release_host.py"),
            "receive",
            "--release-root",
            str(concurrent_root),
        ]
        concurrent_env = {**os.environ, "SSH_ORIGINAL_COMMAND": "publish-personal-release"}
        processes = [
            subprocess.Popen(
                concurrent_command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=concurrent_env,
            )
            for _ in range(2)
        ]
        results = [process.communicate(first.read_bytes(), timeout=20) for process in processes]
        assert all(process.returncode == 0 for process in processes), results
        statuses = {json.loads(stdout)["status"] for stdout, _stderr in results}
        assert statuses == {"published", "already-published"}

        member_overflow = base / "member-overflow.tar.gz"
        with tarfile.open(member_overflow, "w:gz", format=tarfile.GNU_FORMAT) as archive:
            for index in range(6):
                tar_entry(archive, f"member-{index}", b"x")
        overflow_root = base / "overflow-root"
        overflow_root.mkdir(mode=0o700)
        expect_error(
            lambda: receive_publication(io.BytesIO(member_overflow.read_bytes()), overflow_root),
            "unsafe member",
        )

        transport_root = base / "transport-root"
        transport_root.mkdir(mode=0o700)
        fake_bin = base / "fake-bin"
        fake_bin.mkdir(mode=0o700)
        fake_ssh = fake_bin / "ssh"
        transport_args = base / "transport-ssh-args"
        fake_ssh.write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            f"printf '%s\\n' \"$@\" > {transport_args}\n"
            f"export SSH_ORIGINAL_COMMAND=publish-personal-release\n"
            f"exec {sys.executable} {ROOT / 'deployment/release_host.py'} receive "
            f"--release-root {transport_root}\n",
            encoding="utf-8",
        )
        fake_keygen = fake_bin / "ssh-keygen"
        fake_keygen.write_text("#!/usr/bin/env sh\nexit 0\n", encoding="utf-8")
        os.chmod(fake_ssh, 0o700)
        os.chmod(fake_keygen, 0o700)
        publisher_key = base / "publisher-key"
        publisher_key.write_text("fixture-private-key\n", encoding="utf-8")
        os.chmod(publisher_key, 0o600)
        known_hosts = base / "known-hosts"
        known_hosts.write_text("[release.example]:2222 ssh-ed25519 AAAAfixture\n", encoding="utf-8")
        os.chmod(known_hosts, 0o600)
        transport_receipt = base / "transport-receipt.json"
        transport_env = {
            **os.environ,
            "PATH": f"{fake_bin}:{Path(sys.executable).parent}:/usr/bin:/bin",
            "CONTEXTOCTOPUS_PUBLISH_OFFICIAL_RELEASE": "YES",
            "RELEASE_PUBLISH_HOST": "release.example",
            "RELEASE_PUBLISH_PORT": "2222",
            "RELEASE_PUBLISH_USER": "contextoctopus-release",
            "RELEASE_PUBLISH_KEY_PATH": str(publisher_key),
            "RELEASE_PUBLISH_KNOWN_HOSTS_PATH": str(known_hosts),
            "RELEASE_PUBLICATION_PACKAGE_PATH": str(first),
            "RELEASE_PUBLICATION_RECEIPT_PATH": str(transport_receipt),
        }
        transport = subprocess.run(
            [str(ROOT / "deployment/release-host/publish-package.sh")],
            capture_output=True,
            check=False,
            env=transport_env,
        )
        assert transport.returncode == 0, transport.stdout + transport.stderr
        assert json.loads(transport_receipt.read_bytes())["status"] == "published"
        assert stat.S_IMODE(transport_receipt.stat().st_mode) == 0o600
        ssh_arguments = transport_args.read_text(encoding="utf-8").splitlines()
        assert "-p" in ssh_arguments and "2222" in ssh_arguments
        assert "ConnectTimeout=15" in ssh_arguments
        assert "ServerAliveInterval=15" in ssh_arguments
        assert "ServerAliveCountMax=2" in ssh_arguments

        unguarded_env = dict(transport_env)
        unguarded_env.pop("CONTEXTOCTOPUS_PUBLISH_OFFICIAL_RELEASE")
        unguarded_env["RELEASE_PUBLICATION_RECEIPT_PATH"] = str(base / "must-not-exist.json")
        unguarded = subprocess.run(
            [str(ROOT / "deployment/release-host/publish-package.sh")],
            capture_output=True,
            check=False,
            env=unguarded_env,
        )
        assert unguarded.returncode != 0
        assert b"external mutation" in unguarded.stderr
        assert not (base / "must-not-exist.json").exists()

    print(json.dumps({
        "schema": "contextoctopus.release-host-selftest/1",
        "ok": True,
        "checks": [
            "deterministic-package",
            "portable-checksums",
            "closed-member-set",
            "atomic-publication",
            "idempotent-retry",
            "divergent-overwrite-refused",
            "traversal-refused",
            "forced-command-required",
            "receipt-bound-to-package",
            "public-byte-identity",
            "redirect-and-header-policy-enforced",
            "concurrent-publication-serialized",
            "extraction-budget-enforced",
            "pinned-ssh-transport",
            "external-mutation-guard",
        ],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
