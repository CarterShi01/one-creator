"""Offline tests for signed runtime releases and their publication."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from deployment import release_host
from deployment.native import release

VERSION = "3.1.0"
RELEASE_ID = "3.1.0-abcdefabcdef"
BASE = "https://oc.enjoyapier.cloud/releases"


def _bundle(root: Path, platform: str, release_id: str = RELEASE_ID) -> Path:
    bundle = root / f"bundle-{platform}"
    for directory in ("python/bin", "product/deployment", "envs/core", "edge", "web"):
        (bundle / directory).mkdir(parents=True)
    (bundle / "python/bin/python3.12").write_text("#!/bin/sh\n")
    os.chmod(bundle / "python/bin/python3.12", 0o755)
    os.symlink("python3.12", bundle / "python/bin/python3")
    (bundle / "edge/caddy").write_text(platform)
    os.chmod(bundle / "edge/caddy", 0o755)
    (bundle / "web/index.html").write_text("<html>")
    library = {"file": "_oc_native.so", "sha256": hashlib.sha256(platform.encode()).hexdigest()}
    (bundle / "product/_oc_native.so").write_text(platform)
    (bundle / "product/product-protection.json").write_text(json.dumps(
        {"schema": "contextoctopus.product-protection/1", "library": library}))
    (bundle / "runtime.json").write_text(json.dumps({
        "schema": "contextoctopus.native-bundle/1", "release_id": release_id, "platform": platform,
        "protection": {"library": library}}))
    return bundle


class ReleaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        key = Ed25519PrivateKey.generate()
        self.key_path = self.root / "release.pem"
        self.key_path.write_bytes(key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        os.chmod(self.key_path, 0o600)
        self.public = base64.b64encode(key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
        self.release = self.root / "release"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def build(self) -> dict:
        for platform in release_host.PLATFORMS:
            release.package_runtime(_bundle(self.root, platform), platform, VERSION, self.release)
        return release.sign_release(self.release, version=VERSION, source_revision="a" * 40,
                                    private_key=self.key_path, expected_public_key_b64=self.public,
                                    created_at="2026-11-09T00:00:00Z")

    def test_packaging_is_deterministic_and_keeps_modes_and_links(self) -> None:
        bundle = _bundle(self.root, "linux-x86_64")
        native = bundle / "envs/core/native-extension.so"
        native.write_bytes(b"native-extension")
        os.link(native, bundle / "product/deployment/native-extension.so")
        first = release.package_runtime(bundle, "linux-x86_64", VERSION, self.root / "a").read_bytes()
        os.utime(bundle / "runtime.json", (1, 1))
        second = release.package_runtime(bundle, "linux-x86_64", VERSION, self.root / "b").read_bytes()
        self.assertEqual(first, second)
        with tarfile.open(fileobj=io.BytesIO(first)) as archive:
            self.assertTrue(archive.getmember("python/bin/python3").issym())
            hardlink = archive.getmember("product/deployment/native-extension.so")
            self.assertTrue(hardlink.islnk())
            self.assertEqual(hardlink.linkname, "envs/core/native-extension.so")
            self.assertEqual(archive.getmember("edge/caddy").mode, 0o755)
            self.assertEqual(archive.getmember("runtime.json").mode, 0o644)
        with self.assertRaises(release.ReleaseError):  # a desktop bundle is not a server release
            (bundle / "edge" / "caddy").unlink()
            release.package_runtime(bundle, "linux-x86_64", VERSION, self.root / "c")

    def test_only_a_protected_bundle_can_be_packaged(self) -> None:
        bundle = _bundle(self.root, "linux-x86_64")
        (bundle / "product/deployment/pairing.py").write_text("secret = 1\n")
        with self.assertRaisesRegex(release.ReleaseError, "source in a release bundle"):
            release.package_runtime(bundle, "linux-x86_64", VERSION, self.root / "a")
        (bundle / "product/deployment/pairing.py").unlink()
        (bundle / "product/_oc_native.so").write_text("another library")
        with self.assertRaisesRegex(release.ReleaseError, "does not match its protection receipt"):
            release.package_runtime(bundle, "linux-x86_64", VERSION, self.root / "a")
        manifest = json.loads((bundle / "runtime.json").read_text())
        manifest["protection"] = None  # built with --source-product
        (bundle / "runtime.json").write_text(json.dumps(manifest))
        with self.assertRaisesRegex(release.ReleaseError, "must be built protected"):
            release.package_runtime(bundle, "linux-x86_64", VERSION, self.root / "a")

    def test_signature_binds_the_manifest_to_the_pinned_key(self) -> None:
        self.build()
        manifest = (self.release / "release.json").read_bytes()
        signature = (self.release / "release.json.sig").read_bytes()
        verified = release.verify_manifest(manifest, signature, public_key_b64=self.public)
        self.assertEqual(verified["release_id"], RELEASE_ID)
        with self.assertRaises(release.ReleaseError):
            release.verify_manifest(manifest.replace(b"3.1.0", b"3.1.1"), signature,
                                    public_key_b64=self.public)
        with self.assertRaises(release.ReleaseError):  # the product's real key did not sign this
            release.verify_manifest(manifest, signature)

    def publish(self) -> tuple[Path, Path, dict]:
        self.build()
        package = self.root / "publication.tar"
        release_host.build_publication_package(self.release, package)
        host = self.root / "host"
        host.mkdir()
        with open(package, "rb") as stream:
            receipt = release_host.receive_publication(stream, host, public_base_url=BASE)
        receipt_path = self.root / "receipt.json"
        receipt_path.write_text(json.dumps(receipt))
        return package, receipt_path, receipt

    def test_receiver_is_idempotent_and_refuses_different_bytes(self) -> None:
        package, receipt_path, receipt = self.publish()
        self.assertEqual(receipt["status"], "published")
        published = self.root / "host" / "native" / VERSION
        self.assertEqual(sorted(path.name for path in published.iterdir()), sorted([
            "release.json", "release.json.sig", f"oc-runtime-{VERSION}-linux-x86_64.tar.xz",
            f"oc-runtime-{VERSION}-linux-arm64.tar.xz"]))
        with open(package, "rb") as stream:
            again = release_host.receive_publication(stream, self.root / "host", public_base_url=BASE)
        self.assertEqual(again["status"], "unchanged")
        self.assertEqual(release_host.verify_receipt(receipt_path, package, public_base_url=BASE)["version"], VERSION)
        # Same version, different bytes.
        other = self.root / "other"
        for platform in release_host.PLATFORMS:
            release.package_runtime(_bundle(self.root / "x", platform, "3.1.0-ffffffffffff"),
                                    platform, VERSION, other)
        release.sign_release(other, version=VERSION, source_revision="b" * 40,
                             private_key=self.key_path, expected_public_key_b64=self.public)
        release_host.build_publication_package(other, self.root / "other.tar")
        with open(self.root / "other.tar", "rb") as stream, self.assertRaises(release_host.ReleaseHostError):
            release_host.receive_publication(stream, self.root / "host", public_base_url=BASE)

    def test_receiver_rejects_unexpected_and_tampered_members(self) -> None:
        self.build()
        evil = self.root / "evil.tar"
        with tarfile.open(evil, "w") as bundle:
            for name in ("release.json", "release.json.sig"):
                bundle.add(self.release / name, arcname=name)
            info = tarfile.TarInfo("../escape")
            info.size = 1
            bundle.addfile(info, io.BytesIO(b"x"))
        host = self.root / "host"
        host.mkdir()
        with open(evil, "rb") as stream, self.assertRaises(release_host.ReleaseHostError):
            release_host.receive_publication(stream, host, public_base_url=BASE)
        artifact = self.release / f"oc-runtime-{VERSION}-linux-arm64.tar.xz"
        artifact.write_bytes(artifact.read_bytes() + b"x")
        with self.assertRaises(release_host.ReleaseHostError):
            release_host.build_publication_package(self.release, self.root / "tampered.tar")
        self.assertEqual(list((host / "native").iterdir()), [])

    def test_public_fetch_reads_slow_streams_in_bounded_chunks_and_requires_exact_length(self) -> None:
        class Response:
            status = 200

            def __init__(self, body: bytes, declared_size: int) -> None:
                self.body = io.BytesIO(body)
                self.headers = {
                    "Content-Length": str(declared_size),
                    "Cache-Control": "public, max-age=31536000, immutable",
                    "Strict-Transport-Security": "max-age=31536000",
                    "X-Content-Type-Options": "nosniff",
                }
                self.read_sizes: list[int] = []

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> None:
                return None

            def read(self, size: int) -> bytes:
                self.read_sizes.append(size)
                return self.body.read(size)

        class Opener:
            def __init__(self, response: Response) -> None:
                self.response = response

            def open(self, *_args, **_kwargs) -> Response:
                return self.response

        body = b"a" * (128 * 1024 + 3)
        response = Response(body, len(body))
        received = bytearray()
        with mock.patch.object(release_host.urllib.request, "build_opener", return_value=Opener(response)):
            result = release_host._fetch("https://oc.enjoyapier.cloud/file", received.extend,
                                         expected_size=len(body))
        self.assertEqual(bytes(received), body)
        self.assertEqual(result["size"], len(body))
        self.assertTrue(response.read_sizes)
        self.assertLessEqual(max(response.read_sizes), 64 * 1024)

        incomplete = Response(body[:-1], len(body))
        with mock.patch.object(release_host.urllib.request, "build_opener", return_value=Opener(incomplete)):
            with self.assertRaisesRegex(release_host.ReleaseHostError, "ended before"):
                release_host._fetch("https://oc.enjoyapier.cloud/file", lambda _chunk: None,
                                    expected_size=len(body))

        wrong_header = Response(body, len(body) + 1)
        with mock.patch.object(release_host.urllib.request, "build_opener", return_value=Opener(wrong_header)):
            with self.assertRaisesRegex(release_host.ReleaseHostError, "wrong declared size"):
                release_host._fetch("https://oc.enjoyapier.cloud/file", lambda _chunk: None,
                                    expected_size=len(body))

    def test_public_fetch_with_curl_preserves_http_and_header_checks(self) -> None:
        fake_curl = self.root / "curl"
        fake_curl.write_text("""#!/bin/sh
