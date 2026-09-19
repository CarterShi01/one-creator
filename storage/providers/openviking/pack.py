"""Cold OVPack v3 transport and offline validation; no provider SDK or extraction.

Wire/format reference: OpenViking tag v0.4.20, docs/en/guides/09-ovpack.md
and storage/ovpack/format.py. This is an independent implementation.
"""

from __future__ import annotations

import hashlib
import http.client
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import stat
import struct
import time
import unicodedata
import uuid
import zipfile
import zlib
from contextlib import contextmanager
from urllib.parse import urlsplit

from .config import OpenVikingConfig
from .errors import (FileTooLarge, OpenVikingHTTPError, OpenVikingProtocolError,
                     OpenVikingTransportError)

_CHUNK = 64 * 1024
_METADATA = 8 * 1024 * 1024
_REPLY = 64 * 1024
_LINE = 1024 * 1024
_GENERATED = frozenset({".abstract.md", ".overview.md"})


class PackValidationError(OpenVikingProtocolError):
    """Malformed, unsupported or over-budget pack; messages contain no input."""


def _require(ok, message="invalid OVPack"):
    if not ok:
        raise PackValidationError(message)


def _bound(value):
    if type(value) is not int or not 0 < value <= 2**63 - 1:
        raise ValueError("pack bounds must be positive signed 64-bit integers")
    return value


def _relative(value, *, root=False):
    _require(isinstance(value, str), "invalid pack path")
    if value == "" and root:
        return value
    _require(bool(value) and len(value.encode("utf-8")) <= 4096
             and unicodedata.normalize("NFC", value) == value
             and not any(c in value for c in "\\:%?#")
             and not any(ord(c) < 32 or ord(c) == 127 for c in value),
             "unsafe pack path")
    _require(all(p not in ("", ".", "..") and p == p.strip()
                 and len(p.encode("utf-8")) <= 255 for p in value.split("/")),
             "unsafe pack path")
    return value


def _root_name(uri):
    _require(isinstance(uri, str) and uri.startswith("viking://resources/"),
             "pack requires a Resources subtree")
    branch = _relative(uri[len("viking://resources/"):])
    _require(not any(p.startswith(".") for p in branch.split("/")),
             "invalid pack root")
    return branch.rsplit("/", 1)[-1]


def _sha(value):
    _require(isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{64}", value),
             "invalid pack checksum")
    return value.lower()


def _json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            _require(key not in result, "duplicate JSON key")
            result[key] = value
        return result

    def constant(_):
        raise PackValidationError("non-finite JSON number")

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs,
                          parse_constant=constant)
    except (ValueError, UnicodeError, RecursionError):
        raise PackValidationError("invalid pack JSON") from None


@contextmanager
def _parent(path):
    """Walk directory descriptors, never resolving a symlink in ANY component.

    Fail closed on platforms without openat/O_NOFOLLOW (including native Windows).
    The archive parser is portable; secure path acquisition needs these primitives.
    Parent directories must already exist. No chmod/mkdir or provider-home access.
    """
    if (not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY")
            or os.open not in os.supports_dir_fd):
        raise PackValidationError("secure pack file access is unsupported on this platform")
    path = Path(path)
    _require(bool(path.name) and ".." not in path.parts, "unsafe local pack path")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor or ".", flags)
    try:
        parts = path.parts[1:-1] if path.anchor else path.parts[:-1]
        for part in parts:
            next_fd = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        yield fd, path.name
    finally:
        os.close(fd)


def _file_state(st):
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


