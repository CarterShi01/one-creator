"""Scoped bytes over public HTTP, serialized by one local FileStore lock.

Supported boundary: one OC machine (or the same working coordination root for
every caller), exclusive provider write credentials, no out-of-band writers.
This is NOT provider CAS or a distributed transaction. Unknown outcomes require
operator attestation that the original request has ended plus known-after
readback; there is no blind clear/retry API. Coordination files contain no bodies.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re
from threading import Event
import time
import uuid

from storage.files import FileStore

from .client import OpenVikingClient
from .config import MAX_FILE_BYTES, OpenVikingConfig, normalize_path
from .errors import (FileConflict, FileTooLarge, OpenVikingHTTPError,
                     OpenVikingNotReady, OpenVikingProtocolError,
                     OpenVikingUnknownOutcome)

_BINDING = "binding.json"
_PENDING = "pending.json"
_RECORD_LIMIT = 32 * 1024


def _etag(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _digest(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _summary(row):
    if row is None:
        return {"kind": "absent"}
    if row["kind"] == "directory":
        return {"kind": "directory"}
    return {"kind": "file", "sha256": row["etag"].removeprefix("sha256:"), "size": row["size"]}


def _mtime(value):
    """AGFS RFC3339 timestamps can have nine fractional digits; retain them."""
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return int(Decimal(str(value)) * 1_000_000_000)
        if isinstance(value, str):
            match = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?(Z|[+-]\d\d:\d\d)", value)
            if match:
                moment = datetime.fromisoformat(match[1] + match[3].replace("Z", "+00:00"))
                delta = moment - datetime(1970, 1, 1, tzinfo=timezone.utc)
                return ((delta.days * 86400 + delta.seconds) * 1_000_000_000
                        + int((match[2] or "").ljust(9, "0")))
    except (ValueError, OverflowError, InvalidOperation):
        pass
    raise OpenVikingProtocolError("invalid remote modification timestamp")


class OpenVikingStore:
    def __init__(self, config: OpenVikingConfig | None = None, client=None, prefix=""):
        # A cold declaration can compile without deployment credentials. This
        # handle has no local body backend and every operation fails not-ready.
        self.config = config.validate() if config is not None else None
        self.prefix = normalize_path(prefix, allow_root=True)
        if client is not None and (self.config is None or getattr(client, "config", None) != self.config):
            raise ValueError("client must share the exact provider configuration")
        self.client = client if client is not None else OpenVikingClient(self.config) if self.config else None
        self._coord = FileStore(config.coordination_dir) if config is not None else None

    @property
    def max_file_bytes(self):
        return self.config.max_file_bytes if self.config is not None else MAX_FILE_BYTES

    def scope(self, relative):
        relative = normalize_path(relative)
        scoped = OpenVikingStore(self.config, self.client, self._join(relative))
        scoped._coord = self._coord
        return scoped

    def _join(self, path):
        return "/".join(p for p in (self.prefix, path) if p)

    def _uri(self, path):
        suffix = self._join(path)
        return self.config.root_uri + ("/" + suffix if suffix else "")

    def _identity(self):
        return {"version": 1, "endpoint": self.config.endpoint.rstrip("/"),
                "root_uri": self.config.root_uri,
            "credential_sha256": hashlib.sha256(self.config.api_key.encode("ascii")).hexdigest(),
                "writer_boundary": "single-OC/shared-coordination/exclusive-credentials"}

    def _record(self, name):
        try:
            row = self._coord.read(name, byte_budget=_RECORD_LIMIT)
        except FileNotFoundError:
            return None
        if row["truncated"]:
            raise OpenVikingNotReady("coordination record exceeds bound")
        try:
            result = json.loads(row["data"])
        except (ValueError, UnicodeError):
            raise OpenVikingNotReady("invalid coordination record") from None
        if not isinstance(result, dict):
            raise OpenVikingNotReady("invalid coordination record")
        return result

    def _save(self, name, record):
        self._coord.write(name, json.dumps(record, sort_keys=True).encode("utf-8"),
                          max_bytes=_RECORD_LIMIT, create_parents=False)

    def _require_binding(self):
        binding = self._record(_BINDING)
        if binding is None or binding.get("identity") != self._identity() or binding.get("state") != "active":
            raise OpenVikingNotReady("provider is not activated for this endpoint/root/credential identity")

    def require_ready(self):
        """Check local activation only; never contacts or creates remote storage."""
        if self.config is None:
            raise OpenVikingNotReady("OpenViking content configuration is required; local backend is retired")
        try:
            with self._coord.locked(shared=True):
                self._require_binding()
        except FileNotFoundError:
            raise OpenVikingNotReady("coordination root is not initialized") from None

    @contextmanager
    def locked(self, create=False, shared=False):
        # create is accepted for FileStore-like owners, never activates a provider.
        self.require_ready()
        with self._coord.locked(shared=shared):
            self._require_binding()
            yield

    def _writable(self):
        if self._record(_PENDING) is not None:
            raise OpenVikingUnknownOutcome("pending operation requires manual reconciliation; writes blocked")

    def _mutate(self, operation, paths, send, verify, *, before, after):
        """Caller holds coordination EX lock; record durably BEFORE request."""
        self._writable()
        receipt = {"operation": operation, "paths": paths, "before": before, "after": after}
        pending = {"version": 1, "id": uuid.uuid4().hex, "identity": self._identity(),
                   **receipt, "receipt_sha256": _digest(receipt),
                   "state": "pending", "started_ns": time.time_ns()}
        self._save(_PENDING, pending)
        phase = "request"
        try:
            deadline = time.monotonic() + self.config.timeout
            attempts = 0
            while True:
                try:
                    send(deadline) if operation == "write" else send()
                    break
                except OpenVikingHTTPError as exc:
                    attempts += 1
                    if operation != "write" or not exc.busy_before_write:
                        raise
                    remaining = deadline - time.monotonic()
                    if attempts >= 10 or remaining <= 0:
                        raise
                    Event().wait(min(0.1, remaining))
                    if time.monotonic() >= deadline:
                        raise
            phase = "verify"
            result = verify()
            self._coord.delete(_PENDING)
            return result
        except Exception as exc:
            if (phase == "request" and isinstance(exc, OpenVikingHTTPError)
                    and (exc.status == 401 or (operation == "write" and exc.busy_before_write))):
                self._coord.delete(_PENDING)
                raise
            pending.update(state="unknown", phase=phase)
            self._save(_PENDING, pending)
            raise OpenVikingUnknownOutcome("remote mutation outcome unknown; writes blocked, reads remain available") from None

    def initialize(self):
        """Explicit provisioning; only activate after remote directory verification."""
        if self.config is None:
            self.require_ready()
        self._coord.initialize()
        with self._coord.locked():
            binding = self._record(_BINDING)
            if binding is not None:
                self._require_binding()
            self._writable()
            # Activation always concerns the shared root, not a scope's branch.
            root = OpenVikingStore(self.config, self.client)
            root._coord = self._coord
            try:
                row = root._stat("", hash_content=False)
            except FileNotFoundError:
                if binding is not None:
                    raise OpenVikingNotReady("activated remote root is missing; restore before reactivation") from None
                row = root._mutate("initialize", [""],
                                   lambda: self.client.mkdir(self.config.root_uri),
                                   lambda: root._require_directory(""),
                                   before=[{"kind": "absent"}], after=[{"kind": "directory"}])
            if row["kind"] != "directory":
                raise NotADirectoryError("provider root is not a directory")
            if binding is None:
                self._save(_BINDING, {"state": "active", "identity": self._identity(),
                                      "activated_ns": time.time_ns()})

    def _metadata(self, path, raw):
        if (not isinstance(raw, dict) or type(raw.get("isDir")) is not bool
                or type(raw.get("size")) is not int or raw["size"] < 0):
            raise OpenVikingProtocolError("invalid remote file metadata")
        if raw.get("uri", self._uri(path)) != self._uri(path):
            raise OpenVikingProtocolError("remote metadata escaped requested scope")
        return {"path": path, "name": path.rsplit("/", 1)[-1],
                "kind": "directory" if raw["isDir"] else "file", "size": raw["size"],
                "mtime_ns": _mtime(raw.get("modTime", raw.get("mtime"))), "etag": None}

    def _stat(self, path, *, hash_content=True):
        row = self._metadata(path, self.client.stat(self._uri(path)))
        if row["kind"] == "file" and hash_content:
            read = self._read(path, byte_budget=0, before=row)
            row.update({key: read[key] for key in ("size", "etag", "mtime_ns")})
        return row

    def stat(self, path, hash_content=True):
        path = normalize_path(path, allow_root=True)
        with self.locked(shared=True):
            return self._stat(path, hash_content=hash_content)

    def _read(self, path, *, byte_budget, before=None):
        before = before if before is not None else self._stat(path, hash_content=False)
        if before["kind"] != "file":
            raise IsADirectoryError("cannot download a directory")
        if before["size"] > self.config.max_file_bytes:
            raise FileTooLarge("remote file exceeds provider's 8 MiB maximum")
        data = self.client.download(self._uri(path))
        if not isinstance(data, bytes):
            raise OpenVikingProtocolError("download did not return bytes")
        if len(data) > self.config.max_file_bytes:
            raise FileTooLarge("remote file exceeds provider byte limit")
        after = self._stat(path, hash_content=False)
        if before != after or len(data) != after["size"]:
            raise FileConflict("remote file changed during download")
        return {"path": path, "data": data[:byte_budget], "size": len(data), "etag": _etag(data),
                "truncated": len(data) > byte_budget, "mtime_ns": after["mtime_ns"]}

    def read(self, path, byte_budget=MAX_FILE_BYTES):
        path = normalize_path(path)
        if type(byte_budget) is not int or byte_budget < 0:
            raise ValueError("byte_budget must be a non-negative integer")
        with self.locked(shared=True):
            return self._read(path, byte_budget=byte_budget)

    def _require_directory(self, path):
        row = self._stat(path, hash_content=False)
        if row["kind"] != "directory":
            raise NotADirectoryError("remote path is not a directory")
        return row

    def _list(self, path, *, hash_content, limit, internal=False):
        self._require_directory(path)
        result, offset = [], 0
        # Bounded scanning even if a broken server repeats pages or only hidden entries.
        while len(result) < limit and offset < 10000:
            count = min(1000, max(200, limit - len(result)))
            rows = self.client.ls(self._uri(path), limit=count, offset=offset)
            if not isinstance(rows, list) or len(rows) > count:
                raise OpenVikingProtocolError("invalid shallow listing response")
            for raw in rows:
                name = raw.get("name") if isinstance(raw, dict) else None
                if not isinstance(name, str) or not name or "/" in name:
                    raise OpenVikingProtocolError("invalid shallow listing name")
                if name.startswith(".") and not (internal and name == ".oc-meta"):
                    continue
                relative = normalize_path((path + "/" if path else "") + name)
                row = self._metadata(relative, raw)
                if any(item["path"] == relative for item in result):
                    raise OpenVikingProtocolError("duplicate remote listing entry")
                if hash_content and row["kind"] == "file":
                    row = self._stat(relative)
                result.append(row)
                if len(result) == limit:
                    return result
            offset += len(rows)
            if len(rows) < count:
                return result
        if len(result) < limit:
            raise OpenVikingProtocolError("listing scan bound exceeded")
        return result

    def list(self, path="", hash_content=False, limit=200):
        path = normalize_path(path, allow_root=True)
        if type(limit) is not int or not 1 <= limit <= 10000:
            raise ValueError("limit must be an integer between 1 and 10000")
        with self.locked(shared=True):
            return self._list(path, hash_content=hash_content, limit=limit)

    def _check(self, path, expected_etag):
        try:
            row = self._stat(path, hash_content=expected_etag is not None)
        except FileNotFoundError:
            if expected_etag is not None:
                raise FileConflict("CAS target is missing") from None
            return None
        if expected_etag is not None and row["etag"] != expected_etag:
            raise FileConflict("file revision mismatch")
        return row

    def _mkdir(self, path):
        pieces = self._join(path).split("/")
        root = OpenVikingStore(self.config, self.client)
        root._coord = self._coord
        # A missing activated root is data loss, never a fresh/empty store.
        root._require_directory("")
        for index in range(1, len(pieces) + 1):
            part = "/".join(pieces[:index])
            try:
                root._require_directory(part)
            except FileNotFoundError:
                root._mutate("mkdir", [part], lambda: self.client.mkdir(root._uri(part)),
                             lambda: root._require_directory(part),
                             before=[{"kind": "absent"}], after=[{"kind": "directory"}])

    def mkdir(self, path):
        path = normalize_path(path)
        with self.locked():
            self._writable()
            self._mkdir(path)

    def write(self, path, data, expected_etag=None, create_only=False, max_bytes=None):
        path = normalize_path(path)
        if type(create_only) is not bool:
            raise ValueError("create_only must be a boolean")
        if not isinstance(data, bytes):
            raise TypeError("data must be bytes; encoding belongs to the owner")
        if max_bytes is not None and (type(max_bytes) is not int or max_bytes < 0):
            raise ValueError("max_bytes must be a non-negative integer")
        maximum = min(self.max_file_bytes, max_bytes) if max_bytes is not None else self.max_file_bytes
        if len(data) > maximum:
            raise FileTooLarge("file exceeds configured limit (provider maximum 8 MiB)")
        with self.locked():
            self._writable()
            before = self._check(path, expected_etag)
            if before is not None:
                if create_only:
                    raise FileExistsError("create target already exists")
                if before["kind"] != "file":
                    raise IsADirectoryError("write target is a directory")
                if before["etag"] is None:
                    before = self._stat(path)
            parent = path.rpartition("/")[0]
            self._mkdir(parent)

            def verify():
                row = self._stat(path)
                if row["etag"] != _etag(data) or row["size"] != len(data):
                    raise OpenVikingProtocolError("write readback mismatch")
                return row

            return self._mutate("write", [self._join(path)],
                                lambda deadline: self.client.batch_write(self._uri(path), data,
                                    create_only=create_only, _deadline=deadline), verify,
                                before=[_summary(before)],
                                after=[{"kind": "file", "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}])

    def _absent(self, path):
        try:
            self._stat(path, hash_content=False)
        except FileNotFoundError:
            return
        raise FileConflict("remote path still exists")

    def _manifest(self, path):
        """Bounded public bytes verification for directory moves, not a version DB."""
        manifest, todo, total = {}, [(path, "")], 0
        while todo:
            current, relative = todo.pop()
            row = self._stat(current)
            manifest[relative] = (row["kind"], row["etag"], row["size"] if row["kind"] == "file" else 0)
            total += row["size"] if row["kind"] == "file" else 0
            if len(manifest) > 4096 or total > 64 * 1024 * 1024:
                raise FileTooLarge("directory move verification exceeds 4096 nodes / 64 MiB")
            if row["kind"] == "directory":
                children = self._list(current, hash_content=False, limit=4097, internal=True)
                todo.extend((child["path"], (relative + "/" if relative else "") + child["name"])
                            for child in children)
        return manifest

    @staticmethod
    def _manifest_summary(manifest):
        return {"kind": "manifest", "sha256": _digest(manifest), "nodes": len(manifest),
                "size": sum(row[2] for row in manifest.values())}

    def _aftercheck(self, pending):
        """Root-scoped, read-only checks. Caller holds the local coordination lock."""
        self._require_directory("")  # A lost/inaccessible root is not a successful delete.
        current = []
        for path, expected in zip(pending["paths"], pending["after"]):
            try:
                metadata = self._stat(path, hash_content=False)
            except FileNotFoundError:
                row = {"kind": "absent"}
            else:
                # Child/download errors must not be mistaken for target absence.
                if expected["kind"] == "manifest":
                    row = self._manifest_summary(self._manifest(path))
                elif metadata["kind"] == "file":
                    row = _summary(self._stat(path))
                else:
                    row = _summary(metadata)
            current.append(row)
        return {"matches": current == pending["after"], "current": current}

    def move(self, source, target, expected_etag=None):
        source, target = normalize_path(source), normalize_path(target)
        if source == target or target.startswith(source + "/") or source.startswith(target + "/"):
            raise ValueError("move paths must be disjoint")
        with self.locked():
            self._writable()
            before = self._check(source, expected_etag)
            if before is None:
                raise FileNotFoundError("move source not found")
            if self._check(target, None) is not None:
                raise FileExistsError("move target already exists")
            manifest = self._manifest(source)
            parent = target.rpartition("/")[0]
            if parent or self.prefix:
                self._mkdir(parent)

            def verify():
                self._absent(source)
                if self._manifest(target) != manifest:
                    raise OpenVikingProtocolError("move readback mismatch")
                return self._stat(target)

            return self._mutate("move", [self._join(source), self._join(target)],
                                lambda: self.client.mv(self._uri(source), self._uri(target)), verify,
                                before=[self._manifest_summary(manifest), {"kind": "absent"}],
                                after=[{"kind": "absent"}, self._manifest_summary(manifest)])

    def delete(self, path, expected_etag=None, recursive=False):
        path = normalize_path(path)
        if type(recursive) is not bool:
            raise ValueError("recursive must be a boolean")
        with self.locked():
            self._writable()
            row = self._check(path, expected_etag)
            if row is None:
                raise FileNotFoundError("delete target not found")
            if row["kind"] == "file" and row["etag"] is None:
                row = self._stat(path)
            return self._mutate("delete", [self._join(path)],
                                lambda: self.client.rm(self._uri(path), recursive=recursive),
                                lambda: self._absent(path), before=[_summary(row)], after=[{"kind": "absent"}])

    def find(self, query, limit=20):
        """Return bounded current L2 file hits, never mixed-root/hidden summaries."""
        import math

        if not self.prefix or any(p.startswith(".") for p in self.prefix.split("/")):
            raise ValueError("find requires a visible non-root scope")
        if not isinstance(query, str) or not query.strip() or len(query) > 2000 or any(ord(c) < 32 for c in query):
            raise ValueError("query must contain 1..2000 characters without control characters")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100")
        self.require_ready()
        branch = self._uri("") + "/"
        with self.locked(shared=True):
            raw = self.client.find(branch[:-1], query.strip(), limit)
            if not isinstance(raw, dict) or not isinstance(raw.get("resources"), list) or len(raw["resources"]) > limit:
                raise OpenVikingProtocolError("invalid bounded find response")
            hits, seen = [], set()
            for hit in raw["resources"]:
                if not isinstance(hit, dict) or type(hit.get("level")) is not int or hit["level"] != 2:
                    continue
                uri = hit.get("uri")
                if not isinstance(uri, str) or not uri.startswith(branch) or uri in seen:
                    continue
                relative = uri[len(branch):]
                try:
                    if normalize_path(relative) != relative or any(p.startswith(".") for p in relative.split("/")):
                        continue
                except ValueError:
                    continue
                abstract, score = hit.get("abstract", ""), hit.get("score")
                if not isinstance(abstract, str) or type(score) not in (int, float) or not math.isfinite(score):
                    continue
                try:
                    current = self._stat(relative, hash_content=False)
                except FileNotFoundError:
                    continue  # deleted index entries must not reappear as documents
                if current["kind"] != "file":
                    continue
                seen.add(uri)
                hits.append({"uri": uri, "abstract": abstract[:2000], "score": float(score)})
            return hits