set -eu
headers=
while [ "$#" -gt 0 ]; do
  case "$1" in
    --dump-header) headers="$2"; shift 2 ;;
    --) shift; break ;;
    *) shift ;;
  esac
done
test -n "$headers"
printf 'HTTP/2 200\\r\\nContent-Length: 6\\r\\nCache-Control: public, max-age=31536000, immutable\\r\\nStrict-Transport-Security: max-age=31536000\\r\\nX-Content-Type-Options: nosniff\\r\\n\\r\\n' > "$headers"
printf abcdef
""")
        fake_curl.chmod(0o755)
        received = bytearray()

        result = release_host._fetch_with_curl(
            str(fake_curl), "https://oc.enjoyapier.cloud/file", received.extend,
            expected_size=6,
        )

        self.assertEqual(bytes(received), b"abcdef")
        self.assertEqual(result["size"], 6)
        self.assertTrue(result["immutable_cache"])
        self.assertTrue(result["hardened"])

    def test_public_fetch_with_curl_ranges_reassembles_every_exact_byte(self) -> None:
        fake_curl = self.root / "curl-ranges"
        fake_curl.write_text("""#!/bin/sh
set -eu
headers=
output=
byte_range=
while [ "$#" -gt 0 ]; do
  case "$1" in
    --dump-header) headers="$2"; shift 2 ;;
    --output) output="$2"; shift 2 ;;
    --range) byte_range="$2"; shift 2 ;;
    --) shift; break ;;
    *) shift ;;
  esac
