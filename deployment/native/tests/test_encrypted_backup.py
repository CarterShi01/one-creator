"""Real project-local encrypted backup tests; server effects stay simulated."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import closing, contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from deployment import portable
from deployment.native import __main__ as native_cli
from deployment.native import backup_crypto, control, lifecycle, server, state


def snapshot(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "directory"
        for path in sorted(root.rglob("*"))
    }


class EncryptedBackupTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(
            prefix=".encrypted-backup-", dir=Path(__file__).resolve().parent)
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        portable.restrict(self.base, 0o700)
        self.source = self.base / "source" / "instance"
        self.target = self.base / "target" / "instance"
        public = Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        for root in (self.source, self.target):
            state.initialize(root, release_id="1.2.3-abcdefabcdef",
                             official_home="https://home.example.test",
                             handoff_public_key_b64=base64.b64encode(public).decode())
        self.payload = self.source / "data" / "payload.bin"
        self.payload.write_bytes(b"source-private-data\n" * 100)
        database = self.source / "data" / "oc" / "state" / "backup-test.db"
        database.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(database)) as connection:
            connection.execute("CREATE TABLE sample(value TEXT)")
            connection.execute("INSERT INTO sample VALUES('source-before')")
            connection.commit()
        (self.target / "data" / "existing.txt").write_text("target-before", encoding="utf-8")
        (self.target.parent / "keep-sibling.txt").write_text("unrelated", encoding="utf-8")
        self.keys = self.base / "keys"
        self.keys.mkdir(mode=0o700)
        self.key_file = self.keys / "owner.key"
        self.key_result = lifecycle.generate_backup_key(self.source, key_file=self.key_file)
        self.key = self.key_file.read_bytes()

    def encrypted(self) -> Path:
        return Path(lifecycle.backup(self.source, key_file=self.key_file)["archive"])

    def capture(self, arguments: list[str], *, system=None, stdin: str | None = None):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors), \
                mock.patch("sys.stdin", io.StringIO(stdin or "")):
            code = (native_cli.main(arguments) if system is None
                    else server.main(arguments, system=system))
        combined = output.getvalue() + errors.getvalue()
        self.no_key_output(combined)
        return code, json.loads(output.getvalue()), combined

    def no_key_output(self, output: str, key: bytes | None = None) -> None:
        key = self.key if key is None else key
        for secret in (key.hex(), base64.b64encode(key).decode(), key.decode("latin-1")):
            self.assertNotIn(secret, output)

    def fake_system(self):
        system = mock.Mock(spec=server.System)
        system.instance = self.source
        system.data_root = self.source.parent
        system.current = self.base / "runtime"
        system.service_user = "contextoctopus"
        system.is_root.return_value = True
        system.which.return_value = "/usr/bin/systemctl"
        system.run.return_value = subprocess.CompletedProcess([], 0, '{"ok":true}\n', "")
        return system

    def test_key_generation_is_private_and_never_replaces_an_existing_key(self) -> None:
        self.assertEqual(len(self.key), 32)
        self.assertTrue(portable.private_file(self.key_file.lstat()))
        self.assertEqual(set(self.key_result), {"created", "key_file", "bytes", "algorithm"})
        with self.assertRaises(control.NativeError) as raised:
            lifecycle.generate_backup_key(self.source, key_file=self.key_file)
        self.assertEqual(raised.exception.code, "backup_key_exists")
        self.assertEqual(self.key_file.read_bytes(), self.key)

    def test_real_encrypted_round_trip_and_standard_aesgcm_interoperability(self) -> None:
        result = lifecycle.backup(self.source, key_file=self.key_file)
        archive = Path(result["archive"])
        self.assertEqual(archive.suffix, ".ocbackup")
        self.assertEqual(result["encryption"], backup_crypto.SCHEMA)
        self.assertTrue(portable.private_file(archive.lstat()))
        raw = archive.read_bytes()
        magic, version, nonce, size = backup_crypto.HEADER.unpack(raw[:backup_crypto.HEADER.size])
        self.assertEqual((magic, version), (backup_crypto.MAGIC, 1))
        plaintext = AESGCM(self.key).decrypt(nonce, raw[backup_crypto.HEADER.size:], raw[:backup_crypto.HEADER.size])
        self.assertEqual(len(plaintext), size)
        self.assertNotIn(self.key, raw)
        with zipfile.ZipFile(io.BytesIO(plaintext)) as bundle:
            self.assertIn("config/native-secrets.json", bundle.namelist())
            self.assertIn("data/payload.bin", bundle.namelist())
            self.assertFalse(any("owner.key" in name for name in bundle.namelist()))
        checked = lifecycle.verify_backup(self.target, archive=archive, key_file=self.key_file)
        self.assertTrue(checked["verified"])
        self.assertTrue(checked["encrypted"])
        restored = lifecycle.restore(self.target, archive=archive, key_file=self.key_file)
        self.assertEqual(restored["encryption"], backup_crypto.SCHEMA)
        self.assertEqual((self.target / "data" / "payload.bin").read_bytes(), self.payload.read_bytes())
        self.assertEqual(state.load_placement(self.target).instance_id, state.load_placement(self.source).instance_id)
        self.assertEqual((Path(restored["previous_state"]) / "data" / "existing.txt").read_text(), "target-before")
        with closing(sqlite3.connect(self.target / "data" / "oc" / "state" / "backup-test.db")) as connection:
            self.assertEqual(connection.execute("SELECT value FROM sample").fetchone()[0], "source-before")
        self.assertEqual(list(self.source.rglob("*.partial")), [])
        self.assertEqual(list(self.target.parent.glob(".oc-decrypted-*")), [])

    def test_wrong_key_tamper_truncation_and_appending_preserve_all_target_data(self) -> None:
        archive = self.encrypted()
        raw = archive.read_bytes()
        other_key = self.keys / "other.key"
        lifecycle.generate_backup_key(self.source, key_file=other_key)
        cases = [("wrong-key", raw, other_key)]
        for name, position in (("ciphertext", backup_crypto.HEADER.size + 3),
                               ("tag", len(raw) - 1), ("nonce", len(backup_crypto.MAGIC) + 1),
                               ("version", len(backup_crypto.MAGIC))):
            changed = bytearray(raw)
            changed[position] ^= 0x40
            cases.append((name, bytes(changed), self.key_file))
        for length in (0, 3, len(backup_crypto.MAGIC), backup_crypto.HEADER.size - 1,
                       backup_crypto.HEADER.size + 4, len(raw) // 2, len(raw) - 1):
            cases.append((f"truncated-{length}", raw[:length], self.key_file))
        cases.append(("appended", raw + b"unexpected", self.key_file))
        before = snapshot(self.target.parent)
        for name, data, key_file in cases:
            with self.subTest(case=name):
                candidate = self.base / f"{name}.ocbackup"
                candidate.write_bytes(data)
                for operation in (lifecycle.verify_backup, lifecycle.restore):
                    with self.assertRaises(control.NativeError) as raised:
                        operation(self.target, archive=candidate, key_file=key_file)
                    if name in {"wrong-key", "ciphertext", "tag", "nonce"}:
                        self.assertEqual(raised.exception.code, "backup_authentication_failed")
                    self.assertEqual(snapshot(self.target.parent), before)
        self.assertEqual(list(self.target.parent.glob(".oc-decrypted-*")), [])

    def test_authenticated_container_still_requires_original_zip_path_and_digest_checks(self) -> None:
        original = Path(lifecycle.backup(self.source)["archive"])
        before = snapshot(self.target.parent)
        for failure in ("path", "digest"):
            plain = self.base / f"bad-{failure}.zip"
            with zipfile.ZipFile(original) as source, zipfile.ZipFile(plain, "w") as target:
                manifest = json.loads(source.read("manifest.json"))
                for name in source.namelist():
                    if name != "manifest.json":
                        target.writestr(name, source.read(name))
                if failure == "path":
                    manifest["files"].append({"path": "../escape", "sha256": "0" * 64, "bytes": 0})
                else:
                    manifest["files"][0]["sha256"] = "0" * 64
                target.writestr("manifest.json", json.dumps(manifest))
            encrypted = self.base / f"bad-{failure}.ocbackup"
            backup_crypto.encrypt_archive(plain, encrypted, self.key)
            for operation in (lifecycle.verify_backup, lifecycle.restore):
                with self.subTest(failure=failure, operation=operation.__name__), \
                        self.assertRaises(control.NativeError):
                    operation(self.target, archive=encrypted, key_file=self.key_file)
                self.assertEqual(snapshot(self.target.parent), before)

    def test_explicit_format_selection_fails_closed_and_uses_content_not_filename(self) -> None:
        encrypted = self.encrypted()
        plain = Path(lifecycle.backup(self.source)["archive"])
        before = snapshot(self.target.parent)
        with self.assertRaises(control.NativeError) as raised:
            lifecycle.restore(self.target, archive=encrypted)
        self.assertEqual(raised.exception.code, "backup_key_required")
        with self.assertRaises(control.NativeError) as raised:
            lifecycle.restore(self.target, archive=plain, key_file=self.key_file)
        self.assertEqual(raised.exception.code, "backup_format_invalid")
        self.assertEqual(snapshot(self.target.parent), before)
        renamed = self.base / "encrypted-but-named.zip"
        encrypted.rename(renamed)
        self.assertTrue(lifecycle.restore(self.target, archive=renamed, key_file=self.key_file)["restored"])

    def test_original_plain_zip_api_remains_compatible(self) -> None:
        result = lifecycle.backup(self.source)
        self.assertEqual(set(result), {"archive", "instance_id", "files", "bytes"})
        archive = Path(result["archive"])
        self.assertEqual(archive.suffix, ".zip")
        self.assertTrue(zipfile.is_zipfile(archive))
        self.assertFalse(lifecycle.verify_backup(self.target, archive=archive)["encrypted"])
        restored = lifecycle.restore(self.target, archive=archive)
        self.assertNotIn("encryption", restored)
        self.assertEqual((self.target / "data" / "payload.bin").read_bytes(), self.payload.read_bytes())

    def test_authenticated_ciphertext_is_closed_before_restoring_over_its_directory(self) -> None:
        original = self.encrypted()
        inside_target = self.target / "data" / "saved.ocbackup"
        inside_target.write_bytes(original.read_bytes())
        original_reader = backup_crypto._reader
        original_restore = lifecycle._restore_plain
        readers = []

        @contextmanager
        def tracked(path):
            with original_reader(path) as stream:
                readers.append(stream)
                yield stream

        def restore(root, *, archive):
            self.assertTrue(readers)
            self.assertTrue(all(stream.closed for stream in readers))
            return original_restore(root, archive=archive)

        with mock.patch.object(backup_crypto, "_reader", tracked), \
                mock.patch.object(lifecycle, "_restore_plain", side_effect=restore):
            result = lifecycle.restore(self.target, archive=inside_target, key_file=self.key_file)
        self.assertTrue(result["restored"])
        self.assertTrue((Path(result["previous_state"]) / "data" / "saved.ocbackup").is_file())
        self.assertEqual((self.target / "data" / "payload.bin").read_bytes(), self.payload.read_bytes())

    def test_keys_in_any_instance_tree_are_never_generated_or_used(self) -> None:
        for name in ("config", "data", "state", "backups"):
            with self.subTest(directory=name):
                key_file = self.source / name / "must-not-pack.key"
                with self.assertRaises(control.NativeError) as raised:
                    lifecycle.generate_backup_key(self.source, key_file=key_file)
                self.assertEqual(raised.exception.code, "backup_key_location")
                self.assertFalse(key_file.exists())
                key_file.write_bytes(self.key)
                portable.restrict(key_file, 0o600)
                before = snapshot(self.source / "backups")
                with self.assertRaises(control.NativeError) as raised:
                    lifecycle.backup(self.source, key_file=key_file)
                self.assertEqual(raised.exception.code, "backup_key_location")
                self.assertEqual(snapshot(self.source / "backups"), before)
                key_file.unlink()
        target_key = self.target / "data" / "restore.key"
        target_key.write_bytes(self.key)
        portable.restrict(target_key, 0o600)
        before = snapshot(self.target.parent)
        with self.assertRaises(control.NativeError):
            lifecycle.restore(self.target, archive=self.encrypted(), key_file=target_key)
        self.assertEqual(snapshot(self.target.parent), before)

    def test_parent_aliases_cannot_hide_a_key_inside_the_instance(self) -> None:
        inside = self.source / "config" / "inside.key"
        inside.write_bytes(self.key)
        portable.restrict(inside, 0o600)
        alias = self.base / "key-directory-alias"
        try:
            alias.symlink_to(inside.parent, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"directory links unavailable: {error}")
        with self.assertRaises(control.NativeError) as raised:
            lifecycle.backup(self.source, key_file=alias / inside.name)
        self.assertEqual(raised.exception.code, "backup_key_location")

    def test_symlink_and_hardlinked_keys_fail_the_existing_private_file_boundary(self) -> None:
        alias = self.keys / "linked.key"
        try:
            alias.symlink_to(self.key_file)
        except OSError as error:
            self.skipTest(f"file links unavailable: {error}")
        with self.assertRaises(control.NativeError):
            lifecycle.backup(self.source, key_file=alias)
        hardlink = self.source / "config" / "hardlink.key"
        os.link(self.key_file, hardlink)
        with self.assertRaises(control.NativeError) as raised:
            lifecycle.backup(self.source, key_file=self.key_file)
        self.assertEqual(raised.exception.code, "backup_key_invalid")
        self.assertEqual(self.key_file.read_bytes(), self.key)

    def test_key_lengths_private_parent_and_archive_key_collision(self) -> None:
        for size in (0, 31, 33, 4096):
            invalid = self.keys / f"invalid-{size}.key"
            invalid.write_bytes(b"x" * size)
            portable.restrict(invalid, 0o600)
            with self.subTest(size=size), self.assertRaises(control.NativeError):
                lifecycle.backup(self.source, key_file=invalid)
        with self.assertRaises(control.NativeError):
            lifecycle.backup(self.source, archive=self.key_file, key_file=self.key_file)
        self.assertEqual(self.key_file.read_bytes(), self.key)
        if portable.WINDOWS:
            unsafe = Path(Path.home().anchor) / "not-the-private-profile" / "key"
            with self.assertRaises(control.NativeError):
                lifecycle.generate_backup_key(self.source, key_file=unsafe)
        else:
            os.chmod(self.key_file, 0o644)
            with self.assertRaises(control.NativeError):
                lifecycle.backup(self.source, key_file=self.key_file)
            os.chmod(self.key_file, 0o600)
            os.chmod(self.keys, 0o777)
            try:
                with self.assertRaises(control.NativeError):
                    lifecycle.backup(self.source, key_file=self.key_file)
            finally:
                os.chmod(self.keys, 0o700)

    def test_streaming_reads_are_bounded_and_oversize_does_not_publish(self) -> None:
        self.payload.write_bytes(os.urandom(320 * 1024))
        original_reader = backup_crypto._reader
        reads = []
        test = self

        class GuardedReader:
            def __init__(self, stream):
                self.stream = stream

            def read(self, size=-1):
                test.assertGreaterEqual(size, 0, "archive payload must never be read wholesale")
                test.assertLessEqual(size, 8192)
                reads.append(size)
                return self.stream.read(size)

            def __getattr__(self, name):
                return getattr(self.stream, name)

        @contextmanager
        def guarded(path):
            with original_reader(path) as stream:
                yield GuardedReader(stream)

        with mock.patch.object(backup_crypto, "CHUNK_BYTES", 8192), \
                mock.patch.object(backup_crypto, "_reader", guarded):
            lifecycle.restore(self.target, archive=self.encrypted(), key_file=self.key_file)
        self.assertGreater(len(reads), 60)
        self.assertEqual(max(reads), 8192)
        plain = Path(lifecycle.backup(self.source)["archive"])
        unpublished = self.base / "must-not-publish.ocbackup"
        with mock.patch.object(backup_crypto, "MAX_PLAINTEXT_BYTES", 16):
            with self.assertRaises(backup_crypto.BackupCryptoError) as raised:
                backup_crypto.encrypt_archive(plain, unpublished, self.key)
        self.assertEqual(raised.exception.code, "backup_too_large")
        self.assertFalse(unpublished.exists())

    def test_automatic_preupdate_backup_stays_a_plain_local_zip(self) -> None:
        encrypted = self.encrypted()
        archive = control._ensure_pre_update_backup(
            self.source, SimpleNamespace(release_id="1.2.4-aaaaaaaaaaaa"))
        self.assertEqual(archive.name, "pre-update-1.2.4-aaaaaaaaaaaa.zip")
        self.assertTrue(zipfile.is_zipfile(archive))
        self.assertFalse(lifecycle.verify_backup(self.source, archive=archive)["encrypted"])
        self.assertTrue(encrypted.exists())

    def test_temporary_cleanup_survives_close_failure_without_deleting_other_files(self) -> None:
        original_fdopen = os.fdopen
        unrelated = self.base / "keep-unrelated.txt"
        unrelated.write_text("keep", encoding="utf-8")
        created = []

        class FailingClose:
            def __init__(self, stream):
                self.stream = stream

            def __getattr__(self, name):
                return getattr(self.stream, name)

            def close(self):
                self.stream.close()
                raise OSError("simulated close failure")

        with mock.patch.object(backup_crypto.os, "fdopen",
                               side_effect=lambda *args: FailingClose(original_fdopen(*args))):
            with self.assertRaises(backup_crypto.BackupCryptoError):
                with backup_crypto._temporary(self.base, ".owned-cleanup-") as (path, stream):
                    created.append(path)
                    stream.write(b"private work data")
        self.assertTrue(created)
        self.assertFalse(created[0].exists())
        self.assertEqual(unrelated.read_text(), "keep")

    def test_native_cli_keygen_backup_restore_and_wrong_key_never_print_key(self) -> None:
        generated = self.keys / "cli.key"
        code, result, output = self.capture([
            "backup-keygen", "--root", str(self.source), "--key-file", str(generated)])
        self.assertEqual(code, 0)
        self.assertTrue(result["created"])
        self.no_key_output(output, generated.read_bytes())
        code, result, _ = self.capture([
            "backup", "--root", str(self.source), "--key-file", str(self.key_file)])
        self.assertEqual(code, 0)
        archive = result["archive"]
        before = snapshot(self.target.parent)
        code, error, _ = self.capture([
            "restore", "--root", str(self.target), "--archive", archive,
            "--key-file", str(generated), "--confirm"])
        self.assertEqual((code, error["code"]), (2, "backup_authentication_failed"))
        self.assertEqual(snapshot(self.target.parent), before)
        code, result, _ = self.capture([
            "restore", "--root", str(self.target), "--archive", archive,
            "--key-file", str(self.key_file), "--confirm"])
        self.assertEqual(code, 0)
        self.assertTrue(result["restored"])
        code, plain, _ = self.capture(["backup", "--root", str(self.source)])
        self.assertEqual(code, 0)
        self.assertNotIn("encryption", plain)
        self.assertTrue(zipfile.is_zipfile(plain["archive"]))
        code, checked, _ = self.capture(["backup-verify", "--root", str(self.source), "--archive", plain["archive"]])
        self.assertEqual(code, 0)
        self.assertFalse(checked["encrypted"])

    def test_native_private_stdin_channel_is_bounded_hidden_and_not_a_default(self) -> None:
        encoded = base64.b64encode(self.key).decode() + "\n"
        code, result, _ = self.capture([
            "backup", "--root", str(self.source), "--backup-key-stdin"], stdin=encoded)
        self.assertEqual(code, 0)
        self.assertEqual(result["encryption"], backup_crypto.SCHEMA)
        for invalid in ("", "x" * 1000, base64.b64encode(b"short").decode()):
            code, result, _ = self.capture([
                "backup", "--root", str(self.source), "--backup-key-stdin"], stdin=invalid)
            self.assertEqual((code, result["code"]), (2, "invalid_request"))
        code, result, _ = self.capture(["status", "--root", str(self.source), "--key-file", str(self.key_file)])
        self.assertEqual((code, result["code"]), (2, "invalid_request"))
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as raised:
            native_cli.main(["--help"])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn("automatic pre-update ZIPs remain local plaintext", " ".join(output.getvalue().split()))
        self.assertNotIn("--backup-key-stdin", output.getvalue())

    def test_real_native_process_round_trip_uses_json_only_and_a_private_pipe(self) -> None:
        def run(arguments, stdin=None):
            completed = subprocess.run(
                [sys.executable, "-m", "deployment.native", *arguments],
                input=stdin, text=True, encoding="utf-8", capture_output=True, timeout=60, check=False,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "cp1252"},
            )
            self.no_key_output(completed.stdout + completed.stderr)
            self.assertFalse(completed.stderr, f"Unexpected native CLI stderr:\n{completed.stderr}")
            return completed.returncode, json.loads(completed.stdout)

        generated = self.keys / "process.key"
        code, result = run(["backup-keygen", "--root", str(self.source), "--key-file", str(generated)])
        self.assertEqual(code, 0)
        self.assertTrue(result["created"])
        self.assertEqual(set(result), {"ok", "created", "key_file", "bytes", "algorithm"})
        self.assertTrue(portable.private_file(generated.lstat()))
        code, result = run(["backup", "--root", str(self.source), "--backup-key-stdin"],
                           base64.b64encode(self.key).decode() + "\n")
        self.assertEqual(code, 0)
        self.assertEqual(result["encryption"], backup_crypto.SCHEMA)
        archive = result["archive"]
        before = snapshot(self.target.parent)
        code, result = run(["restore", "--root", str(self.target), "--archive", archive,
                            "--key-file", str(generated), "--confirm"])
        self.assertEqual((code, result["code"]), (2, "backup_authentication_failed"))
        self.assertEqual(snapshot(self.target.parent), before)
        code, result = run(["restore", "--root", str(self.target), "--archive", archive,
                            "--key-file", str(self.key_file), "--confirm"])
        self.assertEqual(code, 0)
        self.assertTrue(result["restored"])
        self.assertEqual((self.target / "data" / "payload.bin").read_bytes(), self.payload.read_bytes())

    def test_server_uses_stdin_never_argv_or_environment_for_operator_key(self) -> None:
        system = self.fake_system()
        code, _, _ = self.capture(["backup", "--key-file", str(self.key_file)], system=system)
        self.assertEqual(code, 0)
        arguments = system.run.call_args.args[0]
        encoded = base64.b64encode(self.key).decode()
        self.assertIn("--backup-key-stdin", arguments)
        self.assertNotIn(encoded, " ".join(arguments))
        self.assertNotIn(str(self.key_file), arguments)
        self.assertEqual(system.run.call_args.kwargs["input_text"], encoded + "\n")
        self.assertIsNone(system.run.call_args.kwargs["timeout"])
        with mock.patch.object(server, "instance_command", return_value={"archive": "plain.zip"}) as command:
            self.capture(["backup"], system=system)
        command.assert_called_once_with(system, ["backup"])

    def test_server_authenticates_before_any_stop_and_reauthenticates_for_restore(self) -> None:
        system = self.fake_system()
        archive = self.encrypted()
        failure = server.ServerError("backup_authentication_failed", "authentication failed; no restore")
        with mock.patch.object(server, "instance_command", side_effect=failure):
            code, result, _ = self.capture([
                "restore", "--archive", str(archive), "--key-file", str(self.key_file), "--confirm"], system=system)
        self.assertEqual((code, result["code"]), (2, "backup_authentication_failed"))
        system.run.assert_not_called()
        events = []

        def command(_system, arguments, **options):
            events.append(arguments[0])
            self.assertEqual(options["input_text"], base64.b64encode(self.key).decode() + "\n")
            return {"verified": True} if arguments[0] == "backup-verify" else {"restored": True}

        def run(arguments, **_options):
            events.append(" ".join(arguments[:2]))
            return subprocess.CompletedProcess(arguments, 0, "", "")

        system.run.side_effect = run
        with mock.patch.object(server, "instance_command", side_effect=command):
            code, result, _ = self.capture([
                "restore", "--archive", str(archive), "--key-file", str(self.key_file), "--confirm"], system=system)
        self.assertEqual(code, 0)
        self.assertTrue(result["restored"])
        self.assertEqual(events, ["backup-verify", "systemctl stop", "restore", "systemctl start"])

    def test_server_key_generation_and_help_do_not_disclose_material(self) -> None:
        system = self.fake_system()
        generated = self.keys / "operator.key"
        code, result, output = self.capture(["backup-keygen", "--key-file", str(generated)], system=system)
        self.assertEqual(code, 0)
        self.assertTrue(result["created"])
        self.no_key_output(output, generated.read_bytes())
        system.run.assert_not_called()
        with mock.patch.object(server, "instance_command") as command:
            code, result, _ = self.capture([
                "backup", "--archive", str(self.key_file), "--key-file", str(self.key_file)], system=system)
        self.assertEqual((code, result["code"]), (2, "backup_key_location"))
        command.assert_not_called()
        help_output = io.StringIO()
        with redirect_stdout(help_output), self.assertRaises(SystemExit):
            server.main(["backup", "--help"], system=system)
        self.assertIn("pre-update", help_output.getvalue())
        self.assertIn("本地明文", help_output.getvalue())
        self.assertNotIn("--backup-key-stdin", help_output.getvalue())


if __name__ == "__main__":
    unittest.main()
