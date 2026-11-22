"""Atomic Project Resource file operations over the selected content store."""

from contextlib import contextmanager
import hashlib
import json
import mimetypes
from typing import Any

from storage import FileConflict, FileTooLarge, UnsafePath, normalize_relative_path
from storage.api import validate_scope_value


def _visible(path, *, allow_root=False):
    relative = normalize_relative_path(path, allow_root=allow_root)
    if any(part.startswith(".") for part in relative.split("/")):
        raise UnsafePath("hidden Project Resource paths are forbidden")
    return relative


class ProjectResourceError(RuntimeError):
    """Project Resource state is corrupt or its committed audit failed."""


class ProjectResourceConflict(FileConflict):
    """Optimistic concurrency or no-overwrite constraint failed."""


class ProjectResourceLimit(ValueError):
    """A bounded Project Resource operation exceeded its limit."""


class ProjectResourceTypeError(ValueError):
    """The path kind does not support the requested operation."""


class ProjectResourceAuditError(ProjectResourceError):
    committed = True


class ProjectFilesFactory:
    def __init__(self, store: Any, quota_bytes: int = 10 * 1024**3, history=None):
        if store.prefix:
            raise ValueError("Project Resources require the shared root Store")
        self.store = store
        if type(quota_bytes) is not int or quota_bytes <= 0:
            raise ValueError("quota_bytes must be a positive integer")
        self.quota_bytes, self.history = quota_bytes, history

    def for_project(self, principal: str, project: str) -> "ProjectFiles":
        return ProjectFiles(self, principal, project)