done
start="${byte_range%-*}"
end="${byte_range#*-}"
count=$((end - start + 1))
printf 'HTTP/2 206\\r\\nContent-Length: %s\\r\\nContent-Range: bytes %s-%s/16\\r\\nCache-Control: public, max-age=31536000, immutable\\r\\nStrict-Transport-Security: max-age=31536000\\r\\nX-Content-Type-Options: nosniff\\r\\n\\r\\n' "$count" "$start" "$end" > "$headers"
printf abcdefghijklmnop | dd bs=1 skip="$start" count="$count" of="$output" status=none
""")
        fake_curl.chmod(0o755)
        received = bytearray()

        result = release_host._fetch_with_curl_ranges(
            str(fake_curl), "https://oc.enjoyapier.cloud/file", received.extend,
            expected_size=16, ranges=4,
        )

        self.assertEqual(bytes(received), b"abcdefghijklmnop")
        self.assertEqual(result["size"], 16)
        self.assertTrue(result["immutable_cache"])
        self.assertTrue(result["hardened"])

    def test_public_range_resumes_after_a_partial_transfer(self) -> None:
        fake_curl = self.root / "curl-resume-range"
        fake_curl.write_text("""#!/bin/sh
set -eu
headers=
output=
byte_range=
while [ "$#" -gt 0 ]; do
  case "$1" in
    --dump-header) headers="$2"; shift 2 ;;
    --output) output="$2"; shift 2 ;;
    --range) byte_range="$2"; shift 2 ;;
    --) shift; break ;;
    *) shift ;;
  esac
