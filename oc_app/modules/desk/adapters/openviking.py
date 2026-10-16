"""Desk policy over one Storage public capability; no local content mirror."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import mimetypes
import re
import uuid

from storage import (
    OpenVikingStore, OpenVikingNotReady, DeskAuditError, DeskConflict, DeskError, DeskNotFound,
    DeskQuotaExceeded, DeskTypeError, FileConflict, FileTooLarge, UnsafePath,
    desk_ref, normalize_relative_path,
)
from storage.api import validate_scope_value
from oc_app.platform.context_storage import ContextTree


def _visible(path, *, allow_root=False):
    relative = normalize_relative_path(path, allow_root=allow_root)
    if any(part.startswith(".") for part in relative.split("/")):
        raise UnsafePath("hidden Desk paths are forbidden")
    return relative


class OpenVikingDeskFactory:
    def __init__(self, store: OpenVikingStore, owner: str | None, audit=None,
                 quota_bytes: int = 10 * 1024**3):
        if store.prefix:
            raise ValueError("Desk requires the shared root Store")
        self.store = store
        self.owner = validate_scope_value("principal", owner) if owner is not None else None
        if type(quota_bytes) is not int or quota_bytes <= 0:
            raise ValueError("quota_bytes must be a positive integer")
        self.audit, self.quota_bytes = audit, quota_bytes

    def for_principal(self, principal: str) -> "OpenVikingDesk":
        if self.owner is None:
            raise OpenVikingNotReady("OpenViking content requires explicit OC_DESK_OWNER")
        return OpenVikingDesk(self, validate_scope_value("principal", principal))

    def project_context(self, principal: str, project: str, collection: str) -> ContextTree:
        slug = validate_scope_value("project", project)
        genre = _visible(collection)
        if "/" in genre:
            raise ValueError("collection must be one segment")
        # Project documents remain in the shared Project-owned branch; a
        # caller's personal Desk namespace must never fork Project truth.
        desk = OpenVikingDesk(self, validate_scope_value("principal", principal),
                              branch="content/desk")
        files = OpenVikingDeskContextFiles(desk, f"projects/{slug}/documents/{genre}")
        return ContextTree(None, ref_prefix=f"project://{slug}/context/{genre}", files=files)


class OpenVikingDesk:
    """Bound real actor; custody owner never comes from the first caller."""

    def __init__(self, factory: OpenVikingDeskFactory, principal: str,
                 *, branch: str | None = None):
        self.principal = validate_scope_value("principal", principal)
        self.owner = factory.owner
        self.store = factory.store
        # Preserve the installed owner's historical branch while provisioning
        # every other principal a disjoint namespace.
        branch = branch or (
            "content/desk" if self.principal == self.owner
            else f"content/desks/{self.principal}"
        )
        self.files = self.store.scope(branch)
        self.quota_bytes = factory.quota_bytes
        self.max_file_bytes = self.store.max_file_bytes
        self._audit = factory.audit

    @property
    def root_ref(self):
        return desk_ref(self.principal)

    def _emit(self, op, path, *, byte_count=0, **extra):
        if self._audit is None:
            return
        envelope = dict(principal=self.principal, op=op, ref=desk_ref(self.principal, path),
                        bytes=byte_count, outcome="ok", **extra)
        try:
            self._audit(envelope)
        except Exception as exc:
            error = DeskAuditError("Desk mutation committed but audit sink failed")
            error.envelope = envelope
            raise error from exc

    @contextmanager
    def _errors(self):
        try:
            yield
        except (FileConflict, FileExistsError) as exc:
            raise DeskConflict(str(exc)) from exc
        except FileTooLarge as exc:
            raise DeskQuotaExceeded(str(exc)) from exc
        except (IsADirectoryError, NotADirectoryError) as exc:
            raise DeskTypeError(str(exc)) from exc
        except FileNotFoundError as exc:
            raise DeskNotFound(str(exc)) from exc

    def _info(self, row):
        return {**row, "ref": desk_ref(self.principal, row["path"]),
                "mime_type": (mimetypes.guess_type(row["path"])[0] or "application/octet-stream")
                if row["kind"] == "file" else None}

    def _children(self, path, *, limit=10000):
        rows = self.files.list(path, hash_content=False, limit=limit)
        for row in rows:
            _visible(row["name"])
        return sorted(rows, key=lambda row: row["name"])

    def _tree(self, path, *, hash_bodies=False):
        """Bound traversal; quota uses metadata only, directory ETags use bodies."""
        todo, rows, size = [path], [], 0
        while todo:
            current = todo.pop()
            row = self.files.stat(current, hash_content=False)
            if row["kind"] == "file":
                size += row["size"]
                if hash_bodies:
                    if size > 64 * 1024**2:
                        raise DeskQuotaExceeded("directory hashing exceeds 64 MiB")
                    row = self.files.stat(current)
            else:
                children = self.files.list(current, hash_content=False, limit=10000)
                if len(children) == 10000 or len(rows) + len(todo) + len(children) > 10000:
                    raise DeskQuotaExceeded("Desk traversal exceeds 10000 entries")
                todo.extend(child["path"] for child in children)
            rows.append(row)
            if len(rows) > 10000:
                raise DeskQuotaExceeded("Desk traversal exceeds 10000 entries")
        return rows, size

    def _stat(self, path):
        row = self.files.stat(path, hash_content=True)
        if row["kind"] == "directory":
            rows, size = self._tree(path, hash_bodies=True)
            # Relative names + kinds + full byte hashes: independent of mtimes,
            # provider summaries, enumeration order, and the directory's name.
            manifest = [(item["path"][len(path):].lstrip("/"), item["kind"], item["etag"])
                        for item in rows if item["path"] != path]
            encoded = json.dumps(sorted(manifest), ensure_ascii=False, separators=(",", ":")).encode()
            row.update(size=size, etag="sha256:" + hashlib.sha256(encoded).hexdigest())
        return self._info(row)

    def stat(self, path: str = "") -> dict:
        path = _visible(path, allow_root=True)
        with self._errors(), self.store.locked(shared=True):
            return self._stat(path)

    def list(self, path: str = "") -> list[dict]:
        path = _visible(path, allow_root=True)
        with self._errors(), self.store.locked(shared=True):
            rows = self._children(path)
            if len(rows) == 10000:
                raise DeskQuotaExceeded("Desk listing exceeds 9999 entries")
            return [self._stat(row["path"]) for row in rows]

    def list_metadata(self, path: str = "", *, limit: int = 200) -> dict:
        path = _visible(path, allow_root=True)
        if type(limit) is not int or not 1 <= limit < 10000:
            raise ValueError("limit must be between 1 and 9999")
        with self._errors(), self.store.locked(shared=True):
            rows = self._children(path, limit=limit + 1)
            entries = [self._info(row) for row in rows[:limit]]
            return dict(ref=desk_ref(self.principal, path), entries=entries,
                        count=len(entries), truncated=len(rows) > limit)

    def read(self, path: str, *, byte_budget: int = 1024 * 1024) -> dict:
        path = _visible(path)
        with self._errors():
            row = self.files.read(path, byte_budget=byte_budget)
        return {**row, "ref": desk_ref(self.principal, path),
                "mime_type": mimetypes.guess_type(path)[0] or "application/octet-stream"}

    def search(self, query: str, path: str = "", *, limit: int = 20) -> dict:
        path = _visible(path, allow_root=True)
        self.store.require_ready()
        files = self.files.scope(path) if path else self.files
        branch = self.store.config.root_uri + "/" + self.files.prefix + "/"
        hits = []
        with self._errors():
            for row in files.find(query, limit=limit):
                relative = _visible(row["uri"][len(branch):])
                hits.append(dict(ref=desk_ref(self.principal, relative), path=relative,
                                 name=relative.rsplit("/", 1)[-1],
                                 snippet=row["abstract"], score=row["score"]))
        return dict(query=query.strip(), mode="semantic", hits=hits, count=len(hits))

    def _usage(self):
        total = 0
        # Trash is explicitly included without exposing it in generic listings.
        for path in ("", ".oc-meta/trash"):
            try:
                self.files.stat(path, hash_content=False)
            except FileNotFoundError:
                self.store.stat("", hash_content=False)  # missing root is not empty content
                continue
            # A disappearing descendant must not turn the whole branch into
            # zero usage, even if an unsupported out-of-band writer exists.
            _, size = self._tree(path)
            total += size
        return total

    def write(self, path: str, data, *, expected_etag: str | None = None) -> dict:
        path = _visible(path)
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise TypeError("Desk.write data must be bytes-like")
        data = bytes(data)
        if len(data) > self.max_file_bytes:
            raise DeskQuotaExceeded("file exceeds provider max_file_bytes (at most 8 MiB)")
        with self._errors(), self.store.locked():
            try:
                old = self.files.stat(path, hash_content=expected_etag is not None)
            except FileNotFoundError:
                old = None
            if old and old["kind"] != "file":
                raise DeskTypeError("write target is not a regular file")
            if (old is not None and expected_etag is None) or (
                    expected_etag is not None and (old is None or old["etag"] != expected_etag)):
                raise DeskConflict("etag mismatch or create target exists")
            if self._usage() - (old["size"] if old else 0) + len(data) > self.quota_bytes:
                raise DeskQuotaExceeded("Desk quota exceeded")
            result = self._info(self.files.write(path, data, expected_etag=expected_etag,
                                                 create_only=expected_etag is None))
        self._emit("write", path, byte_count=len(data), etag=result["etag"])
        return result

    def mkdir(self, path: str) -> dict:
        path = _visible(path)
        with self._errors(), self.store.locked():
            self.files.mkdir(path)
            result = self._stat(path)
        self._emit("mkdir", path)
        return result

    def move(self, source: str, target: str, *, expected_etag: str) -> dict:
        source, target = _visible(source), _visible(target)
        with self._errors(), self.store.locked():
            current = self._stat(source)
            if current["etag"] != expected_etag:
                raise DeskConflict("etag mismatch")
            self.files.move(source, target)
            result = self._stat(target)
        self._emit("move", source, target_ref=desk_ref(self.principal, target))
        return result

    def trash(self, path: str, *, expected_etag: str) -> dict:
        path = _visible(path)
        trash_id = uuid.uuid4().hex
        base = f".oc-meta/trash/{trash_id}"
        with self._errors(), self.store.locked():
            actual = self._stat(path)
            if actual["etag"] != expected_etag:
                raise DeskConflict("etag mismatch")
            meta = dict(version=1, trash_id=trash_id, principal=self.principal,
                        deleted_by=self.principal, original_path=path,
                        deleted_at=datetime.now(timezone.utc).isoformat(),
                        etag=actual["etag"], kind=actual["kind"], state="prepared")
            encoded = json.dumps(meta, sort_keys=True).encode()
            if self._usage() + len(encoded) > self.quota_bytes:
                raise DeskQuotaExceeded("Desk quota cannot retain trash receipt")
            # Receipt goes first. Any failure leaves enough durable evidence to
            # inspect source/payload after provider pending is reconciled.
            try:
                self.files.write(base + "/meta.json", encoded, create_only=True, max_bytes=32768)
                self.files.move(path, base + "/payload")
            except Exception as exc:
                exc.trash_id = trash_id
                raise
        self._emit("trash", path, trash_id=trash_id)
        return dict(trash_id=trash_id, ref=desk_ref(self.principal, path),
                    etag=actual["etag"], deleted_at=meta["deleted_at"])

    def _receipt(self, trash_id):
        if not isinstance(trash_id, str) or not re.fullmatch("[0-9a-f]{32}", trash_id):
            raise DeskNotFound("invalid trash id")
        path = f".oc-meta/trash/{trash_id}/meta.json"
        row = self.files.read(path, byte_budget=32768)
        if row["truncated"]:
            raise DeskError("trash receipt exceeds bound")
        try:
            meta = json.loads(row["data"])
        except (ValueError, UnicodeError) as exc:
            raise DeskError("invalid trash receipt") from exc
        if (not isinstance(meta, dict) or meta.get("version") != 1
                or meta.get("principal") != self.principal or meta.get("trash_id") != trash_id
                or meta.get("state") not in {"prepared", "restoring", "restored"}
                or meta.get("kind") not in {"file", "directory"}):
            raise DeskError("invalid trash receipt identity")
        _visible(meta.get("original_path"))
        return meta, row

    def restore(self, trash_id: str, *, prefix: str | None = None) -> dict:
        with self._errors(), self.store.locked():
            meta, receipt = self._receipt(trash_id)
            path = meta["original_path"]
            if prefix is not None and not path.startswith(_visible(prefix) + "/"):
                raise PermissionError("trash belongs to another Project collection")
            base = f".oc-meta/trash/{trash_id}"
            try:
                self.files.stat(path, hash_content=False)
            except FileNotFoundError:
                pass
            else:
                raise DeskConflict("restore target already exists; inspect receipt if previously restoring")
            if meta["state"] == "restored":
                raise DeskConflict("trash receipt already consumed")
            payload = self._stat(base + "/payload")
            if payload["etag"] != meta["etag"] or payload["kind"] != meta["kind"]:
                raise DeskConflict("trash payload does not match receipt")
            meta["state"] = "restoring"
            moved = False
            try:
                receipt = self.files.write(base + "/meta.json", json.dumps(meta, sort_keys=True).encode(),
                                          expected_etag=receipt["etag"], max_bytes=32768)
                self.files.move(base + "/payload", path)
                moved = True
                meta["state"] = "restored"
                self.files.write(base + "/meta.json", json.dumps(meta, sort_keys=True).encode(),
                                 expected_etag=receipt["etag"], max_bytes=32768)
                result = self._stat(path)
            except Exception as exc:
                exc.trash_id = trash_id
                if moved:
                    # The body move is known committed even if the follow-up
                    # receipt write is unknown. Preserve both facts for callers.
                    exc.committed = True
                raise
        self._emit("restore", path, trash_id=trash_id)
        return result


class OpenVikingDeskContextFiles:
    """Project-delegated text capability; no local root/private Desk dependency."""

    def __init__(self, desk: OpenVikingDesk, prefix: str):
        self._desk, self._prefix = desk, _visible(prefix)
        self._files = desk.files.scope(self._prefix)

    def _path(self, path):
        return self._prefix + "/" + _visible(path)

    def locked(self, *, shared=False, create=False):
        return self._desk.store.locked(shared=shared, create=create)

    def list(self, path="", *, hash_content=False, limit=200):
        return self._files.list(_visible(path, allow_root=True), hash_content=hash_content, limit=limit)

    def read(self, path, *, byte_budget):
        return self._files.read(_visible(path), byte_budget=byte_budget)

    def write(self, path, data, *, expected_etag=None, create_only=False, max_bytes=None):
        full = self._path(path)
        if max_bytes is not None and len(data) > max_bytes:
            raise FileTooLarge("file exceeds max_bytes")
        with self.locked():
            try:
                current = self._desk.stat(full)
            except FileNotFoundError:
                current = None
            actual = current["etag"] if current else None
            if (create_only and current is not None) or (expected_etag is not None and actual != expected_etag):
                raise FileConflict("context etag mismatch")
            try:
                return self._desk.write(full, data, expected_etag=actual if expected_etag is None else expected_etag)
            except DeskConflict as exc:
                raise FileConflict("context etag mismatch") from exc

    def trash(self, path, *, expected_etag):
        return self._desk.trash(self._path(path), expected_etag=expected_etag)

    def restore(self, trash_id):
        return self._desk.restore(trash_id, prefix=self._prefix)


__all__ = ["OpenVikingDeskFactory", "OpenVikingDesk", "OpenVikingDeskContextFiles"]