@contextmanager
def _private_file(path, *, create=False):
    """Private, single-link regular file; remove only our own failed new inode."""
    with _parent(path) as (parent, name):
        flags = os.O_NOFOLLOW | os.O_NONBLOCK
        flags |= os.O_WRONLY | os.O_CREAT | os.O_EXCL if create else os.O_RDONLY
        fd = os.open(name, flags, 0o600, dir_fd=parent)
        owned = None
        stream = None
        success = False
        try:
            owned = os.fstat(fd)
            _require(stat.S_ISREG(owned.st_mode) and owned.st_nlink == 1
                     and owned.st_mode & 0o077 == 0
                     and owned.st_uid == os.geteuid(), "pack file must be private and regular")
            stream = os.fdopen(fd, "wb" if create else "rb")
            fd = None
            yield stream
            stream.flush()
            success = True
        finally:
            try:
                if stream is not None:
                    stream.close()
                if fd is not None:
                    os.close(fd)
            finally:
                if create and not success and owned is not None:
                    try:
                        current = os.stat(name, dir_fd=parent, follow_symlinks=False)
                        if (current.st_dev, current.st_ino) == (owned.st_dev, owned.st_ino):
                            os.unlink(name, dir_fd=parent)
                    except FileNotFoundError:
                        pass


class _Budget:
    def __init__(self, seconds):
        self.end = time.monotonic() + seconds

    def remaining(self):
        remaining = self.end - time.monotonic()
        if remaining <= 0:
            raise OpenVikingTransportError("pack deadline exceeded; no retry performed")
        return remaining


class _DeadlineReader(io.RawIOBase):
    """Refresh absolute deadline on every recv, including trickled HTTP headers."""
    def __init__(self, sock, budget):
        self.sock, self.budget = sock, budget

    def readable(self):
        return True

    def readinto(self, buffer):
        self.sock.settimeout(self.budget.remaining())
        count = self.sock.recv_into(buffer)
        self.budget.remaining()
        return count


class _ResponseSocket:
    def __init__(self, sock, budget):
        self.sock, self.budget = sock, budget

    def makefile(self, *args, **kwargs):
        return io.BufferedReader(_DeadlineReader(self.sock, self.budget), _CHUNK)


def _temp_id(value):
    # The upload filename is fixed by this client, not supplied by the caller.
    valid = isinstance(value, str) and re.fullmatch(
        r"(?:upload_[0-9a-f]{32}\.ovpack|shared_(?:[0-9]{10}|[0-9]{13})-[0-9a-f]{32})",
        value)
    if not valid:
        raise OpenVikingProtocolError("invalid temporary pack upload id")
    return value