done
start="${byte_range%-*}"
end="${byte_range#*-}"
count=$((end - start + 1))
printf 'HTTP/2 206\\r\\nContent-Length: %s\\r\\nContent-Range: bytes %s-%s/8\\r\\nCache-Control: public, max-age=31536000, immutable\\r\\nStrict-Transport-Security: max-age=31536000\\r\\nX-Content-Type-Options: nosniff\\r\\n\\r\\n' "$count" "$start" "$end" > "$headers"
if [ "$start" -eq 0 ]; then
  printf abc > "$output"
  exit 18
fi
printf abcdefgh | dd bs=1 skip="$start" count="$count" of="$output" status=none
""")
        fake_curl.chmod(0o755)
        directory = self.root / "resumed-range"
        directory.mkdir()

        segment, immutable, hardened = release_host._fetch_curl_range(
            str(fake_curl), "https://oc.enjoyapier.cloud/file", directory,
            0, 0, 7, 8,
        )

        self.assertEqual(segment.read_bytes(), b"abcdefgh")
        self.assertTrue(immutable)
        self.assertTrue(hardened)

    def test_website_entry_pins_exact_bytes_and_is_valid_bash(self) -> None:
        _, receipt_path, receipt = self.publish()
        verification = self.root / "public.json"
        verification.write_text(json.dumps({"ok": True, "release_id": RELEASE_ID, "artifact_count": 4}))
        catalog = release.prepare_website(receipt_path, verification, self.root / "site")
        self.assertEqual(catalog["command"], "curl -fsSL https://oc.enjoyapier.cloud/install.sh | sudo bash")
        script = (self.root / "site" / "install.sh").read_text()
        for row in receipt["artifacts"].values():
            self.assertIn(row["sha256"], script)
        self.assertIn(f"/opt/contextoctopus", script)
        self.assertIn(RELEASE_ID, script)
        self.assertNotIn("docker", script.lower())
        self.assertIn("tar -xJf", script)
        self.assertIn("curl sha256sum tar xz systemctl", script)
        self.assertIn("--progress-bar", script)
        self.assertIn("--retry 5 --retry-delay 2 --retry-connrefused --continue-at -", script)
        self.assertNotIn("/api/preview/access", script)
        self.assertNotIn("preview.cookies", script)
        self.assertNotIn("OC_PREVIEW_ACCESS", script)
        self.assertNotIn("--cookie", script)
        self.assertNotIn("/dev/tty", script)
        self.assertNotIn("OC-PREVIEW-", script)
        self.assertIn("已保留进度", script)
        self.assertNotIn("@@", script)
        self.assertEqual(subprocess.run(["bash", "-n", str(self.root / "site" / "install.sh")]).returncode, 0)
        verification.write_text(json.dumps({"ok": False}))
        with self.assertRaises(release.ReleaseError):
            release.prepare_website(receipt_path, verification, self.root / "site2")

    def test_updater_verifies_signature_and_digest_before_unpacking(self) -> None:
        _, receipt_path, receipt = self.publish()
        verification = self.root / "public.json"
        verification.write_text(json.dumps({"ok": True, "release_id": RELEASE_ID, "artifact_count": 4}))
        release.prepare_website(receipt_path, verification, self.root / "site")
        published = self.root / "host" / "native" / VERSION
        files = {"https://oc.enjoyapier.cloud/server/catalog.json": self.root / "site" / "catalog.json",
                 **{f"{BASE}/native/{VERSION}/{path.name}": path for path in published.iterdir()}}
        tamper: dict[str, bytes] = {}

        def download(url, limit, sink):
            data = tamper.get(url) or files[url].read_bytes()
            sink(data)
            return len(data)

        runtimes = self.root / "runtimes"
        fetched = release.fetch_runtime("https://oc.enjoyapier.cloud", runtimes, download=download,
                                        public_key_b64=self.public, platform="linux-arm64")
        runtime = Path(fetched["runtime"])
        self.assertEqual((fetched["release_id"], fetched["current"]), (RELEASE_ID, False))
        self.assertEqual((runtime / "edge" / "caddy").read_text(), "linux-arm64")
        self.assertTrue((runtime / "python" / "bin" / "python3").is_symlink())
        same = release.fetch_runtime("https://oc.enjoyapier.cloud", runtimes, download=download,
                                     public_key_b64=self.public, platform="linux-arm64",
                                     current_release_id=RELEASE_ID)
        self.assertTrue(same["current"])
        # Automatic update checks are monotonic.  A lagging public catalog or
        # another build of the same version must not downgrade a center.
        newer_current = "3.2.0-fedcbafedcba"
        newer = release.fetch_runtime("https://oc.enjoyapier.cloud", runtimes, download=download,
                                      public_key_b64=self.public, platform="linux-arm64",
                                      current_release_id=newer_current)
        self.assertEqual((newer["release_id"], newer["current"]), (newer_current, True))
        same_version_current = "3.1.0-fedcbafedcba"
        another_build = release.fetch_runtime(
            "https://oc.enjoyapier.cloud", runtimes, download=download,
            public_key_b64=self.public, platform="linux-arm64",
            current_release_id=same_version_current)
        self.assertEqual((another_build["release_id"], another_build["current"]),
                         (same_version_current, True))
        # A swapped archive is refused and leaves nothing behind.
        url = f"{BASE}/native/{VERSION}/oc-runtime-{VERSION}-linux-x86_64.tar.xz"
        original = files[url].read_bytes()
        tamper[url] = original[:40] + bytes([original[40] ^ 0xFF]) + original[41:]
        with self.assertRaises(release.ReleaseError):
            release.fetch_runtime("https://oc.enjoyapier.cloud", self.root / "r2", download=download,
                                  public_key_b64=self.public, platform="linux-x86_64")
        self.assertEqual([path.name for path in (self.root / "r2").iterdir()], [])
        # A manifest signed by anyone else is refused before any download.
        with self.assertRaises(release.ReleaseError):
            release.fetch_runtime("https://oc.enjoyapier.cloud", self.root / "r3", download=download,
                                  platform="linux-x86_64")

    def test_semver_order_handles_prereleases(self) -> None:
        self.assertLess(release._compare_semver("1.0.0-rc.2", "1.0.0-rc.10"), 0)
        self.assertLess(release._compare_semver("1.0.0-1", "1.0.0-alpha"), 0)
        self.assertLess(release._compare_semver("1.0.0-rc.1", "1.0.0"), 0)
        self.assertEqual(release._compare_semver("1.2.3", "1.2.3"), 0)

    def test_archive_download_resumes_and_reports_progress(self) -> None:
        partial = self.root / "runtime.partial"
        partial.write_bytes(b"abc")
        seen_ranges = []
        progress = []

        class Response(io.BytesIO):
            status = 206
            headers = {"Content-Range": "bytes 3-5/6"}

            def getcode(self):
                return self.status

        def open_url(request, timeout):
            seen_ranges.append(request.get_header("Range"))
            return Response(b"def")

        size = release._download("https://oc.enjoyapier.cloud/runtime", 6, partial,
                                 lambda current, total: progress.append((current, total)),
                                 open_url=open_url, sleep=lambda _: None)
        self.assertEqual(size, 6)
        self.assertEqual(partial.read_bytes(), b"abcdef")
        self.assertEqual(seen_ranges, ["bytes=3-"])
        self.assertEqual(progress, [(3, 6), (6, 6)])

    def test_archive_download_prefers_curl_and_resumes(self) -> None:
        partial = self.root / "runtime.partial"
        partial.write_bytes(b"abc")
        fake_curl = self.root / "curl"
        fake_curl.write_text("""#!/bin/sh
