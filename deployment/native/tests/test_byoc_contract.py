"""Portable offline contracts for the official BYOC handoff (not Linux deployment)."""

from __future__ import annotations

import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from deployment.native import release, server, state


class PublicHostContractTest(unittest.TestCase):
    def test_website_hosts_are_accepted_by_the_native_placement(self) -> None:
        for value, expected in (
            ("93.184.216.34", "93.184.216.34"),
            (" OC.Example.com. ", "oc.example.com"),
            ("例子.中国", "xn--fsqu00a.xn--fiqs8s"),
            ("xn--fsqu00a.xn--fiqs8s", "xn--fsqu00a.xn--fiqs8s"),
        ):
            with self.subTest(value=value):
                self.assertEqual(state.normalize_public_host(value), expected)

    def test_nonpublic_multicast_and_invalid_hosts_fail_closed(self) -> None:
        for value in ("127.0.0.1", "10.0.0.1", "100.64.0.1", "192.0.2.1", "198.51.100.1",
                      "203.0.113.1", "224.1.1.1", "239.255.255.255", "::1",
                      "https://oc.example.com", "oc.example.com:443", "$(id).example.com",
                      "oc.example.com;id", "oc.example.com\nid", "box.local", "a_b.example.com"):
            with self.subTest(value=value), self.assertRaises(state.NativeStateError):
                state.normalize_public_host(value)
        expanded = ".".join(["例" * 40] * 6 + ["com"])
        self.assertLess(len(expanded), 253)
        with self.assertRaises(state.NativeStateError):
            state.normalize_public_host(expanded)

    def test_explicit_host_bypasses_discovery_and_is_forwarded_to_create(self) -> None:
        for host in ("93.184.216.34", "oc.example.com"):
            with self.subTest(host=host), tempfile.TemporaryDirectory(
                prefix=".byoc-", dir=Path(__file__).resolve().parent
            ) as directory:
                root = Path(directory).resolve()
                system = mock.Mock(spec=server.System)
                system.instance = root / "instance"
                system.interface_address.return_value = "10.0.0.4"
                runtime = root / "runtime"
                with mock.patch.object(server, "_require_root"), \
                        mock.patch.object(server, "read_manifest"), \
                        mock.patch.object(server, "_ensure_user"), \
                        mock.patch.object(server, "_activate_runtime", return_value="1.2.3-abcdefabcdef"), \
                        mock.patch.object(server, "instance_command") as command, \
                        mock.patch.object(server, "_wait_ready", return_value={"origin": f"https://{host}"}), \
                        mock.patch.object(server, "finish_setup", return_value={"state": "ready_for_login"}):
                    result = server.install(system, runtime, host)
                command.assert_called_once_with(
                    system, ["create", "--public-host", host, "--edge-bind-address", "10.0.0.4"])
                system.fetch_text.assert_not_called()
                system.prompt.assert_not_called()
                self.assertEqual(result["state"], "ready_for_login")

    def test_cli_parses_the_host_argument_without_a_shell(self) -> None:
        system = mock.Mock(spec=server.System)
        with mock.patch.object(server, "install", return_value={"state": "waiting_for_owner"}) as install, \
                mock.patch("builtins.print"):
            result = server.main(["install", "--runtime", "runtime", "--host", "93.184.216.34"], system=system)
        self.assertEqual(result, 0)
        install.assert_called_once_with(system, Path("runtime"), "93.184.216.34")

    def test_native_bootstrap_preserves_the_explicit_host_argv(self) -> None:
        self.assertIn('deployment.native.server install --runtime "$runtime" "$@"', release._BOOTSTRAP)
        self.assertIn("sha256sum --check --status", release._BOOTSTRAP)
        self.assertIn("PYTHONSAFEPATH=1", release._BOOTSTRAP)
        self.assertIn('PYTHONUTF8=1\ncd /\nexec "$runtime/python', release._BOOTSTRAP)
        self.assertNotIn("--insecure", release._BOOTSTRAP)

    def test_binary_rollback_never_claims_data_unchanged_without_readback(self) -> None:
        for has_backup in (False, True):
            with self.subTest(has_backup=has_backup), tempfile.TemporaryDirectory(
                prefix=".byoc-", dir=Path(__file__).resolve().parent
            ) as directory:
                root = Path(directory).resolve()
                target = root / "1.2.3-abcdefabcdef"
                previous = root / "1.2.2-aaaaaaaaaaaa"
                system = mock.Mock(spec=server.System)
                system.instance = root / "instance"
                system.current.is_symlink.return_value = True
                archive = system.instance / "backups" / "pre-update-1.2.3-abcdefabcdef.zip"
                if has_backup:
                    archive.parent.mkdir(parents=True)
                    archive.write_bytes(b"restore-call fixture, not a real archive")
                with mock.patch.object(server, "_require_root"), \
                        mock.patch.object(server, "read_manifest", return_value={"release_id": target.name}), \
                        mock.patch.object(server.os, "readlink", return_value=str(previous)), \
                        mock.patch.object(server, "_managed_runtime", return_value=target), \
                        mock.patch.object(server, "_activate_runtime"), \
                        mock.patch.object(server, "_wait_ready", side_effect=[
                            server.ServerError("start_failed", "test failure"), {"ready": True},
                        ]), mock.patch.object(server, "instance_command") as command:
                    with self.assertRaises(server.ServerError) as raised:
                        server.update(system, target)
                self.assertEqual(raised.exception.code, "update_rolled_back")
                self.assertIn("程序回退不代表数据已恢复", raised.exception.message)
                self.assertNotIn("数据没有变化", raised.exception.message)
                if has_backup:
                    command.assert_called_once_with(
                        system, ["restore", "--archive", str(archive), "--confirm"], runtime=previous)
                else:
                    command.assert_not_called()


class SignedManifestContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.manifest = json.dumps({
            "schema": "contextoctopus.native-release/1", "version": "1.2.3",
            "release_id": "1.2.3-abcdefabcdef", "source_revision": "a" * 40,
            "created_at": "2026-11-26T00:00:00Z",
            "artifacts": {
                platform: {"file": f"oc-runtime-1.2.3-{platform}.tar.xz", "size": 123, "sha256": "b" * 64}
                for platform in ("linux-x86_64", "linux-arm64")
            },
        }, sort_keys=True).encode()
        digest = hashlib.sha256(self.manifest).hexdigest()
        self.signature = {
            "schema": "contextoctopus.native-release-signature/1", "algorithm": "ed25519",
            "key_id": "sha256:" + hashlib.sha256(self.public).hexdigest(), "manifest_sha256": digest,
            "signature": base64.b64encode(self.key.sign(
                f"ContextOctopus native release signature v1\n{digest}\n".encode("ascii"))).decode(),
        }

    def verify(self, manifest: bytes, signature: dict) -> dict:
        return release.verify_manifest(
            manifest, json.dumps(signature).encode(), public_key_b64=base64.b64encode(self.public).decode())

    def test_real_ed25519_verification_accepts_only_the_bound_manifest(self) -> None:
        self.assertEqual(self.verify(self.manifest, self.signature)["release_id"], "1.2.3-abcdefabcdef")
        for manifest, signature in (
            (self.manifest.replace(b"1.2.3", b"1.2.4"), self.signature),
            (b"<html>sign in</html>", self.signature),
            (self.manifest, {**self.signature, "signature": base64.b64encode(bytes(64)).decode()}),
            (self.manifest, {**self.signature, "manifest_sha256": "0" * 64}),
            (self.manifest, {**self.signature, "key_id": "sha256:" + "0" * 64}),
        ):
            with self.subTest(signature=signature["key_id"]), self.assertRaises(release.ReleaseError):
                self.verify(manifest, signature)
        with self.assertRaises(release.ReleaseError):
            release.verify_manifest(self.manifest, json.dumps(self.signature).encode())


if __name__ == "__main__":
    unittest.main()