class PackClient:
    """One connection per call; no environment proxies, redirects, retries or jobs.

    Total timeout includes file transfer and response reads. DNS resolution cannot
    be bounded synchronously in stdlib: network calls require literal endpoint IPs
    (localhost maps to 127.0.0.1); named HTTPS hosts fail closed before connecting.
    TLS certificate verification remains enabled. Files require POSIX nofollow.
    Export is a transport receipt, NOT offline validation or a restore receipt.
    Call validate_pack before upload. Import failures may have remote side effects;
    never retry automatically. Temporary remote uploads expire under server policy.
    Deadlines are checked around local I/O, but synchronous kernel disk operations
    (notably fsync) cannot be interrupted by a stdlib monotonic deadline.
    """

    def __init__(self, config: OpenVikingConfig):
        self.config = config.validate()

    def _connection(self, budget):
        url = urlsplit(self.config.endpoint)
        host = "127.0.0.1" if url.hostname == "localhost" else url.hostname
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            raise OpenVikingTransportError("bounded pack transport requires a literal endpoint IP") from None

        def connect(addr, timeout=None, source_address=None):
            # No getaddrinfo: even a numeric-host resolver call has no deadline.
            sock = socket.socket(socket.AF_INET6 if address.version == 6 else socket.AF_INET,
                                 socket.SOCK_STREAM)
            try:
                sock.settimeout(budget.remaining())
                sock.connect((str(address), addr[1]))
                sock.settimeout(budget.remaining())
                return sock
            except BaseException:
                sock.close()
                raise

        transport = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
        connection = transport(url.hostname, url.port, timeout=budget.remaining())
        connection._create_connection = connect
        connection.response_class = lambda sock, **kw: http.client.HTTPResponse(
            _ResponseSocket(sock, budget), **kw)
        return connection

    def _exchange(self, route, parts, length, content_type, budget, *, sink=None, cap=_REPLY):
        connection = None
        response = None
        try:
            connection = self._connection(budget)
            connection.connect()
            connection.sock.settimeout(budget.remaining())
            connection.putrequest("POST", route, skip_accept_encoding=True)
            for key, value in {
                "X-API-Key": self.config.api_key, "Accept-Encoding": "identity",
                "Accept": "application/zip" if sink is not None else "application/json",
                "Content-Type": content_type, "Content-Length": str(length),
                "Connection": "close",
            }.items():
                connection.putheader(key, value)
            connection.endheaders()
            sent = 0
            for chunk in parts:
                connection.sock.settimeout(budget.remaining())
                sent += len(chunk)
                if sent > length or len(chunk) > _CHUNK:
                    raise OpenVikingProtocolError("invalid pack request length")
                connection.send(chunk)
                budget.remaining()
            if sent != length:
                raise OpenVikingProtocolError("incomplete pack request")
            # Own the socket until our finally: getresponse() would eagerly
            # close a Connection: close socket before this custom reader drains
            # it (unlike socket.makefile, our wrapper does not retain an fd ref).
            response = connection.response_class(connection.sock, method="POST")
            response.begin()
            budget.remaining()
            if response.status != 200:
                # Error bodies and Location are deliberately never read or retained.
                raise OpenVikingHTTPError(response.status)
            headers = response.getheaders()
            if sum(len(k) + len(v) for k, v in headers) > _REPLY:
                raise OpenVikingProtocolError("pack response headers exceed bound")
            for key in ("Content-Length", "Transfer-Encoding", "Content-Encoding", "Content-Type"):
                if sum(k.lower() == key.lower() for k, _ in headers) > 1:
                    raise OpenVikingProtocolError("duplicate pack response header")
            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise OpenVikingProtocolError("unexpected pack response encoding")
            declared = response.getheader("Content-Length")
            transfer = response.getheader("Transfer-Encoding")
            if transfer is not None and (transfer.lower() != "chunked" or declared is not None):
                raise OpenVikingProtocolError("invalid pack response framing")
            if declared is not None:
                if not re.fullmatch(r"[0-9]{1,19}", declared):
                    raise OpenVikingProtocolError("invalid pack response length")
                declared = int(declared)
                if declared > cap:
                    raise FileTooLarge("pack response exceeds byte bound")
            media = response.getheader("Content-Type", "").split(";", 1)[0].lower()
            if sink is not None:
                if media not in ("application/zip", "application/octet-stream") or declared is None:
                    raise OpenVikingProtocolError("expected length-delimited raw pack ZIP")
            elif media != "application/json":
                raise OpenVikingProtocolError("expected pack JSON response")
            total, digest, data, signature = 0, hashlib.sha256(), bytearray(), bytearray()
            while True:
                budget.remaining()
                chunk = response.read1(min(_CHUNK, cap - total + 1))
                budget.remaining()
                if not chunk:
                    break
                total += len(chunk)
                if total > cap:
                    raise FileTooLarge("pack response exceeds byte bound")
                digest.update(chunk)
                if sink is not None:
                    signature.extend(chunk[:4 - len(signature)])
                    if len(signature) == 4 and signature != b"PK\x03\x04":
                        raise OpenVikingProtocolError("pack response is not a ZIP")
                    sink.write(chunk)
                else:
                    data.extend(chunk)
            if declared is not None and declared != total:
                raise OpenVikingProtocolError("truncated pack response")
            if sink is not None:
                if signature != b"PK\x03\x04":
                    raise OpenVikingProtocolError("pack response is not a ZIP")
                return {"bytes": total, "sha256": digest.hexdigest()}
            envelope = _json(bytes(data))
            if (not isinstance(envelope, dict) or envelope.get("status") != "ok"
                    or not isinstance(envelope.get("result"), dict)):
                raise OpenVikingProtocolError("unexpected pack response envelope")
            return envelope["result"]
        except (OSError, http.client.HTTPException, UnicodeError):
            raise OpenVikingTransportError("pack transport failed; no retry performed") from None
        finally:
            try:
                if response is not None:
                    response.close()
            finally:
                if connection is not None:
                    connection.close()

    def _post(self, route, payload, budget, **kwargs):
        body = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        return self._exchange(route, (body,), len(body), "application/json", budget, **kwargs)

    def export_pack(self, destination: Path, *, max_bytes: int) -> dict:
        """Create-only private ZIP; return {bytes: int, sha256: str} (transport only)."""
        budget = _Budget(self.config.timeout)
        _bound(max_bytes)
        try:
            with _private_file(destination, create=True) as stream:
                result = self._post("/api/v1/pack/export", {
                    "uri": self.config.root_uri, "include_vectors": False,
                }, budget, sink=stream, cap=max_bytes)
                stream.flush()
                os.fsync(stream.fileno())
                budget.remaining()
                return result
        except OSError:
            raise OpenVikingTransportError("local pack export failed; no retry performed") from None

    def temp_upload(self, path: Path, *, max_bytes: int) -> str:
        """Stream a caller-validated private pack via multipart with Content-Length."""
        budget = _Budget(self.config.timeout)
        _bound(max_bytes)
        try:
            with _private_file(path) as stream:
                before = os.fstat(stream.fileno())
                if not 0 < before.st_size <= max_bytes:
                    raise FileTooLarge("pack upload exceeds byte bound or is empty")
                boundary = "ocpack-" + uuid.uuid4().hex
                prefix = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
                          'filename="content.ovpack"\r\nContent-Type: application/zip\r\n\r\n').encode("ascii")
                suffix = f"\r\n--{boundary}--\r\n".encode("ascii")

                def parts():
                    yield prefix
                    left = before.st_size
                    while left:
                        budget.remaining()
                        chunk = stream.read(min(left, _CHUNK))
                        if not chunk:
                            raise OpenVikingProtocolError("pack upload source changed")
                        left -= len(chunk)
                        yield chunk
                    if stream.read(1) or _file_state(os.fstat(stream.fileno())) != _file_state(before):
                        raise OpenVikingProtocolError("pack upload source changed")
                    yield suffix

                result = self._exchange("/api/v1/resources/temp_upload", parts(),
                                        len(prefix) + before.st_size + len(suffix),
                                        f"multipart/form-data; boundary={boundary}", budget)
                budget.remaining()
                return _temp_id(result.get("temp_file_id"))
        except OSError:
            raise OpenVikingTransportError("local pack upload failed; no retry performed") from None

    def import_pack(self, temp_file_id: str) -> dict:
        """Import into the configured root, fail on conflict, recompute vectors.

        Return {uri: root_uri}. This does not prove semantic indexing is ready.
        """
        budget = _Budget(self.config.timeout)
        result = self._post("/api/v1/pack/import", {
            "temp_file_id": _temp_id(temp_file_id),
            "parent": self.config.root_uri.rpartition("/")[0],
            "on_conflict": "fail", "vector_mode": "recompute",
        }, budget)
        if result.get("uri") != self.config.root_uri:
            raise OpenVikingProtocolError("import returned an unexpected root URI")
        budget.remaining()
        return {"uri": self.config.root_uri}