set -eu
output=
resume=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --output) output="$2"; shift 2 ;;
    --continue-at) resume=1; shift 2 ;;
    --) shift; break ;;
    *) shift ;;
  esac
done
test -n "$output"
if [ "$resume" = 1 ]; then
  printf def >> "$output"
  printf 206
else
  printf abcdef > "$output"
  printf 200
fi
""")
        fake_curl.chmod(0o755)
        progress = []

        with mock.patch.object(release.shutil, "which", return_value=str(fake_curl)):
            size = release._download(
                "https://oc.enjoyapier.cloud/runtime", 6, partial,
                lambda current, total: progress.append((current, total)), sleep=lambda _: None,
            )

        self.assertEqual(size, 6)
        self.assertEqual(partial.read_bytes(), b"abcdef")
        self.assertEqual(progress, [(3, 6), (6, 6)])

    def test_archive_download_does_not_keep_curl_redirect_bytes(self) -> None:
        partial = self.root / "runtime.partial"
        partial.write_bytes(b"abc")
        fake_curl = self.root / "curl"
        fake_curl.write_text("""#!/bin/sh
set -eu
output=
while [ "$#" -gt 0 ]; do
  case "$1" in
    --output) output="$2"; shift 2 ;;
    --) shift; break ;;
    *) shift ;;
  esac
