"""Public PackClient/validate_pack contracts; fake sockets, no external services.

Run with unittest on POSIX (the recovery runtime). Native Windows intentionally
fails closed for secure file acquisition. These tests do not claim live OV parity.
"""

import hashlib
import io
import json
import os
from pathlib import Path
import stat
import struct
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

from . import pack
from .config import OpenVikingConfig
from .errors import (FileTooLarge, OpenVikingHTTPError, OpenVikingProtocolError,
                     OpenVikingTransportError)
from .pack import PackClient, PackValidationError, validate_pack

ROOT = "viking://resources/oc"
UPLOAD = "upload_" + "a" * 32 + ".ovpack"
SECRET = "never-print-this-api-key"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def response(body, *, status=200, headers=None):
    values = {"Content-Type": "application/json", "Content-Length": str(len(body))}
    values.update(headers or {})
    head = f"HTTP/1.1 {status} Test\r\n" + "".join(
        f"{name}: {value}\r\n" for name, value in values.items() if value is not None)
    return head.encode("ascii") + b"\r\n" + body


def ok(result):
    return response(encode({"status": "ok", "result": result}))


def fixture(*, files=None, directories=None, records=None, mutate_manifest=None,
            mutate_members=None, compression=zipfile.ZIP_DEFLATED):
    files = files if files is not None else {
        "binary.bin": bytes(range(256)), "资料.txt": "原始正文".encode(),
        ".abstract.md": b"derived", ".overview.md.backup": b"not generated",
        ".oc-meta/trash/deleted.bin": b"\x00\xff\r\n",
        ".oc-meta/.state": b'{"arbitrary":"metadata"}',
        ".oc-meta/.abstract.md": b"provider-generated metadata directory summary",
    }
    directories = set(directories or {"empty"}) | {""}
    for name in files:
        parent = name.rpartition("/")[0]
        while parent:
            directories.add(parent)
            parent = parent.rpartition("/")[0]
    entries = [{"path": name, "kind": "directory"} for name in sorted(directories)]
    entries += [{"path": name, "kind": "file", "size": len(data), "sha256": sha(data)}
                for name, data in sorted(files.items())]
    checksums = [{"path": name, "size": len(data), "sha256": sha(data)}
                 for name, data in sorted(files.items())]
    records = records if records is not None else [
        {"record_id": "r000001", "path": "", "kind": "directory", "level": 0,
         "text": "root abstract", "scalars": {"context_type": "resource", "level": 0}},
    ]
    records_raw = b"".join(encode(record) + b"\n" for record in records)
    manifest = {"kind": "openviking.ovpack", "format_version": 3,
                "root": {"name": "oc", "uri": ROOT, "scope": "resources"},
                "entries": entries, "content_sha256": sha(encode(checksums)),
                "index": {"records": {"path": "_ovpack/index_records.jsonl",
                                      "count": len(records), "sha256": sha(records_raw)}}}
    if mutate_manifest:
        mutate_manifest(manifest)
    members = [("oc/", b""), ("oc/_ovpack/", b"")]
    members += [("oc/files/" + (name + "/" if name else ""), b"") for name in sorted(directories)]
    members += [("oc/files/" + name, data) for name, data in files.items()]
    members += [("oc/_ovpack/index_records.jsonl", records_raw),
                ("oc/_ovpack/manifest.json", encode(manifest))]
    if mutate_members:
        mutate_members(members)
    output = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(output, "w", compression=compression) as archive:
            for name, data in members:
                archive.writestr(name, data)
    return output.getvalue()


class FakeSocket:
    """Uses real HTTPResponse framing/parser over a deliberately tiny recv stream."""
    def __init__(self, raw, *, step=None, fragment=997):
        self.input = io.BytesIO(raw)
        self.output = bytearray()
        self.sends, self.receives, self.timeouts = [], [], []
        self.closed = False
        self.step, self.fragment = step, fragment

    def settimeout(self, timeout):
        self.timeouts.append(timeout)

    def setsockopt(self, *args):
        # HTTPConnection.connect enables TCP_NODELAY on its owned socket.
        pass

    def connect(self, address):
        self.address = address

    def sendall(self, data):
        self.sends.append(len(data))
        self.output.extend(data)
        if self.step:
            self.step()

    def recv_into(self, buffer):
        self.receives.append(len(buffer))
        if self.step:
            self.step()
        data = self.input.read(min(len(buffer), self.fragment))
        buffer[:len(data)] = data
        return len(data)

    def close(self):
        self.closed = True


class PackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = OpenVikingConfig("http://127.0.0.1:1933", SECRET, ROOT,
                                       self.root / "coordination", timeout=5)
        self.client = PackClient(self.config)

    def private(self, name, data):
        path = self.root / name
        with path.open("xb") as stream:
            stream.write(data)
        path.chmod(0o600)
        return path

    def validate(self, data, **overrides):
        path = self.root / "candidate.ovpack"
        path.unlink(missing_ok=True)
        self.private(path.name, data)
        options = {"expected_root": ROOT, "max_bytes": len(data),
                   "max_entries": 100, "max_unpacked_bytes": 4 * 1024 * 1024}
        options.update(overrides)
        return validate_pack(path, **options)

    def reject(self, data, **overrides):
        with self.assertRaises((PackValidationError, FileTooLarge)):
            self.validate(data, **overrides)

    def test_cold_constructor(self):
        with patch.object(pack.socket, "socket", side_effect=AssertionError("network")), \
                patch.object(pack.os, "open", side_effect=AssertionError("filesystem")):
            PackClient(self.config)

    def test_valid_binary_empty_directories_and_metadata(self):
        data = fixture()
        report = self.validate(data)
        self.assertEqual(report["format_version"], 3)
        self.assertEqual(report["root_uri"], ROOT)
        self.assertEqual(report["sha256"], sha(data))
        self.assertEqual(report["pack_bytes"], len(data))
        self.assertEqual(report["files"], 7)
        self.assertEqual(report["directories"], 4)
        inventory = report["content_inventory"]
        self.assertEqual(inventory["empty"], {"kind": "directory"})
        self.assertEqual(inventory["binary.bin"]["sha256"], sha(bytes(range(256))))
        self.assertNotIn(".abstract.md", inventory)
        self.assertIn(".overview.md.backup", inventory)
        self.assertNotIn(".oc-meta/.abstract.md", inventory)
        self.assertIn(".oc-meta/.state", inventory)
        self.assertIn(".oc-meta/trash/deleted.bin", inventory)
        self.assertEqual(list(inventory), sorted(inventory))
        self.assertEqual(report["payload_counts"]["bytes"], report["bytes"])

    def test_empty_content_hash_and_stored_zip(self):
        data = fixture(files={}, records=[], compression=zipfile.ZIP_STORED,
                       mutate_manifest=lambda m: m.update(
                           content_sha256="4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945"))
        self.assertEqual(self.validate(data)["files"], 0)

    def test_nonempty_content_hash_wire_algorithm(self):
        # Independent literal UTF-8 vector: key ordering, lowercase hex and no LF.
        canonical = ('[{"path":"é","sha256":"'
                     'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'
                     '","size":0}]').encode("utf-8")
        data = fixture(files={"é": b""}, records=[],
                       mutate_manifest=lambda m: m.update(content_sha256=sha(canonical)))
        self.assertEqual(self.validate(data)["files"], 1)

    def test_bad_paths_and_extra_members(self):
        for name in ("../escape", "/absolute", "C:/drive", "oc/files/../escape",
                     "oc/files/a\\b", "oc/files/a//b", "other/files/no", "oc/files/%2e%2e/x",
                     "oc/_ovpack/extra", "oc/files/extra", "oc/files/extra/", "oc/_ovpack/extra/"):
            with self.subTest(name=name):
                self.reject(fixture(mutate_members=lambda ms: ms.append((name, b""))))

    def test_duplicates_missing_and_tampered_members(self):
        mutations = [
            lambda ms: ms.append(("oc/files/binary.bin", b"duplicate")),
            lambda ms: ms.append(("oc/files/empty/", b"")),
            lambda ms: ms.append(("oc/_ovpack/manifest.json", b"{}")),
            lambda ms: ms.__setitem__(slice(None), [m for m in ms if m[0] != "oc/files/binary.bin"]),
            lambda ms: ms.__setitem__(slice(None), [m for m in ms if m[0] != "oc/files/empty/"]),
            lambda ms: ms.__setitem__(slice(None), [m for m in ms if m[0] != "oc/files/.oc-meta/.state"]),
            lambda ms: ms.__setitem__(slice(None), [(n, b"tampered" if n == "oc/files/binary.bin" else d)
                                                  for n, d in ms]),
        ]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                self.reject(fixture(mutate_members=mutate))

    def test_manifest_metadata_failures(self):
        mutations = [
            lambda m: m.update(format_version=2), lambda m: m.update(format_version=True),
            lambda m: m.update(content_sha256="0" * 64),
            lambda m: m["root"].update(scope="user"),
            lambda m: m["root"].update(uri="viking://resources/else/oc"),
            lambda m: m["root"].update(name="else"),
            lambda m: m["root"].update(package_type="backup"),
            lambda m: m["entries"].append(dict(m["entries"][0])),
            lambda m: m["entries"][-1].update(size=True),
            lambda m: m["entries"][-1].update(sha256="bad"),
            lambda m: m["index"]["records"].update(count=99),
            lambda m: m["index"]["records"].update(sha256="0" * 64),
            lambda m: m["index"]["records"].update(path="../index"),
            lambda m: m["index"].update(dense={}),
        ]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                self.reject(fixture(mutate_manifest=mutate))

    def test_index_record_validation(self):
        base = {"record_id": "r000001", "path": "", "kind": "directory", "level": 0}
        for changed in ({"path": "absent"}, {"kind": "file"}, {"level": True},
                        {"scalars": []}, {"scalars": {"account_id": "foreign"}},
                        {"text": 42}, {"vector": {"dense": {"offset": 0, "dimensions": 2}}}):
            with self.subTest(changed=changed):
                self.reject(fixture(records=[dict(base, **changed)]))
        self.reject(fixture(records=[base, base]))

    def test_duplicate_json_keys_rejected(self):
        def mutate(ms):
            name, value = ms[-1]
            ms[-1] = (name, value.replace(b'"format_version":3', b'"format_version":3,"format_version":3'))
        self.reject(fixture(mutate_members=mutate))

    def test_links_devices_and_nonempty_directories(self):
        for mode in (stat.S_IFLNK, stat.S_IFIFO, stat.S_IFCHR, stat.S_IFBLK, stat.S_IFSOCK):
            info = zipfile.ZipInfo("oc/files/link")
            info.create_system = 3
            info.external_attr = (mode | 0o600) << 16
            self.reject(fixture(mutate_members=lambda ms: ms.append((info, b"target"))))
        self.reject(fixture(mutate_members=lambda ms: ms.append(("oc/files/bad/", b"payload"))))

    def test_bounds_zip_bombs_and_archive_framing(self):
        data = fixture()
        self.reject(data, max_bytes=len(data) - 1)
        self.reject(data, max_entries=3)
        self.reject(data, max_unpacked_bytes=100)
        self.reject(data[:-1])
        self.reject(data + b"trailing")
        self.reject(b"prefix" + data)
        compressible = fixture(files={"zero-filled": b"\x00" * (2 * 1024 * 1024)})
        self.reject(compressible, max_unpacked_bytes=1024 * 1024)
        self.assertEqual(self.validate(compressible)["bytes"], 2 * 1024 * 1024)
        encrypted = bytearray(data)
        struct.pack_into("<H", encrypted, 6, 1)
        self.reject(bytes(encrypted))
        for invalid in (0, -1, True, 1.5, 2**64):
            with self.assertRaises(ValueError):
                self.validate(data, max_entries=invalid)

    def test_export_wire_streaming_and_receipt(self):
        data = fixture(files={"large.bin": bytes(range(256)) * 2000},
                       compression=zipfile.ZIP_STORED)
        sock = FakeSocket(response(data, headers={"Content-Type": "application/zip"}))
        destination = self.root / "export.ovpack"
        with patch.object(pack.socket, "socket", return_value=sock), \
                patch.object(pack.socket, "getaddrinfo", side_effect=AssertionError("DNS")):
            report = self.client.export_pack(destination, max_bytes=len(data))
        self.assertEqual(destination.read_bytes(), data)
        self.assertEqual(report, {"bytes": len(data), "sha256": sha(data)})
        self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o600)
        self.assertTrue(sock.closed)
        self.assertGreater(len(sock.receives), 10)
        self.assertLessEqual(max(sock.receives), pack._CHUNK)
        head, body = bytes(sock.output).split(b"\r\n\r\n", 1)
        self.assertIn(b"POST /api/v1/pack/export HTTP/1.1", head)
        self.assertIn(b"Accept-Encoding: identity", head)
        self.assertEqual(json.loads(body), {"uri": ROOT, "include_vectors": False})

    def test_upload_streams_multipart_with_exact_content_length(self):
        data = bytes(range(256)) * 2000
        source = self.private("source.ovpack", data)
        sock = FakeSocket(ok({"temp_file_id": UPLOAD}))
        with patch.object(pack.socket, "socket", return_value=sock):
            self.assertEqual(self.client.temp_upload(source, max_bytes=len(data)), UPLOAD)
        head, body = bytes(sock.output).split(b"\r\n\r\n", 1)
        self.assertIn(b"POST /api/v1/resources/temp_upload HTTP/1.1", head)
        length = next(line.split(b": ", 1)[1] for line in head.split(b"\r\n")
                      if line.startswith(b"Content-Length:"))
        self.assertEqual(int(length), len(body))
        self.assertIn(b'name="file"; filename="content.ovpack"', body)
        self.assertIn(data, body)
        self.assertNotIn(b"Transfer-Encoding", head)
        self.assertGreater(len(sock.sends), 5)
        self.assertLessEqual(max(sock.sends), pack._CHUNK)
        self.assertTrue(sock.closed)
        self.assertEqual(source.read_bytes(), data)

    def test_import_wire_and_uri_identity(self):
        sock = FakeSocket(ok({"uri": ROOT}))
        with patch.object(pack.socket, "socket", return_value=sock):
            self.assertEqual(self.client.import_pack(UPLOAD), {"uri": ROOT})
        head, body = bytes(sock.output).split(b"\r\n\r\n", 1)
        self.assertIn(b"POST /api/v1/pack/import HTTP/1.1", head)
        self.assertEqual(json.loads(body), {"temp_file_id": UPLOAD, "parent": "viking://resources",
                                           "on_conflict": "fail", "vector_mode": "recompute"})
        sock = FakeSocket(ok({"uri": ROOT + "/wrong"}))
        with patch.object(pack.socket, "socket", return_value=sock), self.assertRaises(OpenVikingProtocolError):
            self.client.import_pack(UPLOAD)
        self.assertTrue(sock.closed)

    def test_temp_upload_id_validation(self):
        path = self.private("source.ovpack", b"pack")
        for value in ("../escape", "/tmp/pack", "upload_x.ovpack", "bad\r\n" + SECRET, 1, None):
            sock = FakeSocket(ok({"temp_file_id": value}))
            with self.subTest(value=type(value)), patch.object(pack.socket, "socket", return_value=sock):
                with self.assertRaises(OpenVikingProtocolError) as caught:
                    self.client.temp_upload(path, max_bytes=4)
                self.assertNotIn(SECRET, str(caught.exception))
                self.assertTrue(sock.closed)
            with patch.object(pack.socket, "socket", side_effect=AssertionError("network")), \
                    self.assertRaises(OpenVikingProtocolError):
                self.client.import_pack(value)
        shared = "shared_2026091812-" + "a" * 32
        sock = FakeSocket(ok({"temp_file_id": shared}))
        with patch.object(pack.socket, "socket", return_value=sock):
            self.assertEqual(self.client.temp_upload(path, max_bytes=4), shared)

    def test_http_failure_secrecy_no_redirect_and_cleanup(self):
        for status in (301, 302, 307, 308, 401, 409, 500):
            sock = FakeSocket(response(SECRET.encode() * 10000, status=status,
                                       headers={"Location": "https://evil.invalid/" + SECRET}))
            destination = self.root / f"failed-{status}.ovpack"
            with patch.object(pack.socket, "socket", return_value=sock) as factory:
                with self.assertRaises(OpenVikingHTTPError) as caught:
                    self.client.export_pack(destination, max_bytes=100)
            self.assertNotIn(SECRET, str(caught.exception))
            self.assertEqual(caught.exception.status, status)
            self.assertEqual(factory.call_count, 1)
            self.assertLess(sock.input.tell(), 10000)  # no error-body drain
            self.assertTrue(sock.closed)
            self.assertFalse(destination.exists())

    def test_encoding_truncation_oversize_and_error_envelopes(self):
        archive = fixture()
        raw_responses = [
            response(archive, headers={"Content-Type": "application/zip", "Content-Encoding": "gzip"}),
            response(archive[:-5], headers={"Content-Type": "application/zip", "Content-Length": str(len(archive))}),
            response(archive, headers={"Content-Type": "application/zip", "Content-Length": "999999999"}),
            response(archive, headers={"Content-Type": "application/zip", "Content-Length": "-1"}),
            response(archive, headers={"Content-Type": "application/zip", "Content-Length": None}),
            response(archive, headers={"Content-Type": "application/zip", "Transfer-Encoding": "gzip"}),
            response(b'{"status":"error"}', headers={"Content-Type": "application/zip"}),
            response(SECRET.encode()),
        ]
        for i, raw in enumerate(raw_responses):
            destination = self.root / f"bad-{i}.ovpack"
            sock = FakeSocket(raw)
            with self.subTest(i=i), patch.object(pack.socket, "socket", return_value=sock):
                with self.assertRaises((OpenVikingProtocolError, FileTooLarge, OpenVikingTransportError)) as caught:
                    self.client.export_pack(destination, max_bytes=len(archive))
                self.assertNotIn(SECRET, str(caught.exception))
            self.assertTrue(sock.closed)
            self.assertFalse(destination.exists())
        for raw in (response(encode({"status": "error", "error": SECRET})),
                    response(b"x" * (pack._REPLY + 1)),
                    response(encode({"status": "ok", "result": []})),
                    response(b"{broken"),
                    response(b'{"status":"ok","result":{}}', headers={"Content-Length": "100"})):
            sock = FakeSocket(raw)
            with patch.object(pack.socket, "socket", return_value=sock):
                with self.assertRaises((OpenVikingProtocolError, FileTooLarge, OpenVikingTransportError)) as caught:
                    self.client.import_pack(UPLOAD)
                self.assertNotIn(SECRET, str(caught.exception))
            self.assertTrue(sock.closed)

    def test_chunked_metadata_bounded_and_duplicate_framing_rejected(self):
        data = encode({"status": "ok", "result": {"uri": ROOT}})
        chunked = f"{len(data):x}\r\n".encode() + data + b"\r\n0\r\n\r\n"
        sock = FakeSocket(response(chunked, headers={"Content-Length": None, "Transfer-Encoding": "chunked"}))
        with patch.object(pack.socket, "socket", return_value=sock):
            self.assertEqual(self.client.import_pack(UPLOAD), {"uri": ROOT})
        oversized = b"x" * (pack._REPLY + 1)
        body = f"{len(oversized):x}\r\n".encode() + oversized + b"\r\n0\r\n\r\n"
        sock = FakeSocket(response(body, headers={"Content-Length": None, "Transfer-Encoding": "chunked"}))
        with patch.object(pack.socket, "socket", return_value=sock), self.assertRaises(FileTooLarge):
            self.client.import_pack(UPLOAD)
        raw = response(data).replace(b"Content-Length:", b"Content-Length: 1\r\nContent-Length:")
        sock = FakeSocket(raw)
        with patch.object(pack.socket, "socket", return_value=sock), self.assertRaises(OpenVikingProtocolError):
            self.client.import_pack(UPLOAD)

    def test_create_only_nofollow_and_private_regular_files(self):
        source = self.private("source.ovpack", fixture())
        with patch.object(pack.socket, "socket", side_effect=AssertionError("network")):
            with self.assertRaises(OpenVikingTransportError):
                self.client.export_pack(source, max_bytes=100000)
            self.assertTrue(source.read_bytes().startswith(b"PK"))
            symlink = self.root / "symlink.ovpack"
            symlink.symlink_to(source)
            with self.assertRaises(OpenVikingTransportError):
                self.client.temp_upload(symlink, max_bytes=100000)
            hardlink = self.root / "hardlink.ovpack"
            os.link(source, hardlink)
            with self.assertRaises(PackValidationError):
                self.client.temp_upload(hardlink, max_bytes=100000)
            hardlink.unlink()
            source.chmod(0o644)
            with self.assertRaises(PackValidationError):
                self.client.temp_upload(source, max_bytes=100000)
            source.chmod(0o600)
            parent = self.root / "linked-dir"
            parent.symlink_to(self.root, target_is_directory=True)
            with self.assertRaises(OpenVikingTransportError):
                self.client.export_pack(parent / "new.ovpack", max_bytes=100000)
            self.assertFalse((self.root / "new.ovpack").exists())
            fifo = self.root / "pipe"
            os.mkfifo(fifo, 0o600)
            with self.assertRaises(PackValidationError):
                self.client.temp_upload(fifo, max_bytes=100000)

    def test_upload_cap_before_network_and_source_mutation(self):
        source = self.private("source.ovpack", b"a" * (pack._CHUNK * 3))
        with patch.object(pack.socket, "socket", side_effect=AssertionError("network")), self.assertRaises(FileTooLarge):
            self.client.temp_upload(source, max_bytes=1)
        sock = FakeSocket(ok({"temp_file_id": UPLOAD}))

        def truncate():
            if len(sock.sends) == 3:
                with source.open("r+b") as stream:
                    stream.truncate(1)
        sock.step = truncate
        with patch.object(pack.socket, "socket", return_value=sock), self.assertRaises(OpenVikingProtocolError):
            self.client.temp_upload(source, max_bytes=pack._CHUNK * 3)
        self.assertTrue(sock.closed)

    def test_absolute_deadline_covers_slow_headers_and_upload(self):
        now = [10.0]

        def advance():
            now[0] += 0.6

        sock = FakeSocket(ok({"uri": ROOT}), step=advance, fragment=1)
        with patch.object(pack.time, "monotonic", side_effect=lambda: now[0]), \
                patch.object(pack.socket, "socket", return_value=sock), self.assertRaises(OpenVikingTransportError):
            self.client.import_pack(UPLOAD)
        self.assertTrue(sock.closed)
        self.assertLess(sock.input.tell(), 20)
        source = self.private("large.ovpack", b"x" * pack._CHUNK * 20)
        sock = FakeSocket(ok({"temp_file_id": UPLOAD}), step=advance)
        with patch.object(pack.time, "monotonic", side_effect=lambda: now[0]), \
                patch.object(pack.socket, "socket", return_value=sock), self.assertRaises(OpenVikingTransportError):
            self.client.temp_upload(source, max_bytes=source.stat().st_size)
        self.assertTrue(sock.closed)
        self.assertLess(len(sock.output), source.stat().st_size)

    def test_transport_exception_secrecy_and_named_host_fail_closed(self):
        sock = FakeSocket(ok({"uri": ROOT}))
        with patch.object(pack.socket, "socket", return_value=sock), \
                patch.object(sock, "sendall", side_effect=OSError(SECRET)):
            with self.assertRaises(OpenVikingTransportError) as caught:
                self.client.import_pack(UPLOAD)
        self.assertNotIn(SECRET, str(caught.exception))
        self.assertTrue(sock.closed)
        client = PackClient(OpenVikingConfig("https://example.com", SECRET, ROOT, self.root))
        with patch.object(pack.socket, "getaddrinfo", side_effect=AssertionError("DNS")), \
                self.assertRaises(OpenVikingTransportError):
            client.import_pack(UPLOAD)

    def test_local_zip64_sizes_and_crc_checks(self):
        original = fixture()
        output = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(original)) as source, \
                zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as target:
            for info in source.infolist():
                with target.open(info.filename, "w", force_zip64=True) as stream:
                    stream.write(source.read(info))
        self.assertEqual(self.validate(output.getvalue())["files"], 7)
        data = bytearray(fixture(compression=zipfile.ZIP_STORED))
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            info = archive.getinfo("oc/files/binary.bin")
            name_length, extra_length = struct.unpack_from("<HH", data, info.header_offset + 26)
            data[info.header_offset + 30 + name_length + extra_length] ^= 1
        self.reject(bytes(data))

    def test_metadata_cap_and_invalid_utf8_or_json(self):
        with patch.object(pack, "_METADATA", 32):
            self.reject(fixture())
        for raw in (b"\xff", b"{", b'{"level":NaN}', b'[]'):
            def mutate(ms):
                name, manifest_raw = ms[-1]
                manifest = json.loads(manifest_raw)
                manifest["index"]["records"]["sha256"] = sha(raw)
                ms[-2] = (ms[-2][0], raw)
                ms[-1] = (name, encode(manifest))
            self.reject(fixture(mutate_members=mutate))

    def test_download_deadline_removes_partial_private_file(self):
        now = [0.0]
        data = fixture(files={"body": bytes(range(256)) * 1000}, compression=zipfile.ZIP_STORED)
        sock = FakeSocket(response(data, headers={"Content-Type": "application/zip"}), fragment=1024)

        def advance_body():
            if sock.input.tell() > 1024:
                now[0] += 1
        sock.step = advance_body
        destination = self.root / "deadline.ovpack"
        with patch.object(pack.time, "monotonic", side_effect=lambda: now[0]), \
                patch.object(pack.socket, "socket", return_value=sock), self.assertRaises(OpenVikingTransportError):
            self.client.export_pack(destination, max_bytes=len(data))
        self.assertFalse(destination.exists())
        self.assertTrue(sock.closed)

    def test_missing_platform_safety_primitive_is_not_silently_ignored(self):
        with patch.object(pack.os, "supports_dir_fd", set()), \
                patch.object(pack.socket, "socket", side_effect=AssertionError("network")), \
                self.assertRaises(PackValidationError):
            self.client.export_pack(self.root / "unsupported.ovpack", max_bytes=100)


if __name__ == "__main__":
    unittest.main()