def _central_bounds(stream, size, max_entries):
    """Bound central-directory allocation BEFORE ZipFile constructs ZipInfo objects.

    Fixed exporter writes seekable ZIP/ZIP64 without comments or data descriptors.
    Reject concatenated, prefixed, split, commented and trailing-data archives.
    """
    _require(size >= 22, "truncated pack ZIP")
    stream.seek(size - 22)
    end = stream.read(22)
    signature, disk, cd_disk, count_disk, count, cd_size, offset, comment = struct.unpack(
        "<4s4H2LH", end)
    _require(signature == b"PK\x05\x06" and disk == cd_disk == comment == 0
             and count_disk == count, "unsupported pack ZIP framing")
    end_offset = size - 22
    if count == 65535 or cd_size == 0xFFFFFFFF or offset == 0xFFFFFFFF:
        _require(size >= 98, "truncated ZIP64")
        stream.seek(size - 42)
        locator = struct.unpack("<4sLQL", stream.read(20))
        _require(locator[0] == b"PK\x06\x07" and locator[1] == 0 and locator[3] == 1,
                 "invalid ZIP64 locator")
        end_offset = locator[2]
        _require(end_offset + 56 == size - 42, "unsupported ZIP64 extensions")
        stream.seek(end_offset)
        record = struct.unpack("<4sQ2H2L4Q", stream.read(56))
        _require(record[0] == b"PK\x06\x06" and record[1] == 44
                 and record[4] == record[5] == 0 and record[6] == record[7],
                 "invalid ZIP64 end record")
        count, cd_size, offset = record[7:10]
    _require(0 < count <= max_entries and cd_size <= 64 * 1024 * 1024
             and offset + cd_size == end_offset, "pack ZIP metadata exceeds bound")
    # Check actual count, not just the untrusted EOCD count.
    stream.seek(offset)
    seen = 0
    while stream.tell() < offset + cd_size:
        header = stream.read(46)
        _require(len(header) == 46 and header[:4] == b"PK\x01\x02", "invalid ZIP directory")
        name_len, extra_len, comment_len = struct.unpack_from("<3H", header, 28)
        _require(0 < name_len <= 4096 and extra_len <= 4096 and comment_len == 0,
                 "unsupported ZIP member metadata")
        stream.seek(name_len + extra_len, os.SEEK_CUR)
        seen += 1
        _require(seen <= max_entries, "pack entry limit exceeded")
    _require(seen == count and stream.tell() == offset + cd_size, "invalid ZIP directory size")
    stream.seek(0)
    return offset