done
printf redirect >> "$output"
printf 302
""")
        fake_curl.chmod(0o755)

        with mock.patch.object(release.shutil, "which", return_value=str(fake_curl)), \
                self.assertRaises(release.ReleaseError):
            release._download("https://oc.enjoyapier.cloud/runtime", 100, partial,
                              retries=0, sleep=lambda _: None)

        self.assertEqual(partial.read_bytes(), b"abc")

    def test_archive_download_restarts_if_origin_ignores_range(self) -> None:
        partial = self.root / "runtime.partial"
        partial.write_bytes(b"old")

        class Response(io.BytesIO):
            status = 200
            headers = {}

            def getcode(self):
                return self.status

        release._download("https://oc.enjoyapier.cloud/runtime", 5, partial,
                          open_url=lambda request, timeout: Response(b"fresh"), sleep=lambda _: None)
        self.assertEqual(partial.read_bytes(), b"fresh")

    def test_archive_download_retries_from_bytes_written_before_disconnect(self) -> None:
        partial = self.root / "runtime.partial"
        ranges = []
        status = []

        class Interrupted:
            status = 200
            headers = {}

            def __init__(self):
                self.reads = 0

            def __enter__(self):
                return self

            def __exit__(self, *arguments):
                return False

            def getcode(self):
                return self.status

            def read(self, size):
                self.reads += 1
                if self.reads == 1:
                    return b"abc"
                raise OSError("connection lost")

        class Remainder(io.BytesIO):
            status = 206
            headers = {"Content-Range": "bytes 3-5/6"}

            def getcode(self):
                return self.status

        def open_url(request, timeout):
            ranges.append(request.get_header("Range"))
            return Interrupted() if len(ranges) == 1 else Remainder(b"def")

        release._download("https://oc.enjoyapier.cloud/runtime", 6, partial,
                          open_url=open_url, sleep=lambda _: None,
                          notify=lambda *event: status.append(event))
        self.assertEqual(ranges, [None, "bytes=3-"])
        self.assertEqual(partial.read_bytes(), b"abcdef")
        self.assertEqual(status, [("retry", 3, 6, 1)])

    def test_interrupted_update_keeps_a_partial_archive_for_next_attempt(self) -> None:
        _, receipt_path, receipt = self.publish()
        verification = self.root / "public.json"
        verification.write_text(json.dumps({"ok": True, "release_id": RELEASE_ID, "artifact_count": 4}))
        release.prepare_website(receipt_path, verification, self.root / "site")
        published = self.root / "host" / "native" / VERSION
        files = {"https://oc.enjoyapier.cloud/server/catalog.json": self.root / "site" / "catalog.json",
                 **{f"{BASE}/native/{VERSION}/{path.name}": path for path in published.iterdir()}}

        def metadata(url, limit, sink):
            data = files[url].read_bytes()
            sink(data)
            return len(data)

        def interrupted(url, size, path, progress):
            path.write_bytes(b"partial progress")
            raise release.ReleaseError("network interrupted")

        runtimes = self.root / "resume"
        with mock.patch.object(release, "_download_bytes", side_effect=metadata), \
                mock.patch.object(release, "_download", side_effect=interrupted), \
                self.assertRaisesRegex(release.ReleaseError, "network interrupted"):
            release.fetch_runtime("https://oc.enjoyapier.cloud", runtimes,
                                  public_key_b64=self.public, platform="linux-x86_64")
        expected = runtimes / f".oc-runtime-{VERSION}-linux-x86_64.tar.xz.partial"
        self.assertEqual(expected.read_bytes(), b"partial progress")


if __name__ == "__main__":
    unittest.main()
