"""Synthetic owner recovery contracts; real FileStore locks, no live service.

Fixtures use the pinned pack test builder with an explicit configurable root.
POSIX security primitives are required; no skip or live-data fallback is used.
"""

from contextlib import redirect_stdout
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from storage.files import FileLockOrderError
from . import recovery as r
from . import store as store_module
from .test_pack import fixture, UPLOAD


def pack_fixture(root, files, directories):
    """Adapt the existing fixture rather than implementing a second ZIP engine."""
    leaf = root.rsplit("/", 1)[-1]

    def manifest(value):
        value["root"] = {"name": leaf, "uri": root, "scope": "resources"}

    def members(value):
        value[:] = [(leaf + name[2:], body) for name, body in value]

    return fixture(files=files, directories=directories,
                   mutate_manifest=manifest, mutate_members=members)


class PublicClient:
    def __init__(self, config, service):
        self.config, self.service = config, service

    def relative(self, uri):
        if uri == self.config.root_uri:
            return ""
        if not uri.startswith(self.config.root_uri + "/"):
            raise AssertionError("escaped URI")
        return uri[len(self.config.root_uri) + 1:]

    def stat(self, uri):
        self.service.calls.append(("stat", uri))
        relative = self.relative(uri)
        if not self.service.exists:
            raise FileNotFoundError("synthetic missing root")
        if relative in self.service.directories:
            directory, size = True, 0
        elif relative in self.service.files:
            directory, size = False, len(self.service.files[relative])
        else:
            raise FileNotFoundError("synthetic missing entry")
        return {"name": relative.rsplit("/", 1)[-1], "uri": uri,
                "isDir": directory, "size": size, "modTime": "2026-09-18T00:00:00Z"}

    def _request(self, method, route, *, query):
        assert method == "GET" and route == "/api/v1/fs/stat"
        assert set(query) == {"uri"} and query["uri"].endswith("/.relations.json")
        self.service.calls.append(("relations-probe", query["uri"]))
        try:
            return self.stat(query["uri"])
        except FileNotFoundError:
            raise r.OpenVikingHTTPError(404) from None

    def ls(self, uri, *, limit, offset):
        self.service.calls.append(("ls", uri, limit, offset))
        relative = self.relative(uri)
        names = sorted(name for name in set(self.service.files) | self.service.directories
                       if name and name.rpartition("/")[0] == relative
                       and name.rsplit("/", 1)[-1] not in r._RESERVED | {".relations.json"})
        rows = [self.stat(self.config.root_uri + "/" + name) for name in names[offset:offset + limit]]
        return self.service.list_mutator(rows) if self.service.list_mutator else rows

    def download(self, uri):
        self.service.calls.append(("download", uri))
        return self.service.files[self.relative(uri)]

    def mkdir(self, uri):
        self.service.calls.append(("mkdir", uri))
        self.service.before_mutation()
        relative = self.relative(uri)
        assert self.service.exists and relative and relative.rpartition("/")[0] in self.service.directories
        assert relative not in self.service.directories and relative not in self.service.files
        self.service.directories.add(relative)

    def batch_write(self, uri, data, *, create_only=False):
        self.service.calls.append(("batch-write", uri))
        self.service.before_mutation()
        relative = self.relative(uri)
        assert create_only is True and isinstance(data, bytes) and len(data) <= r.MAX_FILE_BYTES
        assert self.service.exists and relative.rpartition("/")[0] in self.service.directories
        assert relative not in self.service.directories and relative not in self.service.files
        self.service.files[relative] = data