def _extra_fields(raw):
    """Only ZIP64 sizes are needed by the pinned exporter; no link/ACL extensions."""
    seen = set()
    position = 0
    while position < len(raw):
        _require(position + 4 <= len(raw), "invalid ZIP extra field")
        tag, length = struct.unpack_from("<HH", raw, position)
        position += 4
        _require(tag == 1 and tag not in seen and position + length <= len(raw),
                 "unsupported ZIP extra field")
        seen.add(tag)
        position += length


def _members(stream, archive, root, central_offset, max_unpacked_bytes):
    members, unpacked, spans = {}, 0, []
    for info in archive.infolist():
        _require(info.orig_filename == info.filename, "invalid ZIP filename")
        name = info.filename
        clean = _relative(name[:-1] if name.endswith("/") else name)
        _require(clean.split("/", 1)[0] == root and name not in members, "duplicate or foreign ZIP member")
        _require(info.flag_bits & ~0x800 == 0
                 and info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                 and info.volume == 0, "unsupported ZIP encoding or encryption")
        mode = info.external_attr >> 16
        kind = stat.S_IFMT(mode)
        _require(kind in (0, stat.S_IFDIR if info.is_dir() else stat.S_IFREG)
                 and not (info.external_attr & 0x400)
                 and (not info.external_attr & 0x10 or info.is_dir()),
                 "links and special ZIP members are forbidden")
        _require(not info.is_dir() or info.file_size == 0, "nonempty ZIP directory")
        # Streamed inflation is capped by the explicit total byte budget;
        # compressibility itself is not corruption (zero-filled attachments).
        _require(info.file_size >= 0 and info.compress_size >= 0,
             "invalid pack member size")
        unpacked += info.file_size
        _require(unpacked <= max_unpacked_bytes, "pack unpacked byte limit exceeded")
        _extra_fields(info.extra)
        stream.seek(info.header_offset)
        header = stream.read(30)
        _require(len(header) == 30 and header[:4] == b"PK\x03\x04", "invalid ZIP local header")
        flags, method = struct.unpack_from("<HH", header, 6)
        crc, compressed, uncompressed = struct.unpack_from("<LLL", header, 14)
        name_len, extra_len = struct.unpack_from("<HH", header, 26)
        _require(flags == info.flag_bits and method == info.compress_type
                 and crc == info.CRC and compressed in (info.compress_size, 0xFFFFFFFF)
                 and uncompressed in (info.file_size, 0xFFFFFFFF)
                 and 0 < name_len <= 4096 and extra_len <= 4096,
                 "ZIP headers disagree")
        encoding = "utf-8" if flags & 0x800 else "cp437"
        _require(stream.read(name_len).decode(encoding) == name, "ZIP names disagree")
        extra = stream.read(extra_len)
        _extra_fields(extra)
        if compressed == 0xFFFFFFFF or uncompressed == 0xFFFFFFFF:
            _require(len(extra) >= 20 and extra[:4] == b"\x01\x00\x10\x00",
                     "invalid ZIP64 local sizes")
            _require(struct.unpack_from("<QQ", extra, 4) == (info.file_size, info.compress_size),
                     "ZIP64 sizes disagree")
        spans.append((info.header_offset, stream.tell() + info.compress_size))
        members[name] = info
    cursor = 0
    for begin, end in sorted(spans):
        _require(begin == cursor and end <= central_offset, "overlapping or hidden ZIP payload")
        cursor = end
    _require(cursor == central_offset, "unlisted ZIP payload")
    return members, unpacked