class ProjectFiles:
    """A Project tree bound to the authenticated actor performing mutations."""

    def __init__(self, factory: ProjectFilesFactory, principal: str, project: str):
        self.principal = validate_scope_value("principal", principal)
        self.project = validate_scope_value("project", project)
        self.store = factory.store
        self.files = self.store.scope(f"content/projects/{self.project}")
        self.quota_bytes = factory.quota_bytes
        self.max_file_bytes = self.store.max_file_bytes
        self._history = factory.history

    @property
    def root_ref(self):
        return f"project://{self.project}/context"

    def _ref(self, path: str = "") -> str:
        relative = str(path or "").strip("/")
        return self.root_ref + (f"/{relative}" if relative else "")

    def _keep(self, path) -> str | None:
        """Preserve the current bytes of a file for the space change history."""
        return None if self._history is None else self._history.keep_file(self.files, path)

    def _record(self, op, path, **fields):
        if self._history is None:
            return None
        space = f"projects/{self.project}"
        try:
            return self._history.record(actor=self.principal, op=op, path=f"{space}/{path}",
                                 **{k: (f"{space}/{v}" if k == "target" else v)
                                    for k, v in fields.items() if v is not None})
        except Exception as exc:
            error = ProjectResourceAuditError(
                "Project Resource mutation committed but its change history failed"
            )
            raise error from exc

    @contextmanager
    def _errors(self):
        try:
            yield
        except (FileConflict, FileExistsError) as exc:
            raise ProjectResourceConflict(str(exc)) from exc
        except FileTooLarge as exc:
            raise ProjectResourceLimit(str(exc)) from exc
        except (IsADirectoryError, NotADirectoryError) as exc:
            raise ProjectResourceTypeError(str(exc)) from exc

    def _info(self, row):
        return {**row, "ref": self._ref(row["path"]),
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
                        raise ProjectResourceLimit("directory hashing exceeds 64 MiB")
                    row = self.files.stat(current)
            else:
                children = self.files.list(current, hash_content=False, limit=10000)
                if len(children) == 10000 or len(rows) + len(todo) + len(children) > 10000:
                    raise ProjectResourceLimit("Project Resource traversal exceeds 10000 entries")
                todo.extend(child["path"] for child in children)
            rows.append(row)
            if len(rows) > 10000:
                raise ProjectResourceLimit("Project Resource traversal exceeds 10000 entries")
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
                raise ProjectResourceLimit("Project Resource listing exceeds 9999 entries")
            return [self._stat(row["path"]) for row in rows]

    def list_metadata(self, path: str = "", *, limit: int = 200) -> dict:
        path = _visible(path, allow_root=True)
        if type(limit) is not int or not 1 <= limit < 10000:
            raise ValueError("limit must be between 1 and 9999")
        with self._errors(), self.store.locked(shared=True):
            rows = self._children(path, limit=limit + 1)
            entries = [self._info(row) for row in rows[:limit]]
            return dict(ref=self._ref(path), entries=entries,
                        count=len(entries), truncated=len(rows) > limit)

    def read(self, path: str, *, byte_budget: int = 1024 * 1024) -> dict:
        path = _visible(path)
        with self._errors():
            row = self.files.read(path, byte_budget=byte_budget)
        return {**row, "ref": self._ref(path),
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
                hits.append(dict(ref=self._ref(relative), path=relative,
                                 name=relative.rsplit("/", 1)[-1],
                                 snippet=row["abstract"], score=row["score"]))
        return dict(
            query=query.strip(),
            mode=getattr(self.store, "search_mode", "semantic"),
            hits=hits,
            count=len(hits),
        )

    def _usage(self):
        try:
            self.files.stat("", hash_content=False)
        except FileNotFoundError:
            self.store.stat("", hash_content=False)  # missing root is not empty content
            return 0
        # A disappearing descendant must not turn the whole branch into
        # zero usage, even if an unsupported out-of-band writer exists.
        _, size = self._tree("")
        return size

    def write(self, path: str, data, *, expected_etag: str | None = None) -> dict:
        path = _visible(path)
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise TypeError("Project Resource data must be bytes-like")
        data = bytes(data)
        if len(data) > self.max_file_bytes:
            raise ProjectResourceLimit("file exceeds provider max_file_bytes (at most 8 MiB)")
        with self._errors(), self.store.locked():
            try:
                old = self.files.stat(path, hash_content=expected_etag is not None)
            except FileNotFoundError:
                old = None
            if old and old["kind"] != "file":
                raise ProjectResourceTypeError("write target is not a regular file")
            if (old is not None and expected_etag is None) or (
                    expected_etag is not None and (old is None or old["etag"] != expected_etag)):
                raise ProjectResourceConflict("etag mismatch or create target exists")
            if self._usage() - (old["size"] if old else 0) + len(data) > self.quota_bytes:
                raise ProjectResourceLimit("Project Resource quota exceeded")
            before = self._keep(path) if old is not None else None
            result = self._info(self.files.write(path, data, expected_etag=expected_etag,
                                                 create_only=expected_etag is None))
            after = None if self._history is None else self._history.keep(data)
        self._record("write", path, size=len(data), before=before, after=after)
        return result

    def mkdir(self, path: str) -> dict:
        path = _visible(path)
        with self._errors(), self.store.locked():
            self.files.mkdir(path)
            result = self._stat(path)
        self._record("mkdir", path)
        return result

    def move(self, source: str, target: str, *, expected_etag: str) -> dict:
        source, target = _visible(source), _visible(target)
        with self._errors(), self.store.locked():
            current = self._stat(source)
            if current["etag"] != expected_etag:
                raise ProjectResourceConflict("etag mismatch")
            self.files.move(source, target)
            result = self._stat(target)
        self._record("move", source, target=target,
                     after=result["etag"] if result["kind"] == "file" else None)
        return result

    def trash(self, path: str, *, expected_etag: str) -> dict:
        """Delete a file or directory; every removed file's bytes go into the history.

        There is no separate trash: the space change history keeps each removed
        file (one ``trash`` entry per file), and restoring is a history restore.
        """
        path = _visible(path)
        with self._errors(), self.store.locked():
            actual = self._stat(path)
            if actual["etag"] != expected_etag:
                raise ProjectResourceConflict("etag mismatch")
            if actual["kind"] == "file":
                removed = [path]
            else:
                rows, _ = self._tree(path)
                removed = sorted(row["path"] for row in rows if row["kind"] == "file")
            kept = [(item, self._keep(item)) for item in removed]
            self.files.delete(path, recursive=actual["kind"] != "file")
        history = []
        for item, before in kept:
            entry = self._record("trash", item, before=before)
            if entry is not None:
                history.append(entry["id"])
        return dict(ref=self._ref(path), etag=actual["etag"], kind=actual["kind"],
                    history=history)


class ProjectContextFiles:
    """ContextTree file capability scoped to one Project collection."""

    def __init__(self, project_files: ProjectFiles, prefix: str):
        self._project_files, self._prefix = project_files, _visible(prefix)
        self._files = project_files.files.scope(self._prefix)

    def _path(self, path):
        return self._prefix + "/" + _visible(path)

    def locked(self, *, shared=False, create=False):
        return self._project_files.store.locked(shared=shared, create=create)

    def list(self, path="", *, hash_content=False, limit=200):
        relative = _visible(path, allow_root=True)
        full = self._prefix + (f"/{relative}" if relative else "")
        rows = self._project_files.list(full)
        result = []
        for row in rows[:limit]:
            path = row["path"][len(self._prefix):].lstrip("/")
            result.append({**row, "path": path, "name": path.rsplit("/", 1)[-1]})
        return result

    def read(self, path, *, byte_budget):
        return self._files.read(_visible(path), byte_budget=byte_budget)

    def write(self, path, data, *, expected_etag=None, create_only=False, max_bytes=None):
        full = self._path(path)
        if max_bytes is not None and len(data) > max_bytes:
            raise FileTooLarge("file exceeds max_bytes")
        with self.locked():
            try:
                current = self._project_files.stat(full)
            except FileNotFoundError:
                current = None
            actual = current["etag"] if current else None
            if (create_only and current is not None) or (expected_etag is not None and actual != expected_etag):
                raise FileConflict("context etag mismatch")
            try:
                return self._project_files.write(
                    full, data,
                    expected_etag=actual if expected_etag is None else expected_etag,
                )
            except ProjectResourceConflict as exc:
                raise FileConflict("context etag mismatch") from exc

    def mkdir(self, path):
        row = self._project_files.mkdir(self._path(path))
        return self._relative(row)

    def move(self, source, target, *, expected_etag):
        row = self._project_files.move(
            self._path(source), self._path(target), expected_etag=expected_etag,
        )
        return self._relative(row)

    def trash(self, path, *, expected_etag):
        return self._project_files.trash(self._path(path), expected_etag=expected_etag)

    def _relative(self, row):
        path = str(row["path"])
        prefix = self._prefix + "/"
        if not path.startswith(prefix):
            raise PermissionError("Project Resource mutation escaped its collection")
        return {**row, "path": path[len(prefix):]}


__all__ = [
    "ProjectContextFiles", "ProjectFiles", "ProjectFilesFactory",
    "ProjectResourceAuditError",
    "ProjectResourceConflict", "ProjectResourceError", "ProjectResourceLimit",
    "ProjectResourceTypeError",
]