class Service:
    def __init__(self, files, directories, *, exists=True):
        self.files = dict(files)
        self.directories = set(directories) | {""}
        for name in files:
            parent = name.rpartition("/")[0]
            while parent:
                self.directories.add(parent)
                parent = parent.rpartition("/")[0]
        self.exists, self.calls, self.list_mutator = exists, [], None
        self.before_mutation = lambda: (_ for _ in ()).throw(AssertionError("unexpected mutation"))


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="oc-recovery-test-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.live, self.bundle, self.target = (self.base / name for name in ("live", "bundle", "target"))
        self.live.mkdir(mode=0o700)
        self.source_key = secrets.token_hex(24)
        self.target_key = secrets.token_hex(24)
        self.sources = {
            "schema": r.SOURCES_SCHEMA, "code_version": "synthetic-1",
            "source": {"endpoint": "http://127.0.0.1:1933", "root_uri": "viking://resources/oc",
                       "coordination_dir": str(self.live / r._COORD),
                       "api_key_file": str(self.base / "source-key")},
            "restore": {"endpoint": "http://127.0.0.1:1934", "root_uri": "viking://resources/isolated/oc",
                        "api_key_file": str(self.base / "target-key")},
            "max_pack_bytes": 8 * 1024 * 1024, "max_entries": 3000,
            "max_unpacked_bytes": 16 * 1024 * 1024, "uncovered": []}
        self.private("source-key", self.source_key.encode())
        self.private("target-key", self.target_key.encode())
        trash = "content/desk/.oc-meta/trash/" + "a" * 32
        self.files = {"binary.bin": bytes(range(256)), "资料.txt": "原始正文".encode(),
                      ".abstract.md": b"generated", ".overview.md": b"generated too",
                      trash + "/payload": b"\x00\xff\r\n",
                      trash + "/meta.json": r._encode({"version": 1, "original_path": "folder/deleted.bin",
                                                      "state": "prepared", "kind": "file"})}
        self.source = Service(self.files, {"", "empty", "content", "content/desk"})
        self.destination = Service({}, {""}, exists=False)
        def pending_mutation():
            marker = json.loads((self.target / "restore-state.json").read_text())
            self.assertEqual(marker["state"], "PENDING")
            self.assertFalse((self.target / r._COORD / "binding.json").exists())
        self.destination.before_mutation = pending_mutation
        self.export_omit = None
        self.export_change = None
        self.import_failure = False
        self.import_failure_path = None
        self.readback_corrupt = False
        self.readback_corrupt_path = None
        self.lock_checks = 0
        self.transfers = []
        self.package_calls = []
        self.destination_declaration = copy.deepcopy(self.sources["restore"])
        self.client_configs = []

        def client(config):
            self.client_configs.append(config)
            if config.endpoint == self.sources["source"]["endpoint"]:
                service = self.source
            else:
                self.assertEqual(config.endpoint, self.destination_declaration["endpoint"])
                self.assertEqual(config.root_uri, self.destination_declaration["root_uri"])
                service = self.destination
            return PublicClient(config, service)

        self.addCleanup(patch.stopall)
        patch.object(r, "OpenVikingClient", side_effect=client).start()
        patch.object(store_module, "OpenVikingClient", side_effect=client).start()
        test = self

        class Transfer:
            def __init__(self, config):
                test.assertIn(config.endpoint, (test.sources["source"]["endpoint"],
                                               test.destination_declaration["endpoint"]))
                self.config = config

            def export_pack(self, path, *, max_bytes):
                source = self.config.endpoint == test.sources["source"]["endpoint"]
                service = test.source if source else test.destination
                if source:
                    # Prove recovery holds the real shared FileStore lock: an
                    # exclusive upgrade on the same thread MUST fail.
                    with test.assertRaises(FileLockOrderError):
                        with test.bound._coord.locked():
                            pass
                    test.lock_checks += 1
                base = (test.sources["source"] if source else test.destination_declaration)["root_uri"]
                prefix = self.config.root_uri.removeprefix(base).lstrip("/")
                test.assertTrue(not prefix or prefix in service.directories)
                def relative(name):
                    if not prefix:
                        return name
                    if name == prefix:
                        return ""
                    return name[len(prefix) + 1:] if name.startswith(prefix + "/") else None

                def visible(name):
                    return (name is not None and not r._RESERVED.intersection(name.split("/"))
                            and name.rsplit("/", 1)[-1] != ".relations.json")

                files = {relative(name): body for name, body in service.files.items()
                         if visible(relative(name))}
                directories = {relative(name) for name in service.directories if visible(relative(name))}
                if source and test.export_omit:
                    files.pop(relative(test.export_omit), None)
                if not source and test.readback_corrupt and not prefix:
                    files["binary.bin"] = b"wrong"
                if not source and test.readback_corrupt_path:
                    name = relative(test.readback_corrupt_path)
                    if name in files:
                        files[name] = b"wrong supplemental readback"
                raw = pack_fixture(self.config.root_uri, files, directories)
                test.assertLessEqual(len(raw), max_bytes)
                with r.pack._private_file(path, create=True) as stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
                if source and test.export_change:
                    service.files["binary.bin"] = b"changed-during-export"
                test.transfers.append("export-source" if source else "export-target")
                test.package_calls.append(("export-source" if source else "export-target", prefix))
                return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}

            def temp_upload(self, path, *, max_bytes):
                marker = json.loads((test.target / "restore-state.json").read_text())
                test.assertEqual(marker["state"], "PENDING")
                test.assertFalse((test.target / r._COORD / "binding.json").exists())
                # The upload is the already validated pack, never source reads.
                test.assertLessEqual(path.stat().st_size, max_bytes)
                with zipfile.ZipFile(path) as archive:
                    leaf = self.config.root_uri.rsplit("/", 1)[-1]
                    manifest = json.loads(archive.read(leaf + "/_ovpack/manifest.json"))
                    self.files = {entry["path"]: archive.read(leaf + "/files/" + entry["path"])
                                  for entry in manifest["entries"] if entry["kind"] == "file"}
                    self.directories = {entry["path"] for entry in manifest["entries"]
                                        if entry["kind"] == "directory"}
                test.transfers.append("upload")
                return UPLOAD

            def import_pack(self, upload):
                test.assertEqual(upload, UPLOAD)
                test.transfers.append("import")
                test.assertEqual(self.config.endpoint, test.destination_declaration["endpoint"])
                base = test.destination_declaration["root_uri"]
                prefix = self.config.root_uri.removeprefix(base).lstrip("/")
                test.package_calls.append(("import", prefix))
                if test.destination.exists:
                    test.assertNotIn(prefix, test.destination.directories)
                    test.assertNotIn(prefix, test.destination.files)
                test.destination.exists = True  # partial remote side effect
                test.destination.directories.add(prefix)
                if test.import_failure or test.import_failure_path == prefix:
                    raise RuntimeError(test.target_key + " upstream body " + str(test.live))
                def global_path(name):
                    return prefix + "/" + name if prefix and name else prefix or name

                test.destination.files.update({global_path(name): body for name, body in self.files.items()})
                test.destination.directories.update(global_path(name) for name in self.directories)
                return {"uri": self.config.root_uri}

        patch.object(r, "PackClient", Transfer).start()
        config = r._config(self.sources, "source", self.live / r._COORD)
        self.bound = r.OpenVikingStore(config)
        self.bound.initialize()
        self.source.calls.clear()

    def private(self, name, data):
        path = self.base / name
        with r.pack._private_file(path, create=True) as stream:
            stream.write(data)
        return path

    def capture(self):
        self.captured_files, self.captured_dirs = dict(self.source.files), set(self.source.directories)
        return r.backup(self.live, self.sources, self.bundle, apply=True, source_stopped=True)

    def restore(self, receipt, **kwargs):
        return r.restore(self.bundle, self.sources, self.target, apply=True,
                         expected_manifest_sha256=receipt["manifest_sha256"], **kwargs)

    def alternate_destination(self):
        return {"schema": r.DESTINATION_SCHEMA, "endpoint": "http://127.0.0.1:1935",
                "root_uri": "viking://resources/disaster/oc",
                "api_key_file": str(self.base / "disaster-key")}

    def test_destination_challenge_is_exact_offline_and_frozen(self):
        destination = self.alternate_destination()
        original, original_destination = copy.deepcopy(self.sources), copy.deepcopy(destination)
        digest = "a" * 64
        expected = hashlib.sha256(json.dumps({
            "schema": "oc.openviking-destination-approval/1", "manifest_sha256": digest,
            "source_identity_sha256": r._identity(self.sources),
            "original": self.sources["restore"], "destination": destination,
        }, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        with patch.object(r, "_read_private") as read, patch.object(r, "_config") as config, \
                patch.object(r, "OpenVikingClient") as client, patch.object(r, "PackClient") as transfer:
            self.assertEqual(r.destination_challenge(self.sources, digest, destination), expected)
            self.assertEqual(r.destination_challenge(self.sources, digest, dict(reversed(list(destination.items())))),
                             expected)
            changed = dict(destination, api_key_file=str(self.base / "other-key"))
            self.assertNotEqual(r.destination_challenge(self.sources, digest, changed), expected)
            changed_sources = copy.deepcopy(self.sources)
            changed_sources["restore"]["api_key_file"] = str(self.base / "old-key-changed")
            self.assertNotEqual(r.destination_challenge(changed_sources, digest, destination), expected)
            self.assertNotEqual(r.destination_challenge(self.sources, "b" * 64, destination), expected)
            for bad in (None, "", "A" * 64, "a" * 63, 1):
                with self.subTest(digest=bad), self.assertRaises(r.RecoveryError):
                    r.destination_challenge(self.sources, bad, destination)
            for mock in (read, config, client, transfer):
                mock.assert_not_called()
        self.assertEqual(self.sources, original)
        self.assertEqual(destination, original_destination)

    def test_destination_loader_shape_only_private_nofollow(self):
        destination = self.alternate_destination()
        declaration = self.private("destination.json", r._encode(destination))
        (self.base / "source-key").unlink()
        (self.base / "target-key").unlink()
        read = r._read_private
        with patch.object(r, "_read_private", wraps=read) as reads, \
                patch.object(r, "_config") as config, patch.object(r, "OpenVikingClient") as client:
            loaded = r.load_destination(declaration)
            reads.assert_called_once_with(declaration, r._SOURCES_LIMIT)
            config.assert_not_called()
            client.assert_not_called()
        self.assertEqual(loaded, destination)
        loaded["endpoint"] = "mutated"
        self.assertNotEqual(loaded, destination)
        alias = self.base / "destination-alias"
        alias.symlink_to(declaration)
        with self.assertRaises(r.RecoveryError):
            r.load_destination(alias)
        alias.unlink()
        os.link(declaration, alias)
        with self.assertRaises(r.RecoveryError):
            r.load_destination(declaration)
        alias.unlink()
        declaration.chmod(0o644)
        with self.assertRaises(r.RecoveryError):
            r.load_destination(declaration)
        declaration.chmod(0o600)
        for invalid in ({}, dict(destination, extra=True), dict(destination, schema="wrong"),
                        dict(destination, api_key_file="relative"),
                        dict(destination, endpoint=destination["endpoint"] + "/"),
                        dict(destination, root_uri="viking://resources")):
            declaration.write_bytes(r._encode(invalid))
            with self.subTest(invalid=invalid), self.assertRaises(r.RecoveryError):
                r.load_destination(declaration)
        declaration.write_bytes(b'{"schema":"one","schema":"two"}')
        with self.assertRaises(r.RecoveryError):
            r.load_destination(declaration)

    def reserved_source(self):
        self.source = Service({
            "docs/plain.bin": b"ordinary authority",
            "tasks/a/body.bin": b"task context\x00\xff",
            "tasks/a/_system/state.json": b'{"state":"ready"}',
            "tasks/a/_system/tasks/nested.bin": b"nested task context",
            "_system/tasks/other.bin": b"other root",
            "tasks/.abstract.md": b"generated task summary",
            "tasks/.oc-meta/.overview.md": b"generated metadata summary",
            "tasks/.oc-meta/state.json": b'{"logical":"relative"}',
        }, {"", "docs", "empty", "tasks/empty", "docs/tasks", "docs/_system"})

    def test_disaster_destination_restores_without_original_endpoints_or_keys(self):
        self.raw_source()
        receipt = self.capture()
        original = copy.deepcopy(self.sources)
        bundle_bytes = {path.name: path.read_bytes() for path in self.bundle.iterdir()}
        destination = self.alternate_destination()
        destination_before = copy.deepcopy(destination)
        key = secrets.token_hex(24)
        self.private("disaster-key", key.encode())
        self.destination_declaration = destination
        shutil.rmtree(self.live)
        (self.base / "source-key").unlink()
        (self.base / "target-key").unlink()
        self.source.exists = False
        self.source.calls.clear()
        self.client_configs.clear()
        challenge = r.destination_challenge(self.sources, receipt["manifest_sha256"], destination)
        read, write = r._read_private, r._write
        markers = []

        def record(path, document, **kwargs):
            if document.get("schema") == "oc.openviking-restore-state/1":
                markers.append(copy.deepcopy(document))
            return write(path, document, **kwargs)

        with patch.object(r, "_read_private", wraps=read) as reads, \
                patch.object(r, "_write", side_effect=record):
            result = self.restore(receipt, destination=destination, destination_approval=challenge)
        key_reads = [call.args[0] for call in reads.call_args_list if call.args[1] == 16384]
        self.assertEqual(key_reads, [Path(destination["api_key_file"])])
        self.assertTrue(self.client_configs)
        self.assertTrue(all(config.endpoint == destination["endpoint"] and config.api_key == key
                            for config in self.client_configs))
        self.assertEqual(self.source.calls, [])
        self.assertEqual(self.sources, original)
        self.assertEqual(destination, destination_before)
        self.assertEqual(bundle_bytes, {path.name: path.read_bytes() for path in self.bundle.iterdir()})
        self.assertEqual(self.manifest()["sources"], original)
        r.verify(self.bundle, self.sources, expected_manifest_sha256=receipt["manifest_sha256"])
        self.assertEqual(result["production_gate"], "blocked")
        self.assertEqual(result["restore"], "readback-verified")
        self.assertEqual(self.destination.files, {path: body for path, body in self.captured_files.items()
                                               if path.rsplit("/", 1)[-1] not in r._GENERATED})
        self.assertEqual(self.destination.directories, self.captured_dirs)
        evidence = json.loads((self.target / "recovery-evidence.json").read_text())
        self.assertEqual(evidence["target_identity_sha256"], r._digest({
            "endpoint": destination["endpoint"], "root_uri": destination["root_uri"]}))
        self.assertEqual([marker["state"] for marker in markers], ["PENDING", "SUCCEEDED"])
        for document in [*markers, evidence]:
            self.assertEqual(document["destination_sha256"], r._digest(destination))
            self.assertEqual(document["destination_approval_sha256"], challenge)
            for secret in (key, self.source_key, self.target_key, destination["api_key_file"],
                           self.sources["source"]["api_key_file"], self.sources["restore"]["api_key_file"]):
                self.assertNotIn(secret, json.dumps(document))
        binding = json.loads((self.target / r._COORD / "binding.json").read_text())
        self.assertEqual(binding["identity"]["root_uri"], destination["root_uri"])

    def test_destination_missing_wrong_or_drifted_approval_fails_before_io(self):
        destination = self.alternate_destination()
        digest = "a" * 64
        challenge = r.destination_challenge(self.sources, digest, destination)
        drifted = dict(destination, api_key_file=str(self.base / "different-key"))
        cases = [(destination, None), (destination, "0" * 64), (destination, challenge.upper()),
                 (destination, True), (drifted, challenge)]
        with patch.object(r, "_verified") as proof, patch.object(r, "_config") as config, \
                patch.object(r, "OpenVikingClient") as client, patch.object(r, "PackClient") as transfer:
            for declaration, approval in cases:
                with self.subTest(approval=approval), self.assertRaises(r.RecoveryError) as caught:
                    r.restore(self.bundle, self.sources, self.target, apply=True,
                              expected_manifest_sha256=digest, destination=declaration,
                              destination_approval=approval)
                self.assertEqual(str(caught.exception), "destination approval required")
                self.assertEqual(caught.exception.approval_sha256,
                                 r.destination_challenge(self.sources, digest, declaration))
            for mock in (proof, config, client, transfer):
                mock.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_destination_does_not_relax_apply_anchor_sources_or_isolation(self):
        receipt = self.capture()
        destination = self.alternate_destination()
        digest = receipt["manifest_sha256"]
        challenge = r.destination_challenge(self.sources, digest, destination)
        with patch.object(r, "_config") as config, patch.object(r, "OpenVikingClient") as client:
            for options in ({"apply": False, "expected_manifest_sha256": digest},
                            {"apply": True, "expected_manifest_sha256": None},
                            {"apply": True, "expected_manifest_sha256": "bad"}):
                with self.subTest(options=options), self.assertRaises(r.RecoveryError):
                    r.restore(self.bundle, self.sources, self.target, destination=destination,
                              destination_approval=challenge, **options)
            with self.assertRaisesRegex(r.RecoveryError, "destination declaration required"):
                self.restore(receipt, destination_approval=challenge)
            for endpoint in (self.sources["source"]["endpoint"], "http://localhost:1933",
                             "http://[::1]:1933", "HTTP://127.0.0.1:1935"):
                with self.subTest(endpoint=endpoint), self.assertRaises(r.RecoveryError):
                    r.destination_challenge(self.sources, digest, dict(destination, endpoint=endpoint))
            with self.assertRaisesRegex(r.RecoveryError, "root leaf"):
                r.destination_challenge(self.sources, digest,
                                        dict(destination, root_uri="viking://resources/other"))
            rebound = r._effective_sources(self.sources, destination)
            rebound_challenge = r.destination_challenge(rebound, digest, destination)
            with self.assertRaisesRegex(r.RecoveryError, "sources mismatch"):
                r.restore(self.bundle, rebound, self.target, apply=True, expected_manifest_sha256=digest,
                          destination=destination, destination_approval=rebound_challenge)
            wrong = "0" * 64
            with self.assertRaisesRegex(r.RecoveryError, "trusted manifest mismatch"):
                r.restore(self.bundle, self.sources, self.target, apply=True, expected_manifest_sha256=wrong,
                          destination=destination,
                          destination_approval=r.destination_challenge(self.sources, wrong, destination))
            config.assert_not_called()
            client.assert_not_called()
        self.assertFalse(self.target.exists())

    def manifest(self):
        return json.loads((self.bundle / "manifest.json").read_text())

    def test_destination_output_protects_new_and_old_keys_live_and_bundle(self):
        receipt = self.capture()
        destination = self.alternate_destination()
        # A missing key nested below an otherwise valid new target must still
        # block output, rather than first attempting to read that key.
        destination["api_key_file"] = str(self.target / "private-key")
        challenge = r.destination_challenge(self.sources, receipt["manifest_sha256"], destination)
        with patch.object(r, "_config") as config, patch.object(r, "OpenVikingClient") as client:
            for target in (self.target, Path(destination["api_key_file"]), self.base / "source-key",
                           self.base / "target-key", self.live / "nested", self.bundle / "nested"):
                with self.subTest(target=target), self.assertRaisesRegex(r.RecoveryError, "overlaps"):
                    r.restore(self.bundle, self.sources, target, apply=True,
                              expected_manifest_sha256=receipt["manifest_sha256"],
                              destination=destination, destination_approval=challenge)
            config.assert_not_called()
            client.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_destination_key_must_be_private_after_valid_proof_and_approval(self):
        receipt = self.capture()
        destination = self.alternate_destination()
        key = self.private("disaster-key", b"synthetic-new-key")
        challenge = r.destination_challenge(self.sources, receipt["manifest_sha256"], destination)
        with patch.object(r, "OpenVikingClient") as client:
            key.chmod(0o644)
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt, destination=destination, destination_approval=challenge)
            key.chmod(0o600)
            alias = self.base / "hardlinked-key"
            os.link(key, alias)
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt, destination=destination, destination_approval=challenge)
            alias.unlink()
            key.unlink()
            key.symlink_to(self.base / "target-key")
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt, destination=destination, destination_approval=challenge)
            client.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_destination_failed_readback_keeps_target_evidence_without_activation(self):
        receipt = self.capture()
        destination = self.alternate_destination()
        self.private("disaster-key", b"synthetic-new-key")
        self.destination_declaration = destination
        challenge = r.destination_challenge(self.sources, receipt["manifest_sha256"], destination)
        self.readback_corrupt = True
        with patch.object(r.OpenVikingStore, "initialize") as initialize:
            with self.assertRaisesRegex(r.RecoveryError, "restore failed; target retained for manual inspection"):
                self.restore(receipt, destination=destination, destination_approval=challenge)
            initialize.assert_not_called()
        marker = json.loads((self.target / "restore-state.json").read_text())
        self.assertEqual(marker["state"], "FAILED")
        self.assertEqual(marker["destination_sha256"], r._digest(destination))
        self.assertEqual(marker["destination_approval_sha256"], challenge)
        self.assertFalse((self.target / r._COORD / "binding.json").exists())
        self.assertFalse((self.target / "recovery-evidence.json").exists())
        self.assertNotIn(destination["api_key_file"], json.dumps(marker))

    def rewrite_manifest(self, document):
        r._write(self.bundle / "manifest.json", document, create=False)

    def test_reserved_nested_packages_union_and_source_loss_restore(self):
        self.reserved_source()
        receipt = self.capture()
        document = self.manifest()
        paths = [item["path"] for item in document["supplements"]]
        expected = sorted(["tasks", "_system", "_system/tasks", "docs/tasks", "docs/_system",
                           "tasks/a/_system", "tasks/a/_system/tasks"],
                          key=lambda path: (path.count("/"), path))
        self.assertEqual(paths, expected)
        self.assertEqual(document["pack"]["content_inventory"], {
            "": {"kind": "directory"}, "docs": {"kind": "directory"},
            "docs/plain.bin": document["source_ledger"]["docs/plain.bin"],
            "empty": {"kind": "directory"}})
        self.assertEqual(r.package_inventory(document), document["source_ledger"])
        self.assertNotIn("tasks/.oc-meta/.overview.md", document["source_ledger"])
        self.assertIn("tasks/.oc-meta/state.json", document["source_ledger"])
        self.assertEqual(receipt["payload_bytes"], document["pack"]["pack_bytes"]
                         + sum(item["report"]["pack_bytes"] for item in document["supplements"]))
        self.assertEqual(self.lock_checks, 1 + len(expected))
        for number, item in enumerate(document["supplements"], 1):
            self.assertEqual(item["file"], f"supplement-{number:06d}.ovpack")
            self.assertEqual(item["report"]["root_uri"], self.sources["source"]["root_uri"] + "/" + item["path"])
            self.assertEqual((self.bundle / item["file"]).stat().st_mode & 0o777, 0o600)
        self.assertEqual(set(os.listdir(self.bundle)),
                         {"manifest.json", "content.ovpack", *(item["file"] for item in document["supplements"])})
        shutil.rmtree(self.live)
        (self.base / "source-key").unlink()
        self.source.exists = False
        self.source.calls.clear()
        r.verify(self.bundle, self.sources, expected_manifest_sha256=receipt["manifest_sha256"])
        self.restore(receipt)
        self.assertEqual(self.source.calls, [])
        self.assertEqual(self.destination.files, self.captured_files)
        self.assertEqual(self.destination.directories, self.captured_dirs)
        for operation in ("export-source", "import", "export-target"):
            self.assertEqual([path for action, path in self.package_calls if action == operation], ["", *expected])
        self.assertEqual(json.loads((self.target / "restore-state.json").read_text())["state"], "SUCCEEDED")

    def test_reserved_probes_follow_full_pagination_and_404_is_normal(self):
        self.source = Service({f"file-{i:04}": b"" for i in range(1001)}, {"", "tasks"})
        self.capture()
        root = self.sources["source"]["root_uri"]
        calls = self.source.calls
        second_page = calls.index(("ls", root, 1000, 1000))
        probe = calls.index(("stat", root + "/tasks"))
        self.assertLess(second_page, probe)
        self.assertIn(("stat", root + "/_system"), calls)
        self.assertIn(("stat", root + "/tasks/tasks"), calls)
        self.assertEqual(len(self.manifest()["supplements"]), 1)

    def test_present_unlisted_entries_consume_scan_bound(self):
        self.source = Service({}, {"", "tasks", "_system"})
        for cap in (1, 2):
            sources = dict(self.sources, max_entries=cap)
            with self.subTest(cap=cap), self.assertRaisesRegex(r.RecoveryError, "entry bound"):
                r.backup(self.live, sources, self.bundle, apply=True, source_stopped=True)
        self.assertEqual(self.transfers, [])
        ledger = r._inventory(PublicClient(self.bound.config, self.source), dict(self.sources, max_entries=3))
        self.assertEqual(set(ledger), {"", "tasks", "_system"})

    def raw_source(self):
        trash = "content/desk/.oc-meta/trash/" + "b" * 32
        payload = trash + "/payload"
        self.source = Service({
            "tasks": b"reserved regular file\x00\xff",
            "docs/_system": b"",
            "visible/tasks/a/_system": b"reserved file inside a pack",
            "visible/tasks/plain": b"packed authority",
            payload + "/tasks/body": b"raw trash bytes\r\n\x00\xff",
            payload + "/tasks/deep/_system/leaf": b"nested raw bytes",
            payload + "/tasks/ordinary": b"ordinary leaf beneath raw root",
            payload + "/tasks/.overview.md": b"derived raw summary, not authority",
            payload + "/ordinary": b"packed trash bytes",
            ".oc-meta/tasks/body": b"internal reserved root",
            trash + "/meta.json": r._encode({"version": 1, "original_path": "deleted",
                                            "state": "prepared", "kind": "directory"}),
        }, {"", payload + "/tasks/empty", payload + "/_system", "visible/_system"})
        return payload

    def test_reserved_files_and_internal_subtrees_raw_full_preservation(self):
        payload = self.raw_source()
        receipt = self.capture()
        document = self.manifest()
        raw = document["raw_materials"]
        self.assertEqual([part["path"] for part in document["supplements"]],
                         ["visible/_system", "visible/tasks"])
        self.assertEqual([item["path"] for item in raw],
                         sorted((item["path"] for item in raw), key=lambda path: (path.count("/"), path)))
        self.assertEqual({item["path"] for item in raw}, {
            "tasks", "docs/_system", "visible/tasks/a/_system", ".oc-meta/tasks", ".oc-meta/tasks/body",
            payload + "/_system", payload + "/tasks", payload + "/tasks/body",
            payload + "/tasks/deep", payload + "/tasks/deep/_system",
            payload + "/tasks/deep/_system/leaf", payload + "/tasks/ordinary", payload + "/tasks/empty"})
        self.assertEqual(r.package_inventory(document), document["source_ledger"])
        for item in raw:
            if item["kind"] == "file":
                self.assertEqual(item["file"], "raw-" + hashlib.sha256(item["path"].encode()).hexdigest() + ".bin")
                path = self.bundle / item["file"]
                self.assertEqual(path.read_bytes(), self.captured_files[item["path"]])
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            else:
                self.assertEqual((item["file"], item["size"], item["sha256"]), (None, 0, None))
        self.assertEqual(receipt["payload_bytes"], document["pack"]["pack_bytes"]
                         + sum(part["report"]["pack_bytes"] for part in document["supplements"])
                         + sum(item["size"] for item in raw))
        shutil.rmtree(self.live)
        (self.base / "source-key").unlink()
        self.source.exists = False
        self.source.calls.clear()
        r.verify(self.bundle, self.sources, expected_manifest_sha256=receipt["manifest_sha256"])
        self.restore(receipt)
        self.assertEqual(self.source.calls, [])
        self.assertEqual(self.destination.files, {path: body for path, body in self.captured_files.items()
                                               if path.rsplit("/", 1)[-1] not in r._GENERATED})
        self.assertEqual(self.destination.directories, self.captured_dirs)
        mutations = [(kind, uri.removeprefix(self.sources["restore"]["root_uri"] + "/"))
                     for kind, *args in self.destination.calls if kind in ("mkdir", "batch-write")
                     for uri in args]
        self.assertEqual(mutations, [("mkdir" if item["kind"] == "directory" else "batch-write", item["path"])
                                     for item in raw])
        self.assertEqual(json.loads((self.target / "restore-state.json").read_text())["state"], "SUCCEEDED")

    def test_probe_metadata_and_non404_fail_closed(self):
        self.source = Service({"tasks/body": b"authority"}, {""})
        original = PublicClient.stat
        root = self.sources["source"]["root_uri"]
        for field, value in (("uri", root + "/foreign"), ("size", -1), ("isDir", "true")):
            def corrupt(client, uri):
                row = original(client, uri)
                return dict(row, **{field: value}) if uri == root + "/tasks" else row
            with self.subTest(field=field), patch.object(PublicClient, "stat", corrupt):
                with self.assertRaises(r.RecoveryError):
                    self.capture()
        def denied(client, uri):
            if uri == root + "/_system":
                raise PermissionError("not a 404")
            return original(client, uri)
        with patch.object(PublicClient, "stat", denied), self.assertRaises(r.RecoveryError):
            self.capture()
        self.assertEqual(self.transfers, [])

    def test_relations_hidden_by_ls_and_export_fail_before_any_capture(self):
        for directory in ("", "docs", "tasks", ".oc-meta/trash/payload/tasks/empty"):
            for is_directory in (False, True):
                name = (directory + "/" if directory else "") + ".relations.json"
                self.source = Service({name: b"must not read"}, {"", directory})
                if is_directory:
                    del self.source.files[name]
                    self.source.directories.add(name)
                with self.subTest(directory=directory, is_directory=is_directory):
                    with self.assertRaisesRegex(r.RecoveryError, "relations"):
                        self.capture()
                    self.assertFalse(self.bundle.exists())
                    self.assertEqual(self.transfers, [])
                    root = self.sources["source"]["root_uri"]
                    self.assertIn(("relations-probe", root + "/" + name), self.source.calls)
                    self.assertNotIn(("download", root + "/" + name), self.source.calls)

    def test_relations_probe_every_scanned_directory_and_non404_rejection(self):
        self.raw_source()
        client = PublicClient(self.bound.config, self.source)
        ledger = r._inventory(client, self.sources)
        expected = {self.bound.config.root_uri + ("/" + path if path else "") + "/.relations.json"
                    for path, row in ledger.items() if row["kind"] == "directory"}
        probes = [call[1] for call in self.source.calls if call[0] == "relations-probe"]
        self.assertEqual(set(probes), expected)
        self.assertEqual(len(probes), len(expected))
        for error in (r.OpenVikingHTTPError(403), r.OpenVikingHTTPError(500),
                      TimeoutError(), FileNotFoundError("not an HTTP 404")):
            with self.subTest(error=type(error)), patch.object(PublicClient, "_request", side_effect=error):
                with self.assertRaises(r.RecoveryError):
                    self.capture()
        self.assertEqual(self.transfers, [])

    def test_raw_material_tamper_and_private_file_rules_before_restore(self):
        self.raw_source()
        receipt = self.capture()
        item = next(item for item in self.manifest()["raw_materials"] if item["file"] is not None)
        path = self.bundle / item["file"]
        body = path.read_bytes()
        for mutation in ("missing", "hash", "oversize", "public", "symlink", "hardlink"):
            with self.subTest(mutation=mutation):
                if mutation == "missing":
                    path.unlink()
                elif mutation == "hash":
                    path.write_bytes(bytes(value ^ 1 for value in body))
                elif mutation == "oversize":
                    with path.open("wb") as stream:
                        stream.truncate(r.MAX_FILE_BYTES + 1)
                elif mutation == "public":
                    path.chmod(0o644)
                elif mutation == "symlink":
                    path.unlink()
                    path.symlink_to(self.bundle / "content.ovpack")
                else:
                    os.link(path, self.base / "raw-link")
                with self.assertRaises(r.RecoveryError):
                    r.verify(self.bundle, self.sources)
                with self.assertRaises(r.RecoveryError):
                    self.restore(receipt)
                self.assertFalse(self.target.exists())
                if mutation == "hardlink":
                    (self.base / "raw-link").unlink()
                path.unlink(missing_ok=True)
                with r.pack._private_file(path, create=True) as stream:
                    stream.write(body)
        self.assertNotIn("upload", self.transfers)

    def test_raw_plan_is_exact_and_shell_cannot_hide_extra_materials(self):
        self.raw_source()
        self.capture()
        original = self.manifest()
        mutations = [lambda d: d.pop("raw_materials"),
                     lambda d: d["raw_materials"].pop(),
                     lambda d: d["raw_materials"].append(d["raw_materials"][0]),
                     lambda d: d["raw_materials"].reverse(),
                     lambda d: d["raw_materials"][0].update(path="../escape"),
                     lambda d: d["raw_materials"][0].update(file="../content.ovpack"),
                     lambda d: d["raw_materials"][0].update(kind="directory"),
                     lambda d: d["raw_materials"][0].update(size=True),
                     lambda d: d["raw_materials"][0].update(sha256="0" * 64),
                     lambda d: d["raw_materials"][0].update(extra=True),
                     lambda d: d.update(payload_bytes=d["payload_bytes"] - 1)]
        for mutate in mutations:
            document = copy.deepcopy(original)
            mutate(document)
            self.rewrite_manifest(document)
            with self.subTest(mutation=mutate), self.assertRaises(r.RecoveryError):
                r.verify(self.bundle, self.sources)
        self.rewrite_manifest(original)
        extra = self.bundle / ("raw-" + "0" * 64 + ".bin")
        with r.pack._private_file(extra, create=True) as stream:
            stream.write(b"")
        with self.assertRaises(r.RecoveryError):
            r.verify(self.bundle, self.sources)
        extra.unlink()
        # Raw bytes cannot be claimed by any pack, even with a matching hash.
        document = copy.deepcopy(original)
        document["pack"]["content_inventory"]["tasks"] = document["source_ledger"]["tasks"]
        with self.assertRaises(r.RecoveryError):
            r.package_inventory(document)

    def test_raw_and_pack_combined_exact_bounds(self):
        self.raw_source()
        self.capture()
        original = self.manifest()
        reports = [original["pack"], *(item["report"] for item in original["supplements"])]
        raw = original["raw_materials"]
        raw_bytes = sum(item["size"] for item in raw)
        totals = {"max_pack_bytes": sum(report["pack_bytes"] for report in reports) + raw_bytes,
                  "max_entries": sum(report["files"] + report["directories"] + 4 for report in reports) + len(raw),
                  "max_unpacked_bytes": sum(report["unpacked_bytes"] for report in reports) + raw_bytes}
        for field, total in totals.items():
            sources = dict(self.sources, **{field: total - 1})
            document = copy.deepcopy(original)
            document["sources"] = sources
            self.rewrite_manifest(document)
            with self.subTest(field=field), self.assertRaises(r.RecoveryError):
                r.verify(self.bundle, sources)
            with self.assertRaises(r.RecoveryError):
                r.backup(self.live, sources, self.base / ("raw-over-" + field), apply=True, source_stopped=True)
        sources = dict(self.sources, **totals)
        document = copy.deepcopy(original)
        document["sources"] = sources
        self.rewrite_manifest(document)
        r.verify(self.bundle, sources)
        receipt = r.backup(self.live, sources, self.base / "raw-exact", apply=True, source_stopped=True)
        self.assertEqual(receipt["payload_bytes"], totals["max_pack_bytes"])

    def test_raw_capture_shared_lock_hash_and_after_inventory(self):
        self.raw_source()
        original = PublicClient.download
        downloads = 0
        def changed(client, uri):
            nonlocal downloads
            if uri == client.config.root_uri + "/tasks":
                with self.assertRaises(FileLockOrderError):
                    with self.bound._coord.locked():
                        pass
                downloads += 1
                if downloads == 2:
                    return b"x" * len(self.source.files["tasks"])
            return original(client, uri)
        with patch.object(PublicClient, "download", changed), self.assertRaisesRegex(r.RecoveryError, "raw file"):
            self.capture()
        self.assertFalse(self.bundle.exists())
        capture = r._capture_raw
        def mutate(client, directory, materials):
            capture(client, directory, materials)
            self.source.files["tasks"] = b"changed after raw capture"
        with patch.object(r, "_capture_raw", side_effect=mutate), self.assertRaisesRegex(r.RecoveryError, "changed during capture"):
            self.capture()
        self.assertFalse(self.bundle.exists())

    def test_raw_mutation_failure_no_retry_no_binding_and_durable_failure(self):
        self.raw_source()
        receipt = self.capture()
        original = PublicClient.batch_write
        attempts = []
        def fail(client, uri, data, *, create_only=False):
            attempts.append(uri)
            original(client, uri, data, create_only=create_only)
            raise r.OpenVikingHTTPError(409, method="POST", route="/api/v1/content/batch-write",
                                        single_operation=True, code="CONFLICT", conflict_type="path_busy",
                                        retryable=True, resource_matches=True)
        with patch.object(PublicClient, "batch_write", fail), \
                patch.object(r.OpenVikingStore, "initialize") as initialize:
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt)
            initialize.assert_not_called()
        self.assertEqual(len(attempts), 1)
        self.assertIn("tasks", self.destination.files)
        self.assertFalse((self.target / r._COORD / "binding.json").exists())
        self.assertEqual(json.loads((self.target / "restore-state.json").read_text())["state"], "FAILED")
        with self.assertRaises(r.RecoveryError):
            self.restore(receipt)
        self.assertEqual(len(attempts), 1)

    def test_raw_directory_failure_retains_partial_restore(self):
        self.raw_source()
        receipt = self.capture()
        original = PublicClient.mkdir
        attempts = []
        def fail(client, uri):
            attempts.append(uri)
            original(client, uri)
            raise TimeoutError("unknown mkdir result")
        with patch.object(PublicClient, "mkdir", fail), \
                patch.object(r.OpenVikingStore, "initialize") as initialize:
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt)
            initialize.assert_not_called()
        self.assertEqual(len(attempts), 1)
        self.assertIn(".oc-meta/tasks", self.destination.directories)
        self.assertEqual(json.loads((self.target / "restore-state.json").read_text())["state"], "FAILED")

    def test_raw_create_collision_never_overwrites(self):
        self.raw_source()
        receipt = self.capture()
        original = r._absent_remote
        def collide(client, uri=None):
            if uri == client.config.root_uri + "/tasks":
                self.destination.files["tasks"] = b"foreign authority"
            return original(client, uri)
        with patch.object(r, "_absent_remote", side_effect=collide), self.assertRaises(r.RecoveryError):
            self.restore(receipt)
        self.assertEqual(self.destination.files["tasks"], b"foreign authority")
        self.assertFalse(any(call[0] in ("batch-write", "mkdir") for call in self.destination.calls))
        self.assertFalse((self.target / r._COORD / "binding.json").exists())

    def test_raw_immediate_readback_mismatch_stops_before_next_mutation(self):
        self.raw_source()
        receipt = self.capture()
        original = PublicClient.batch_write
        def corrupt(client, uri, data, *, create_only=False):
            original(client, uri, data, create_only=create_only)
            self.destination.files[client.relative(uri)] = bytes(value ^ 1 for value in data)
        with patch.object(PublicClient, "batch_write", corrupt), \
                patch.object(r.OpenVikingStore, "initialize") as initialize:
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt)
            initialize.assert_not_called()
        self.assertEqual(sum(call[0] in ("batch-write", "mkdir") for call in self.destination.calls), 1)
        self.assertEqual(json.loads((self.target / "restore-state.json").read_text())["state"], "FAILED")

    def test_raw_readback_after_reexport_detects_changed_bytes(self):
        self.raw_source()
        receipt = self.capture()
        original = r._export_packages
        def corrupt(config, directory, sources, ledger):
            result = original(config, directory, sources, ledger)
            self.destination.files["tasks"] = b"changed while re-exporting"
            return result
        with patch.object(r, "_export_packages", side_effect=corrupt), \
                patch.object(r.OpenVikingStore, "initialize") as initialize:
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt)
            initialize.assert_not_called()
        self.assertEqual(json.loads((self.target / "restore-state.json").read_text())["state"], "FAILED")

    def test_raw_file_at_runtime_limit_and_empty_directory_only(self):
        self.source = Service({"tasks": b"x" * r.MAX_FILE_BYTES},
                              {"", ".oc-meta", ".oc-meta/_system"})
        self.sources["max_pack_bytes"] = 2 * r.MAX_FILE_BYTES
        receipt = self.capture()
        self.restore(receipt)
        self.assertEqual(self.destination.files, self.captured_files)
        self.assertEqual(self.destination.directories, self.captured_dirs)
        self.assertEqual([(item["path"], item["kind"]) for item in self.manifest()["raw_materials"]],
                         [("tasks", "file"), (".oc-meta/_system", "directory")])

    def test_raw_empty_subtree_without_any_files(self):
        self.source = Service({}, {"", ".oc-meta", ".oc-meta/tasks", ".oc-meta/tasks/empty"})
        receipt = self.capture()
        document = self.manifest()
        self.assertEqual(document["supplements"], [])
        self.assertTrue(all(item["file"] is None for item in document["raw_materials"]))
        self.assertEqual(set(os.listdir(self.bundle)), {"manifest.json", "content.ovpack"})
        self.assertEqual(receipt["payload_bytes"], document["pack"]["pack_bytes"])
        self.restore(receipt)
        self.assertEqual(self.destination.files, {})
        self.assertEqual(self.destination.directories, self.captured_dirs)

    def test_hidden_relations_created_on_restore_never_activate(self):
        self.raw_source()
        receipt = self.capture()
        original = r._restore_raw
        def add_relations(client, bundle, materials):
            original(client, bundle, materials)
            self.destination.files[".oc-meta/tasks/.relations.json"] = b"invisible in listing and pack"
        with patch.object(r, "_restore_raw", side_effect=add_relations), \
                patch.object(r.OpenVikingStore, "initialize") as initialize:
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt)
            initialize.assert_not_called()
        self.assertEqual(json.loads((self.target / "restore-state.json").read_text())["state"], "FAILED")
        self.assertFalse(any(action == "export-target" for action, _ in self.package_calls))

    def test_generated_names_ignored_but_archive_bytes_still_verified(self):
        self.source.files["content/desk/.oc-meta/.abstract.md"] = b"derived inside metadata"
        self.source.files["content/desk/.oc-meta/.overview.md"] = b"another derived summary"
        self.capture()
        document = self.manifest()
        self.assertFalse(any(path.rsplit("/", 1)[-1] in r._GENERATED for path in document["source_ledger"]))
        path = self.bundle / "content.ovpack"
        # Replace a generated member without updating the embedded manifest/hash.
        with zipfile.ZipFile(path) as archive:
            entries = [(info, archive.read(info)) for info in archive.infolist()]
        changed = False
        with zipfile.ZipFile(path, "w") as archive:
            for info, body in entries:
                if info.filename.endswith("/files/content/desk/.oc-meta/.abstract.md"):
                    body = b"tampered derived bytes"
                    changed = True
                archive.writestr(info, body)
        self.assertTrue(changed)
        with self.assertRaises(r.RecoveryError):
            r.verify(self.bundle, self.sources)

    def test_probe_stat_changes_before_traversal_are_rejected(self):
        self.source = Service({"tasks/body": b"authority"}, {""})
        original = PublicClient.stat
        count = 0
        def change(client, uri):
            nonlocal count
            row = original(client, uri)
            if uri.endswith("/tasks"):
                count += 1
                if count == 3:
                    row["modTime"] = "2026-09-18T00:00:01Z"
            return row
        with patch.object(PublicClient, "stat", change), self.assertRaisesRegex(r.RecoveryError, "changed"):
            self.capture()
        self.assertEqual(self.transfers, [])

    def test_backup_verify_binary_empty_dirs_trash_and_real_shared_lock(self):
        coordination = self.live / r._COORD
        original_binding = (coordination / "binding.json").read_bytes()
        original_lock = (coordination / ".oc-storage/write.lock").stat()
        receipt = self.capture()
        self.assertEqual(self.lock_checks, 1)
        self.assertEqual((coordination / "binding.json").read_bytes(), original_binding)
        self.assertEqual((coordination / ".oc-storage/write.lock").stat().st_ino, original_lock.st_ino)
        self.assertFalse((coordination / "pending.json").exists())
        self.assertEqual(set(os.listdir(self.bundle)), {"manifest.json", "content.ovpack"})
        manifest = json.loads((self.bundle / "manifest.json").read_text())
        self.assertEqual(manifest["supplements"], [])
        self.assertEqual(manifest["raw_materials"], [])
        self.assertEqual(manifest["payload_bytes"], manifest["pack"]["pack_bytes"])
        ledger = manifest["source_ledger"]
        self.assertEqual(ledger["empty"], {"kind": "directory"})
        self.assertEqual(ledger["binary.bin"]["sha256"], hashlib.sha256(self.files["binary.bin"]).hexdigest())
        self.assertTrue(any(name.endswith("/meta.json") for name in ledger))
        self.assertNotIn(".abstract.md", ledger)
        self.assertEqual(manifest["coordination"]["state"], "ready-no-pending")
        self.assertEqual(manifest["sources"], self.sources)
        self.assertEqual(self.bundle.stat().st_mode & 0o777, 0o700)
        for name in ("manifest.json", "content.ovpack"):
            self.assertEqual((self.bundle / name).stat().st_mode & 0o777, 0o600)
        self.assertNotIn(self.source_key, (self.bundle / "manifest.json").read_text())
        verified = r.verify(self.bundle, self.sources, expected_manifest_sha256=receipt["manifest_sha256"])
        self.assertEqual(verified["action"], "verify")
        self.assertEqual(verified["payload_bytes"], receipt["payload_bytes"])
        self.assertEqual(verified["production_gate"], "blocked")

    def test_missing_corrupt_or_nonprivate_supplement_rejected_before_restore(self):
        self.reserved_source()
        receipt = self.capture()
        document = self.manifest()
        path = self.bundle / document["supplements"][0]["file"]
        raw = path.read_bytes()
        for mutation in ("missing", "corrupt", "public", "symlink", "hardlink"):
            with self.subTest(mutation=mutation):
                if mutation == "missing":
                    path.unlink()
                elif mutation == "corrupt":
                    path.write_bytes(raw[:-10])
                elif mutation == "public":
                    path.chmod(0o644)
                elif mutation == "symlink":
                    path.unlink()
                    path.symlink_to(self.bundle / "content.ovpack")
                else:
                    os.link(path, self.base / "extra-link")
                with self.assertRaises(r.RecoveryError):
                    r.verify(self.bundle, self.sources)
                with self.assertRaises(r.RecoveryError):
                    self.restore(receipt)
                self.assertFalse(self.target.exists())
                if mutation == "hardlink":
                    (self.base / "extra-link").unlink()
                path.unlink(missing_ok=True)
                with r.pack._private_file(path, create=True) as stream:
                    stream.write(raw)
        self.assertNotIn("upload", self.transfers)

    def test_unsafe_missing_duplicate_and_wrong_root_supplement_mappings(self):
        self.reserved_source()
        self.capture()
        original = self.manifest()
        mutations = [
            lambda d: d["supplements"].pop(),
            lambda d: d["supplements"].append(copy.deepcopy(d["supplements"][0])),
            lambda d: d["supplements"].reverse(),
            lambda d: d["supplements"][0].update(path="../tasks"),
            lambda d: d["supplements"][0].update(path="docs"),
            lambda d: d["supplements"][0].update(file="../content.ovpack"),
            lambda d: d["supplements"][0].update(file="content.ovpack"),
            lambda d: d["supplements"][0]["report"].update(root_uri="viking://resources/foreign/_system"),
            lambda d: d.update(payload_bytes=d["pack"]["pack_bytes"]),
            lambda d: d.update(payload_bytes=True),
        ]
        for mutate in mutations:
            document = copy.deepcopy(original)
            mutate(document)
            self.rewrite_manifest(document)
            with self.subTest(mutate=mutate), self.assertRaises(r.RecoveryError):
                r.verify(self.bundle, self.sources)
        self.rewrite_manifest(original)
        # Even a self-consistent alternate report cannot change the archive root.
        item = original["supplements"][0]
        path = self.bundle / item["file"]
        raw = pack_fixture("viking://resources/foreign/" + item["path"], {}, {""})
        path.write_bytes(raw)
        with self.assertRaises(r.RecoveryError):
            r.verify(self.bundle, self.sources)

    def test_primary_and_supplement_ordinary_omissions_are_never_excused(self):
        self.reserved_source()
        for name in ("docs/plain.bin", "tasks/a/body.bin", "tasks/a/_system/state.json",
                     "tasks/a/_system/tasks/nested.bin"):
            self.export_omit = name
            with self.subTest(name=name), self.assertRaisesRegex(r.RecoveryError, "omitted"):
                self.capture()
            self.assertFalse(self.bundle.exists())

    def test_package_partition_cannot_cover_ordinary_omission_with_wrong_pack(self):
        self.reserved_source()
        self.capture()
        document = self.manifest()
        item = next(part for part in document["supplements"] if part["path"] == "tasks")
        for relative, row in (("../docs/plain.bin", document["source_ledger"]["docs/plain.bin"]),
                              ("a/_system", {"kind": "directory"}),
                              ("a/_system/state.json", document["source_ledger"]["tasks/a/_system/state.json"])):
            corrupt = copy.deepcopy(document)
            supplement = next(part for part in corrupt["supplements"] if part["path"] == item["path"])
            supplement["report"]["content_inventory"][relative] = row
            with self.subTest(relative=relative), self.assertRaises(r.RecoveryError):
                r.package_inventory(corrupt)
        corrupt = copy.deepcopy(document)
        del corrupt["pack"]["content_inventory"]["docs/plain.bin"]
        with self.assertRaises(r.RecoveryError):
            r.package_inventory(corrupt)

    def test_combined_archive_bounds_not_reset_per_package(self):
        self.reserved_source()
        self.capture()
        original = self.manifest()
        reports = [original["pack"], *(item["report"] for item in original["supplements"])]
        totals = {"max_pack_bytes": sum(report["pack_bytes"] for report in reports),
                  "max_entries": sum(report["files"] + report["directories"] + 4 for report in reports),
                  "max_unpacked_bytes": sum(report["unpacked_bytes"] for report in reports)}
        for field, total in totals.items():
            sources = dict(self.sources, **{field: total - 1})
            # Offline checking must apply combined bounds even when each archive
            # independently fits. Source declaration/digest are updated deliberately.
            document = copy.deepcopy(original)
            document["sources"] = sources
            self.rewrite_manifest(document)
            with self.subTest(field=field), self.assertRaises(r.RecoveryError):
                r.verify(self.bundle, sources)
            with self.assertRaises(r.RecoveryError):
                r.backup(self.live, sources, self.base / ("over-" + field),
                         apply=True, source_stopped=True)
            self.assertFalse((self.base / ("over-" + field)).exists())
        exact = dict(self.sources, **totals)
        document = copy.deepcopy(original)
        document["sources"] = exact
        self.rewrite_manifest(document)
        r.verify(self.bundle, exact)
        receipt = r.backup(self.live, exact, self.base / "exact", apply=True, source_stopped=True)
        self.assertEqual(receipt["payload_bytes"], totals["max_pack_bytes"])

    def test_reserved_source_changes_after_export_reject_capture(self):
        self.reserved_source()
        original = r._export_packages
        for change in ("body", "new-reserved", "new-normal"):
            self.reserved_source()
            def mutate(config, directory, sources, ledger):
                result = original(config, directory, sources, ledger)
                if change == "body":
                    self.source.files["tasks/a/body.bin"] = b"mutated"
                elif change == "new-reserved":
                    self.source.directories.add("tasks/a/tasks")
                    self.source.files["tasks/a/tasks/new.bin"] = b"new authority"
                else:
                    self.source.files["docs/new.bin"] = b"new authority"
                return result
            with self.subTest(change=change), patch.object(r, "_export_packages", side_effect=mutate):
                with self.assertRaisesRegex(r.RecoveryError, "changed during capture"):
                    self.capture()
            self.assertFalse(self.bundle.exists())

    def test_partial_supplement_import_failure_never_retries_or_activates(self):
        self.reserved_source()
        receipt = self.capture()
        paths = ["", *(item["path"] for item in self.manifest()["supplements"])]
        self.import_failure_path = "tasks/a/_system"
        with patch.object(r.OpenVikingStore, "initialize", side_effect=AssertionError("early activation")) as init:
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt)
            init.assert_not_called()
        imports = [path for action, path in self.package_calls if action == "import"]
        self.assertEqual(imports, paths[:paths.index(self.import_failure_path) + 1])
        self.assertEqual(json.loads((self.target / "restore-state.json").read_text())["state"], "FAILED")
        self.assertFalse((self.target / r._COORD / "binding.json").exists())
        self.assertIn("tasks/a/body.bin", self.destination.files)
        self.assertIn(self.import_failure_path, self.destination.directories)
        with self.assertRaises(r.RecoveryError):
            self.restore(receipt)
        self.assertEqual(imports, [path for action, path in self.package_calls if action == "import"])

    def test_existing_supplement_target_blocks_import_without_overwrite(self):
        self.reserved_source()
        receipt = self.capture()
        original = r._absent_remote
        first = self.manifest()["supplements"][0]["path"]
        def collide(client, uri=None):
            if uri == client.config.root_uri + "/" + first:
                self.destination.directories.add(first)
                self.destination.files[first + "/foreign"] = b"preserve"
            return original(client, uri)
        with patch.object(r, "_absent_remote", side_effect=collide), self.assertRaises(r.RecoveryError):
            self.restore(receipt)
        self.assertEqual([path for action, path in self.package_calls if action == "import"], [""])
        self.assertEqual(self.destination.files[first + "/foreign"], b"preserve")
        self.assertFalse((self.target / r._COORD / "binding.json").exists())

    def test_target_reserved_authority_readback_detects_unexported_change(self):
        self.reserved_source()
        receipt = self.capture()
        original = r._inventory
        def mutate(client, sources):
            if client.config.endpoint == self.sources["restore"]["endpoint"]:
                self.destination.directories.add("docs/tasks/_system")
                self.destination.files["docs/tasks/_system/new.bin"] = b"not in re-export"
            return original(client, sources)
        with patch.object(r, "_inventory", side_effect=mutate), self.assertRaises(r.RecoveryError):
            self.restore(receipt)
        self.assertFalse((self.target / r._COORD / "binding.json").exists())

    def test_supplement_readback_corruption_never_activates(self):
        self.reserved_source()
        receipt = self.capture()
        self.readback_corrupt_path = "tasks/a/_system/tasks/nested.bin"
        with patch.object(r.OpenVikingStore, "initialize", side_effect=AssertionError("early activation")) as init:
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt)
            init.assert_not_called()
        self.assertEqual(json.loads((self.target / "restore-state.json").read_text())["state"], "FAILED")
        self.assertFalse((self.target / r._COORD / "binding.json").exists())

    def test_already_listed_reserved_child_is_not_double_counted(self):
        self.source = Service({"tasks/body": b"authority"}, {""})
        original = PublicClient.ls
        def visible(client, uri, *, limit, offset):
            if uri == client.config.root_uri and offset == 0:
                return [client.stat(uri + "/tasks")]
            return original(client, uri, limit=limit, offset=offset)
        with patch.object(PublicClient, "ls", visible):
            ledger = r._inventory(PublicClient(self.bound.config, self.source),
                                  dict(self.sources, max_entries=3))
            self.assertEqual(set(ledger), {"", "tasks", "tasks/body"})
            self.capture()
        self.assertEqual([item["path"] for item in self.manifest()["supplements"]], ["tasks"])

    def test_omitted_source_body_and_changed_source_rejected(self):
        self.export_omit = "binary.bin"
        with self.assertRaisesRegex(r.RecoveryError, "omitted"):
            self.capture()
        self.assertFalse(self.bundle.exists())
        self.export_omit = None
        self.export_change = True
        with self.assertRaisesRegex(r.RecoveryError, "changed"):
            self.capture()
        self.assertFalse(self.bundle.exists())

    def test_pending_missing_binding_and_wrong_binding_rejected_before_export(self):
        self.bound._save("pending.json", {"state": "unknown"})
        with self.assertRaises(r.RecoveryError):
            self.capture()
        self.assertEqual(self.transfers, [])
        (self.live / r._COORD / "pending.json").unlink()
        self.bound._save("binding.json", {"state": "active", "identity": {"wrong": True}})
        with self.assertRaises(r.RecoveryError):
            self.capture()
        (self.live / r._COORD / "binding.json").unlink()
        with self.assertRaises(r.RecoveryError):
            self.capture()
        self.assertEqual(self.transfers, [])

    def test_stop_and_apply_required_and_coordination_equality(self):
        for options in ({}, {"apply": True}, {"source_stopped": True}):
            with self.assertRaises(r.RecoveryError):
                r.backup(self.live, self.sources, self.bundle, **options)
        other = self.base / "other-live"
        other.mkdir(mode=0o700)
        with self.assertRaises(r.RecoveryError):
            r.backup(other, self.sources, self.bundle, apply=True, source_stopped=True)
        self.assertEqual(self.transfers, [])

    def test_offline_verify_and_restore_after_source_loss(self):
        receipt = self.capture()
        shutil.rmtree(self.live)
        (self.base / "source-key").unlink()
        self.source.exists = False
        self.source.calls.clear()
        (self.base / "target-key").unlink()
        with patch.object(r, "OpenVikingClient", side_effect=AssertionError("network")), \
                patch.object(r, "_config", side_effect=AssertionError("credential")):
            r.verify(self.bundle, self.sources, expected_manifest_sha256=receipt["manifest_sha256"])
        self.private("target-key", self.target_key.encode())
        result = self.restore(receipt)
        self.assertEqual(self.source.calls, [])
        self.assertEqual(result["restore"], "readback-verified")
        binding = json.loads((self.target / r._COORD / "binding.json").read_text())
        self.assertEqual(binding["state"], "active")
        self.assertEqual(binding["identity"]["root_uri"], self.sources["restore"]["root_uri"])
        self.assertEqual(json.loads((self.target / "restore-state.json").read_text())["state"], "SUCCEEDED")
        self.assertTrue((self.target / "recovery-evidence.json").exists())
        self.assertEqual(self.destination.files, self.captured_files)
        self.assertIn("empty", self.destination.directories)

    def test_import_failure_retains_durable_failed_unactivated_target(self):
        receipt = self.capture()
        self.import_failure = True
        with self.assertRaises(r.RecoveryError) as caught:
            self.restore(receipt)
        self.assertNotIn(self.target_key, str(caught.exception))
        self.assertNotIn(str(self.live), str(caught.exception))
        self.assertTrue(self.destination.exists)
        self.assertEqual(self.transfers.count("import"), 1)
        self.assertFalse((self.target / r._COORD / "binding.json").exists())
        self.assertEqual(json.loads((self.target / "restore-state.json").read_text())["state"], "FAILED")
        with self.assertRaises(r.RecoveryError):
            self.restore(receipt)
        self.assertEqual(self.transfers.count("import"), 1)

    def test_readback_mismatch_never_initializes_target(self):
        receipt = self.capture()
        self.readback_corrupt = True
        with patch.object(r.OpenVikingStore, "initialize", side_effect=AssertionError("early activation")) as init:
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt)
            init.assert_not_called()
        self.assertFalse((self.target / r._COORD).exists())
        self.assertTrue(self.destination.exists)

    def test_public_readback_detects_pack_omitted_target_authority(self):
        receipt = self.capture()
        original = r._inventory

        def inventory(client, sources):
            if client.config.endpoint == self.sources["restore"]["endpoint"]:
                self.destination.files["extra.bin"] = b"unpacked-but-not-exported"
            return original(client, sources)

        with patch.object(r, "_inventory", side_effect=inventory):
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt)
        self.assertFalse((self.target / r._COORD / "binding.json").exists())

    def test_corruption_anchor_wrong_sources_and_extra_shell_members(self):
        receipt = self.capture()
        with self.assertRaises(r.RecoveryError):
            r.verify(self.bundle, self.sources, expected_manifest_sha256="0" * 64)
        wrong = copy.deepcopy(self.sources)
        wrong["code_version"] = "another-source-declaration"
        with self.assertRaises(r.RecoveryError):
            r.verify(self.bundle, wrong)
        extra = self.bundle / "extra"
        extra.write_bytes(b"unexpected")
        with self.assertRaises(r.RecoveryError):
            r.verify(self.bundle, self.sources)
        extra.unlink()
        path = self.bundle / "content.ovpack"
        raw = path.read_bytes()
        path.write_bytes(raw[:-10])
        with self.assertRaises(r.RecoveryError):
            r.verify(self.bundle, self.sources, expected_manifest_sha256=receipt["manifest_sha256"])
        with self.assertRaises(r.RecoveryError):
            self.restore(receipt)
        self.assertFalse(self.target.exists())
        self.assertNotIn("upload", self.transfers)

    def test_local_nonempty_empty_existing_overlap_and_remote_exists_rejected(self):
        receipt = self.capture()
        self.target.mkdir(mode=0o700)
        with self.assertRaises(r.RecoveryError):
            self.restore(receipt)
        (self.target / "existing").write_bytes(b"preserve")
        with self.assertRaises(r.RecoveryError):
            self.restore(receipt)
        self.assertEqual((self.target / "existing").read_bytes(), b"preserve")
        shutil.rmtree(self.target)
        for target in (self.bundle / "nested", self.live / "nested", self.base,
                       self.base / "source-key", self.live / r._COORD / "nested"):
            with self.subTest(target=target.name), self.assertRaises(r.RecoveryError):
                r.restore(self.bundle, self.sources, target, apply=True,
                          expected_manifest_sha256=receipt["manifest_sha256"])
        self.destination.exists = True
        with self.assertRaisesRegex(r.RecoveryError, "remote root"):
            self.restore(receipt)
        self.assertFalse(self.target.exists())
        self.assertNotIn("upload", self.transfers)

    def test_backup_overlap_no_clobber_and_private_parent(self):
        for target in (self.live / "bundle", self.base / "source-key", self.base):
            with self.assertRaises(r.RecoveryError):
                r.backup(self.live, self.sources, target, apply=True, source_stopped=True)
        self.bundle.mkdir(mode=0o700)
        with self.assertRaises(r.RecoveryError):
            self.capture()
        self.bundle.rmdir()
        public = self.base / "public"
        public.mkdir(mode=0o755)
        with self.assertRaises(r.RecoveryError):
            r.backup(self.live, self.sources, public / "bundle", apply=True, source_stopped=True)
        self.assertEqual(self.transfers, [])

    def test_atomic_publication_does_not_replace_a_competing_empty_directory(self):
        publish = r.owned._publish_directory

        def competitor(staging, target):
            target.mkdir(mode=0o700)
            return publish(staging, target)

        with patch.object(r.owned, "_publish_directory", side_effect=competitor):
            with self.assertRaises(r.RecoveryError):
                self.capture()
        self.assertTrue(self.bundle.is_dir())
        self.assertEqual(list(self.bundle.iterdir()), [])

    def test_failed_final_state_write_quarantines_new_binding(self):
        receipt = self.capture()
        write = r._write

        def fail_success(path, document, **kwargs):
            if document.get("state") == "SUCCEEDED":
                raise OSError("synthetic durability failure")
            return write(path, document, **kwargs)

        with patch.object(r, "_write", side_effect=fail_success):
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt)
        binding = json.loads((self.target / r._COORD / "binding.json").read_text())
        self.assertEqual(binding["state"], "recovery-failed")
        self.assertEqual(json.loads((self.target / "restore-state.json").read_text())["state"], "FAILED")

    def test_isolation_endpoint_canonical_alias_and_leaf_rules(self):
        for endpoint in (self.sources["source"]["endpoint"], "http://localhost:1933",
                         "http://[::1]:1933", "HTTP://127.0.0.1:1934", "http://127.0.0.1:1934/"):
            sources = copy.deepcopy(self.sources)
            sources["restore"]["endpoint"] = endpoint
            with self.subTest(endpoint=endpoint), self.assertRaises(r.RecoveryError):
                r.validate_sources(sources)
        for root in ("viking://resources/different", "viking://resources/oc/child", "viking://resources"):
            sources = copy.deepcopy(self.sources)
            sources["restore"]["root_uri"] = root
            with self.assertRaises(r.RecoveryError):
                r.validate_sources(sources)
        # Different isolated instance with the SAME leaf is valid, including
        # an identical URI: endpoint, not URI alone, defines remote authority.
        sources = copy.deepcopy(self.sources)
        sources["restore"]["root_uri"] = sources["source"]["root_uri"]
        self.assertEqual(r.validate_sources(sources), sources)

    def test_loader_is_shape_only_frozen_private_nofollow(self):
        declaration = self.private("sources.json", r._encode(self.sources))
        shutil.rmtree(self.live)
        (self.base / "source-key").unlink()
        (self.base / "target-key").unlink()
        with patch.object(r, "_config", side_effect=AssertionError("key")), \
                patch.object(r, "OpenVikingClient", side_effect=AssertionError("network")), \
                patch.object(r, "PackClient", side_effect=AssertionError("network")):
            loaded = r.load_sources(declaration)
        self.assertEqual(loaded, self.sources)
        loaded["source"]["endpoint"] = "modified"
        self.assertNotEqual(loaded, self.sources)
        linked = self.base / "linked-sources.json"
        linked.symlink_to(declaration)
        with self.assertRaises(r.RecoveryError):
            r.load_sources(linked)
        linked.unlink()
        os.link(declaration, linked)
        with self.assertRaises(r.RecoveryError):
            r.load_sources(declaration)
        linked.unlink()
        declaration.chmod(0o644)
        with self.assertRaises(r.RecoveryError):
            r.load_sources(declaration)
        declaration.chmod(0o600)
        directory = self.base / "alias"
        directory.symlink_to(self.base, target_is_directory=True)
        with self.assertRaises(r.RecoveryError):
            r.load_sources(directory / declaration.name)
        declaration.write_bytes(b'{"schema":"one","schema":"two"}')
        with self.assertRaises(r.RecoveryError):
            r.load_sources(declaration)

    def test_credentials_only_needed_role_and_reject_unsafe_file(self):
        receipt = self.capture()
        target_key = self.base / "target-key"
        target_key.chmod(0o644)
        r.verify(self.bundle, self.sources, expected_manifest_sha256=receipt["manifest_sha256"])
        with self.assertRaises(r.RecoveryError):
            self.restore(receipt)
        self.assertFalse(self.target.exists())
        target_key.chmod(0o600)
        alias = self.base / "key-link"
        os.link(target_key, alias)
        with self.assertRaises(r.RecoveryError):
            self.restore(receipt)
        alias.unlink()
        target_key.unlink()
        target_key.symlink_to(self.base / "source-key")
        with self.assertRaises(r.RecoveryError):
            self.restore(receipt)

    def test_paginated_inventory_and_capacity_bounds(self):
        self.source = Service({f"file-{i:04}.bin": bytes([i % 256]) for i in range(1002)}, {"", "empty"})
        # Existing bound client captures the old service; new backup clients
        # resolve the current one, while the same real coordination lock remains.
        receipt = self.capture()
        self.assertGreater(receipt["payload_bytes"], 0)
        self.assertTrue(any(call[0] == "ls" and call[3] == 1000 for call in self.source.calls))
        smaller = copy.deepcopy(self.sources)
        smaller["max_entries"] = 10
        with self.assertRaises(r.RecoveryError):
            r.backup(self.live, smaller, self.base / "too-many", apply=True, source_stopped=True)
        smaller = copy.deepcopy(self.sources)
        smaller["max_unpacked_bytes"] = 1
        with self.assertRaises(r.RecoveryError):
            r.backup(self.live, smaller, self.base / "too-large", apply=True, source_stopped=True)
        self.source.files = {"large.bin": b"x" * (r.MAX_FILE_BYTES + 1)}
        with self.assertRaises(r.RecoveryError):
            r.backup(self.live, self.sources, self.base / "body-large", apply=True, source_stopped=True)

    def test_hidden_relations_metadata_and_listing_corruption_fail_closed(self):
        for hidden in (".relations.json", ".oc-meta/.relations.json",
                       ".overview.md.backup", ".unknown"):
            self.source.files[hidden] = b"never silently omit"
            if "/" in hidden:
                self.source.directories.add(".oc-meta")
            with self.subTest(hidden=hidden), self.assertRaises(r.RecoveryError):
                self.capture()
            del self.source.files[hidden]
        self.assertFalse(self.bundle.exists())
        mutations = [lambda rows: rows + rows[:1],
                     lambda rows: [dict(rows[0], uri="viking://resources/foreign")] + rows[1:],
                     lambda rows: [dict(rows[0], name="../escape")] + rows[1:],
                     lambda rows: [dict(rows[0], isDir="false")] + rows[1:]]
        for mutation in mutations:
            self.source.list_mutator = mutation
            with self.assertRaises(r.RecoveryError):
                self.capture()
        self.assertEqual(self.transfers, [])

    def test_absolute_owner_metadata_not_rewritten(self):
        self.source.files[".oc-meta/meta.json"] = b'{"root":"viking://resources/oc"}'
        self.source.directories.add(".oc-meta")
        receipt = self.capture()
        r.restore(self.bundle, self.sources, self.target, apply=True,
                  expected_manifest_sha256=receipt["manifest_sha256"])
        self.assertEqual(self.destination.files[".oc-meta/meta.json"],
                         self.source.files[".oc-meta/meta.json"])

    def test_restore_needs_apply_and_trusted_anchor(self):
        receipt = self.capture()
        with self.assertRaises(r.RecoveryError):
            r.restore(self.bundle, self.sources, self.target, apply=True)
        with self.assertRaises(r.RecoveryError):
            r.restore(self.bundle, self.sources, self.target,
                      expected_manifest_sha256=receipt["manifest_sha256"])
        self.assertFalse(self.target.exists())

    def test_root_lost_after_readback_is_not_recreated_or_activated(self):
        receipt = self.capture()
        initialize = r.OpenVikingStore.initialize

        def lose_root(store):
            self.destination.exists = False
            return initialize(store)

        with patch.object(r.OpenVikingStore, "initialize", lose_root):
            with self.assertRaises(r.RecoveryError):
                self.restore(receipt)
        self.assertFalse(self.destination.exists)
        self.assertFalse((self.target / r._COORD / "binding.json").exists())
        self.assertEqual(json.loads((self.target / "restore-state.json").read_text())["state"], "FAILED")

    def test_cli_import_failure_redacts_upstream_secret_and_source_path(self):
        receipt = self.capture()
        declaration = self.private("sources.json", r._encode(self.sources))
        self.import_failure = True
        output = io.StringIO()
        with redirect_stdout(output):
            code = r.main(["restore", "--root", str(self.bundle), "--sources", str(declaration),
                           "--target", str(self.target), "--apply",
                           "--expected-manifest-sha256", receipt["manifest_sha256"]])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output.getvalue())["status"], "rejected")
        for value in (self.source_key, self.target_key, str(self.live), "upstream body"):
            self.assertNotIn(value, output.getvalue())
        self.assertFalse((self.target / r._COORD / "binding.json").exists())

    def test_cli_destination_approval_static_rejection_and_success(self):
        receipt = self.capture()
        destination = self.alternate_destination()
        declaration = self.private("sources.json", r._encode(self.sources))
        destination_file = self.private("destination.json", r._encode(destination))
        challenge = r.destination_challenge(self.sources, receipt["manifest_sha256"], destination)
        args = ["restore", "--root", str(self.bundle), "--sources", str(declaration),
                "--target", str(self.target), "--apply",
                "--expected-manifest-sha256", receipt["manifest_sha256"],
                "--restore-destination", str(destination_file)]
        expected = {"ok": False, "action": "restore", "manifest_sha256": None,
                    "payload_bytes": 0, "backup_id": None, "status": "rejected",
                    "scope": "configured-resources-subtree-authority-only", "production_gate": "blocked",
                    "required_destination_approval_sha256": challenge}
        with patch.object(r, "_config") as config, patch.object(r, "OpenVikingClient") as client:
            for approval in ([], ["--approve-destination", "0" * 64],
                             ["--approve-destination", self.source_key]):
                output = io.StringIO()
                with self.subTest(approval=approval), redirect_stdout(output):
                    self.assertEqual(r.main(args + approval), 1)
                self.assertEqual(json.loads(output.getvalue()), expected)
                for secret in (self.source_key, self.target_key, str(self.base),
                               destination["endpoint"], destination["root_uri"], destination["api_key_file"]):
                    self.assertNotIn(secret, output.getvalue())
            config.assert_not_called()
            client.assert_not_called()
        self.private("disaster-key", b"synthetic-new-key")
        self.destination_declaration = destination
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(r.main(args + ["--approve-destination", challenge]), 0)
        self.assertEqual(json.loads(output.getvalue())["restore"], "readback-verified")
        self.assertNotIn(str(self.base), output.getvalue())

    def test_cli_destination_flags_are_restore_only_and_must_be_paired(self):
        destination = self.alternate_destination()
        declaration = self.private("sources.json", r._encode(self.sources))
        destination_file = self.private("destination.json", r._encode(destination))
        extras = (["--restore-destination", str(destination_file)],
                  ["--approve-destination", "a" * 64],
                  ["--restore-destination", str(destination_file), "--approve-destination", "a" * 64])
        with patch.object(r, "load_sources") as load, patch.object(r, "load_destination") as load_dest, \
                patch.object(r, "backup") as backup, patch.object(r, "verify") as verify, \
                patch.object(r, "restore") as restore:
            for action in ("backup", "verify"):
                for extra in extras:
                    output = io.StringIO()
                    with self.subTest(action=action, extra=extra), redirect_stdout(output):
                        self.assertEqual(r.main([action, "--root", str(self.live),
                                                "--sources", str(declaration), *extra]), 1)
                    result = json.loads(output.getvalue())
                    self.assertEqual(result["status"], "rejected")
                    self.assertNotIn("required_destination_approval_sha256", result)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(r.main(["restore", "--root", str(self.bundle),
                                        "--sources", str(declaration), "--target", str(self.target),
                                        "--apply", "--approve-destination", "a" * 64]), 1)
            for mock in (load, load_dest, backup, verify, restore):
                mock.assert_not_called()

    def test_cli_verify_offline_and_error_stdout_never_contains_sensitive_input(self):
        receipt = self.capture()
        declaration = self.private("sources.json", r._encode(self.sources))
        shutil.rmtree(self.live)
        (self.base / "source-key").unlink()
        (self.base / "target-key").unlink()
        args = ["verify", "--root", str(self.bundle), "--sources", str(declaration),
                "--expected-manifest-sha256", receipt["manifest_sha256"]]
        output = io.StringIO()
        with redirect_stdout(output), patch.object(r, "_config", side_effect=AssertionError("key")):
            self.assertEqual(r.main(args), 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["ok"], True)
        self.assertEqual(result["action"], "verify")
        for bad_args in (args + ["--unknown", self.source_key],
                         ["verify", "--root", self.target_key, "--sources", str(self.live)]):
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(r.main(bad_args), 1)
            self.assertFalse(json.loads(output.getvalue())["ok"])
            for sensitive in (self.source_key, self.target_key, str(self.live), str(declaration)):
                self.assertNotIn(sensitive, output.getvalue())


if __name__ == "__main__":
    unittest.main()