"""Authorized Project subtree of the central Desk; no second file writer.

Constructed only by ProjectContextStorage after the injected application policy
resolves a real actor. This is an internal capability, not an HTTP principal API.
ContextTree retains text/ref/size/bare-ETag semantics on top of this capability.
"""
from contextlib import contextmanager
from pathlib import Path

from storage import FileConflict, FileStore, normalize_relative_path
from storage.desk import DeskConflict


class DeskContextFiles:
    def __init__(self, desk, prefix):
        self._desk = desk
        self._prefix = normalize_relative_path(prefix)
        self.root = desk.root / self._prefix
        self._reader = FileStore(self.root, lock_root=desk.root)

    def _path(self, path):
        return self._prefix + "/" + normalize_relative_path(path)

    @contextmanager
    def locked(self, *, shared=False, create=False):
        with self._desk._locked(shared=shared):
            yield

    def list(self, *args, **kwargs):
        return self._reader.list(*args, **kwargs)

    def read(self, *args, **kwargs):
        return self._reader.read(*args, **kwargs)

    def write(self, path, data, *, expected_etag=None, create_only=False, max_bytes=None):
        full = self._path(path)
        if max_bytes is not None and len(data) > max_bytes:
            raise ValueError("file exceeds max_bytes")
        with self._desk._locked():
            try:
                actual = self._desk.stat(full)["etag"]
            except FileNotFoundError:
                actual = None
            if create_only and actual is not None:
                raise FileConflict("target exists")
            if expected_etag is not None and actual != expected_etag:
                raise FileConflict("context etag mismatch")
            # Context's None means unconditional, unlike Desk's create-only
            # wire contract. Resolve it inside the SAME quota/CAS lock.
            expected = actual if expected_etag is None else expected_etag
            parent = str(Path(full).parent)
            if parent != ".":
                try:
                    self._desk.stat(parent)
                except FileNotFoundError:
                    self._desk.mkdir(parent)
            try:
                return self._desk.write(full, data, expected_etag=expected)
            except DeskConflict as exc:
                raise FileConflict("context etag mismatch") from exc

    def trash(self, path, *, expected_etag):
        return self._desk.trash(self._path(path), expected_etag=expected_etag)

    def restore(self, trash_id):
        with self._desk._locked():
            meta = self._desk._read_meta(trash_id)
            if not meta["original_path"].startswith(self._prefix + "/"):
                raise PermissionError("trash belongs to another Project collection")
            return self._desk.restore(trash_id)