def _read_member(archive, info, cap, *, collect=False):
    _require(info.file_size <= cap, "pack metadata exceeds bound")
    total, crc, digest, chunks = 0, 0, hashlib.sha256(), []
    source = archive.fp
    source.seek(info.header_offset + 26)
    name_len, extra_len = struct.unpack("<HH", source.read(4))
    source.seek(name_len + extra_len, os.SEEK_CUR)
    left = info.compress_size
    inflater = zlib.decompressobj(-15) if info.compress_type == zipfile.ZIP_DEFLATED else None
    while left:
        compressed = source.read(min(_CHUNK, left))
        _require(bool(compressed), "truncated pack member")
        left -= len(compressed)
        while compressed:
            if inflater is None:
                chunk, compressed = compressed, b""
            else:
                chunk = inflater.decompress(compressed, min(_CHUNK, info.file_size - total + 1))
                compressed = inflater.unconsumed_tail
                _require(not inflater.unused_data, "hidden compressed payload")
            total += len(chunk)
            _require(total <= info.file_size and total <= cap, "pack member exceeds bound")
            crc = zlib.crc32(chunk, crc)
            digest.update(chunk)
            if collect:
                chunks.append(chunk)
    _require(inflater is None or inflater.eof, "truncated deflate stream")
    _require(total == info.file_size, "pack member size mismatch")
    _require(crc == info.CRC, "pack member CRC mismatch")
    return total, digest.hexdigest(), b"".join(chunks)


def _manifest_inventory(manifest, root, expected_root, max_entries):
    _require(isinstance(manifest, dict)
             and set(manifest) == {"kind", "format_version", "root", "entries", "content_sha256", "index"}
             and manifest.get("kind") == "openviking.ovpack"
             and type(manifest.get("format_version")) is int and manifest["format_version"] == 3,
             "unsupported pack manifest")
    _require(manifest.get("root") == {"name": root, "uri": expected_root, "scope": "resources"},
             "pack root identity mismatch")
    entries = manifest.get("entries")
    _require(isinstance(entries, list) and 0 < len(entries) <= max_entries, "invalid manifest entries")
    inventory = {}
    for entry in entries:
        _require(isinstance(entry, dict), "invalid manifest entry")
        path = _relative(entry.get("path"), root=True)
        _require(path not in inventory, "duplicate manifest entry")
        kind = entry.get("kind")
        if kind == "directory":
            _require(set(entry) <= {"path", "kind", "size"}
                     and type(entry.get("size", 0)) is int and entry.get("size", 0) == 0,
                     "invalid manifest directory")
            inventory[path] = {"kind": "directory"}
        else:
            _require(kind == "file" and path != "" and set(entry) == {"path", "kind", "size", "sha256"}
                     and type(entry.get("size")) is int and entry["size"] >= 0,
                     "invalid manifest file")
            inventory[path] = {"kind": "file", "size": entry["size"], "sha256": _sha(entry.get("sha256"))}
    _require(inventory.get("") == {"kind": "directory"}, "missing root directory")
    for path in inventory:
        if path:
            _require(inventory.get(path.rpartition("/")[0]) == {"kind": "directory"},
                     "missing manifest parent directory")
    # v0.4.20: SHA256 of UTF-8 canonical JSON array sorted by path; each
    # object has ONLY path,size,sha256; sorted keys, no spaces, no ASCII escaping.
    # Stream JSON encoding rather than copying the whole manifest inventory.
    digest = hashlib.sha256()
    digest.update(b"[")
    separator = b""
    for path in sorted(inventory):
        entry = inventory[path]
        if entry["kind"] == "file":
            digest.update(separator)
            digest.update(json.dumps({"path": path, "size": entry["size"], "sha256": entry["sha256"]},
                                     ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
            separator = b","
    digest.update(b"]")
    _require(digest.hexdigest() == _sha(manifest.get("content_sha256")), "content inventory hash mismatch")
    return inventory


def _index(archive, info, description, inventory, max_entries):
    _require(isinstance(description, dict)
             and set(description) == {"path", "count", "sha256"}
             and description.get("path") == "_ovpack/index_records.jsonl"
             and type(description.get("count")) is int
             and 0 <= description["count"] <= max_entries * 10,
             "invalid index records metadata")
    # Metadata is separately bounded, even when the content byte budget is huge.
    _, digest, raw = _read_member(archive, info, _METADATA, collect=True)
    _require(digest == _sha(description.get("sha256")), "index records checksum mismatch")
    seen = set()
    count = 0
    with io.BytesIO(raw) as source:
        while True:
            line = source.readline(_LINE + 1)
            if not line:
                break
            _require(len(line) <= _LINE, "index record exceeds bound")
            record = _json(line)
            _require(isinstance(record, dict), "invalid index record")
            _require("vector" not in record, "dense vectors are unsupported; export without vectors")
            _require(set(record) <= {"record_id", "path", "kind", "level", "text", "scalars"},
                     "unsupported index record fields")
            identity = record.get("record_id")
            _require(isinstance(identity, str) and 0 < len(identity) <= 256 and identity not in seen,
                     "duplicate or invalid index record id")
            path = _relative(record.get("path"), root=True)
            _require(path in inventory and record.get("kind") == inventory[path]["kind"]
                     and type(record.get("level")) is int
                     and (record.get("text") is None or isinstance(record["text"], str))
                     and (record.get("scalars") is None or isinstance(record["scalars"], dict)),
                     "invalid index record content")
            scalars = record.get("scalars") or {}
            _require(set(scalars) <= {"type", "context_type", "level", "name", "description", "tags", "abstract"},
                     "nonportable index scalar")
            seen.add(identity)
            count += 1
            _require(count <= description["count"], "index record count mismatch")
    _require(count == description["count"], "index record count mismatch")
    return count


def validate_pack(path: Path, *, expected_root: str, max_bytes: int,
                  max_entries: int, max_unpacked_bytes: int) -> dict:
    """Fully verify a fixed-v3 Resources export offline without extracting it.

    Limits include all ZIP members and all uncompressed bytes (metadata too).
    Hard metadata caps: 64 MiB central directory, 8 MiB per manifest/index,
    1 MiB per index record; inflation is streamed and byte-capped. Dense fails closed.
    files/directories/bytes count the FULL user payload (root directory included).
    pack_bytes/sha256 cover the complete ZIP; unpacked_bytes includes metadata.
    content_inventory is sorted and excludes ONLY exact .abstract.md/.overview.md
    components, including provider-generated sidecars under .oc-meta. Other
    .oc-meta descendants, including trash, remain authority. Generated bytes are validated
    and counted in payload totals; it may change when target indexing rebuilds.
    No model settings/auth/watch/runtime state is covered. Checksums do not
    authenticate the source; bind the pack hash in a separate trusted manifest.
    Pinned upstream export excludes every .relations.json leaf, even inside
    .oc-meta. Validation cannot detect files omitted before archive creation:
    the owner must compare a source inventory and block such omissions. This
    validator itself never filters .oc-meta data present in the archive.
    Caller must quiesce writers and keep the validated file private until upload.
    """
    for bound in (max_bytes, max_entries, max_unpacked_bytes):
        _bound(bound)
    root = _root_name(expected_root)
    try:
        with _private_file(path) as stream:
            before = os.fstat(stream.fileno())
            _require(0 < before.st_size <= max_bytes, "pack byte limit exceeded")
            full_digest = hashlib.sha256()
            left = before.st_size
            while left:
                chunk = stream.read(min(_CHUNK, left))
                _require(bool(chunk), "truncated pack file")
                full_digest.update(chunk)
                left -= len(chunk)
            _require(not stream.read(1), "pack changed during validation")
            central = _central_bounds(stream, before.st_size, max_entries)
            with zipfile.ZipFile(stream) as archive:
                members, unpacked = _members(stream, archive, root, central, max_unpacked_bytes)
                manifest_name = root + "/_ovpack/manifest.json"
                records_name = root + "/_ovpack/index_records.jsonl"
                _require(manifest_name in members and records_name in members, "missing pack metadata")
                _, _, raw = _read_member(archive, members[manifest_name], _METADATA, collect=True)
                manifest = _json(raw)
                inventory = _manifest_inventory(manifest, root, expected_root, max_entries)
                index = manifest.get("index")
                _require(isinstance(index, dict) and set(index) == {"records"},
                         "dense or unknown index data unsupported; export without vectors")
                expected = {root + "/", root + "/_ovpack/", manifest_name, records_name}
                for relative, entry in inventory.items():
                    name = root + "/files/" + relative
                    expected.add(name.rstrip("/") + "/" if entry["kind"] == "directory" else name)
                _require(set(members) == expected, "ZIP and manifest member sets differ")
                files, directories, payload_bytes = 0, 0, 0
                for relative, entry in inventory.items():
                    name = root + "/files/" + relative
                    if entry["kind"] == "directory":
                        directories += 1
                    else:
                        size, digest, _ = _read_member(archive, members[name], max_unpacked_bytes)
                        _require(size == entry["size"] and digest == entry["sha256"],
                                 "payload checksum or size mismatch")
                        files += 1
                        payload_bytes += size
                for info in members.values():
                    if info.is_dir():
                        _read_member(archive, info, 0)
                records = _index(archive, members[records_name], index["records"], inventory, max_entries)
                content = {
                    relative: inventory[relative] for relative in sorted(inventory)
                    if not _GENERATED.intersection(relative.split("/"))
                }
            _require(_file_state(os.fstat(stream.fileno())) == _file_state(before),
                     "pack changed during validation")
            return {"format_version": 3, "root_uri": expected_root, "root_name": root,
                    "files": files, "directories": directories, "bytes": payload_bytes,
                    "payload_counts": {"files": files, "directories": directories, "bytes": payload_bytes},
                    "pack_bytes": before.st_size, "sha256": full_digest.hexdigest(),
                    "unpacked_bytes": unpacked, "index_records": records,
                    "content_inventory": content}
    except (OSError, ValueError, UnicodeError, RecursionError, struct.error,
            zipfile.BadZipFile, zipfile.LargeZipFile, zlib.error, NotImplementedError):
        raise PackValidationError("invalid or unreadable pack") from None


__all__ = ["PackClient", "PackValidationError", "validate_pack"]