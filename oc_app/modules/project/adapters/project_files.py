"""Atomic Project Resource file operations over the selected content store."""

from __future__ import annotations

from contextlib import contextmanager
import base64
import hashlib
import json
import mimetypes
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from storage import FileConflict, FileTooLarge, UnsafePath, normalize_relative_path
from storage.api import validate_scope_value
from oc_app.kernel.failures import RevisionConflict

from ..domain.resource_metadata import ResourceCuration, ResourceMetadata, ResourceOrigin, ResourceProvenance
from .resource_layout import (
    CanonicalProjectFolder, MIGRATION_PATH, RECOVERY_PATH,
    canonical_legacy_path, resource_path,
)
from .resource_metadata import MetadataIndex, ProjectResourceMetadata, encode


def _visible(path, *, allow_root=False):
    relative = normalize_relative_path(path, allow_root=allow_root)
    if any(part.startswith(".") for part in relative.split("/")):
        raise UnsafePath("hidden Project Resource paths are forbidden")
    return relative


class ProjectResourceError(RuntimeError):
    """Project Resource state is corrupt or its committed audit failed."""


class ProjectResourceConflict(FileConflict, RevisionConflict):
    """Optimistic concurrency or no-overwrite constraint failed."""


class ProjectResourceLimit(ValueError):
    """A bounded Project Resource operation exceeded its limit."""


class ProjectResourceTypeError(ValueError):
    """The path kind does not support the requested operation."""


class ProjectResourceAuditError(ProjectResourceError):
    committed = True
    retry_safe = False

    def __init__(self, message: str, *, operation_id: str | None = None,
                 recovery_id: str | None = None, resource_ref: str | None = None) -> None:
        super().__init__(message)
        self.operation_id, self.recovery_id, self.resource_ref = operation_id, recovery_id, resource_ref


class ProjectResourceVersionUnavailable(FileNotFoundError):
    code = "source_version_unavailable"


def resource_content(path: str, data: bytes, *, ref: str, byte_budget: int,
                     etag: str | None = None) -> dict:
    try:
        text = data.decode("utf-8")
        if "\x00" in text:
            raise UnicodeError("NUL-bearing content is binary")
    except UnicodeError:
        selected = data[:byte_budget // 4 * 3]
        content, encoding = base64.b64encode(selected).decode("ascii"), "base64"
        truncated = len(selected) < len(data)
    else:
        content = data[:byte_budget].decode("utf-8", errors="ignore")
        encoding, truncated = "utf-8", len(content.encode("utf-8")) < len(data)
    return {
        "ref": ref, "kind": "file", "content": content, "encoding": encoding,
        "etag": (etag or hashlib.sha256(data).hexdigest()).removeprefix("sha256:"),
        "bytes": len(data), "content_bytes": len(content.encode("utf-8")),
        "truncated": truncated,
        "mime_type": mimetypes.guess_type(path)[0] or "application/octet-stream",
    }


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
        self._raw_files = self.store.scope(f"content/projects/{self.project}")
        self.files = CanonicalProjectFolder(self._raw_files)
        self.quota_bytes = factory.quota_bytes
        self.max_file_bytes = self.store.max_file_bytes
        self._history = factory.history
        self._metadata = ProjectResourceMetadata(self._raw_files, max_bytes=self.max_file_bytes)

    @property
    def root_ref(self):
        return f"project://{self.project}/context"

    def _ref(self, path: str = "") -> str:
        relative = str(path or "").strip("/")
        return self.root_ref + (f"/{quote(relative, safe='/')}" if relative else "")

    def _keep(self, path) -> str | None:
        """Preserve the current bytes of a file for the space change history."""
        return None if self._history is None else self._history.keep_file(self.files, path)

    @property
    def _operations(self):
        return getattr(self._history, "operations", None)

    def _space_path(self, path):
        physical = path if path == "project-resources.json" else self.files.physical(path)
        return f"projects/{self.project}/{physical}"

    @contextmanager
    def _operation(self, op, path, target=None, *, project_scope=False):
        if self._operations is None:
            yield
            return
        labels = {"write": "更新", "mkdir": "新建目录", "move": "移动", "trash": "删除"}
        with self._operations.owner_call(
            actor=self.principal,
            path=f"projects/{self.project}" if project_scope else self._space_path(path),
            target=self._space_path(target) if target else None,
            intent=f"{labels[op]} {path}",
        ):
            yield

    def _prepare(self, op, path, *, before=None, after=None, before_exists=True,
                 after_exists=True, target=None, kind="file", size=None,
                 projection="file"):
        if self._operations is None:
            return None
        return self._operations.prepare(
            actor=self.principal, op=op, path=self._space_path(path),
            target=self._space_path(target) if target else None,
            before=before, after=after, before_exists=before_exists,
            after_exists=after_exists, kind=kind, size=size,
            projection=projection, resource_ref=self._ref(path),
        )

    def _applied(self, mutation):
        if mutation is None:
            return
        try:
            self._operations.applied(mutation)
        except Exception as exc:
            raise ProjectResourceAuditError(
                "Project Resource committed but its Operation commit evidence failed; do not blindly retry",
                operation_id=mutation["operation_id"], resource_ref=mutation.get("resource_ref"),
            ) from exc

    def _record(self, op, path, *, _mutation=None, _space_source=None,
                _space_target=None, **fields):
        if self._history is None:
            return None
        try:
            evidence = ({"operation_id": _mutation["operation_id"], "mutation_id": _mutation["id"],
                         "version_order": _mutation["version_order"]}
                        if _mutation else {})
            entry = self._history.record(
                actor=self.principal, op=op,
                path=_mutation["path"] if _mutation else (_space_source or self._space_path(path)), **evidence,
                **{k: ((_mutation.get("target") if _mutation else (_space_target or self._space_path(v)))
                        if k == "target" else v)
                   for k, v in fields.items() if v is not None},
            )
            if _mutation is not None:
                self._operations.recorded(_mutation, entry)
            return entry
        except Exception as exc:
            error = ProjectResourceAuditError(
                "Project Resource mutation committed but its change history failed",
                operation_id=_mutation["operation_id"] if _mutation else None,
                resource_ref=self._ref(path),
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
        index, _ = self._metadata.load()
        metadata = self._metadata.get(index, row["path"])
        return {**row, "ref": self._ref(row["path"]),
                "space_path": self._space_path(row["path"]) if row["path"] else f"projects/{self.project}",
                "metadata": metadata.view(etag=str(row.get("etag") or "").removeprefix("sha256:")),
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
        path = resource_path(path, allow_root=True)
        with self._errors(), self.store.locked(shared=True):
            self._ready()
            return self._stat(path)

    def list(self, path: str = "") -> list[dict]:
        path = resource_path(path, allow_root=True)
        with self._errors(), self.store.locked(shared=True):
            self._ready()
            rows = self._children(path)
            if len(rows) == 10000:
                raise ProjectResourceLimit("Project Resource listing exceeds 9999 entries")
            return [self._stat(row["path"]) for row in rows]

    def list_metadata(self, path: str = "", *, limit: int = 200) -> dict:
        path = resource_path(path, allow_root=True)
        if type(limit) is not int or not 1 <= limit < 10000:
            raise ValueError("limit must be between 1 and 9999")
        with self._errors(), self.store.locked(shared=True):
            self._ready()
            rows = self._children(path, limit=limit + 1)
            entries = [self._info(row) for row in rows[:limit]]
            return dict(ref=self._ref(path), entries=entries,
                        count=len(entries), truncated=len(rows) > limit)

    def read(self, path: str, *, byte_budget: int = 1024 * 1024) -> dict:
        path = resource_path(path)
        with self._errors(), self.store.locked(shared=True):
            self._ready()
            row = self.files.read(path, byte_budget=byte_budget)
        return {**row, "ref": self._ref(path),
                "mime_type": mimetypes.guess_type(path)[0] or "application/octet-stream"}

    def read_bytes(self, path: str, *, byte_budget: int = 2_097_152) -> dict:
        if type(byte_budget) is not int or not 0 <= byte_budget <= 8_388_608:
            raise ValueError("byte_budget must be an integer between 0 and 8388608")
        row = self.read(path, byte_budget=byte_budget)
        data = bytes(row["data"])
        if (len(data) > byte_budget or len(data) > row["size"]
                or not row["truncated"] and len(data) != row["size"]):
            raise ProjectResourceError("Project content provider returned incomplete or over-budget bytes")
        return {"data": data, "size": row["size"],
                "etag": row["etag"].removeprefix("sha256:"), "truncated": row["truncated"]}

    def _resource_inventory(self, *, max_entries: int) -> list[dict]:
        pending, inventory = [""], []
        seen: set[str] = set()
        while pending:
            parent = pending.pop()
            for row in self.files.list(parent, hash_content=False, limit=10_000):
                path = resource_path(row["path"])
                if path.casefold() in seen:
                    raise ProjectResourceConflict("Project tree contains colliding canonical paths")
                seen.add(path.casefold())
                inventory.append({**row, "path": path})
                if len(inventory) > max_entries:
                    raise ProjectResourceLimit("Project tree exceeds max_entries")
                if row["kind"] == "directory":
                    pending.append(path)
                elif row["kind"] != "file":
                    raise ProjectResourceTypeError("Project tree contains an unsupported resource kind")
        return inventory

    def export_tree(self, *, max_file_bytes: int = 8_388_608,
                    max_entries: int = 100_000, max_total_bytes: int = 1_073_741_824) -> dict:
        if type(max_file_bytes) is not int or not 1 <= max_file_bytes <= 8_388_608:
            raise ValueError("max_file_bytes must be an integer between 1 and 8388608")
        if type(max_entries) is not int or not 1 <= max_entries <= 100_000:
            raise ValueError("max_entries must be an integer between 1 and 100000")
        if type(max_total_bytes) is not int or not 0 <= max_total_bytes <= 1_073_741_824:
            raise ValueError("max_total_bytes must be an integer between 0 and 1073741824")
        with self._errors(), self.store.locked(shared=True):
            self._ready()
            index, _ = self._metadata.load()
            inventory = self._resource_inventory(max_entries=max_entries)
            total = 0
            for row in inventory:
                if row["kind"] != "file":
                    continue
                if row["size"] > max_file_bytes:
                    raise ProjectResourceLimit(f"Project export file exceeds max_file_bytes: {row['path']}")
                total += row["size"]
                if total > max_total_bytes:
                    raise ProjectResourceLimit("Project export exceeds max_total_bytes")
            files: dict[str, bytes] = {}
            directories: list[str] = []
            resources: dict[str, dict] = {}
            for row in sorted(inventory, key=lambda item: item["path"]):
                path = row["path"]
                metadata = self._metadata.get(index, path)
                if metadata.deleted:
                    raise ProjectResourceConflict(
                        f"Project export found a visible resource with deleted metadata; restore it through the owner: {path}")
                resources[path] = metadata.model_dump(mode="json")
                if row["kind"] == "directory":
                    directories.append(path)
                    continue
                content = self.read_bytes(path, byte_budget=max_file_bytes)
                if content["truncated"]:
                    raise ProjectResourceLimit(f"Project export would truncate a file: {path}")
                if content["size"] != row["size"] or len(content["data"]) != content["size"]:
                    raise ProjectResourceConflict(f"Project export source changed: {path}")
                files[path] = content["data"]
            return {"files": files, "directories": directories, "resources": resources,
                    "layout": "oc.project-layout/2"}

    def import_metadata(self, *, resources: dict, source: dict,
                        expected_revisions: dict[str, int] | None = None) -> dict:
        if not isinstance(resources, dict) or len(resources) > 100_000:
            raise ValueError("resources must be a mapping of at most 100000 canonical paths")
        if not isinstance(source, dict) or set(source) - {"ref", "version", "digest", "etags"}:
            raise ValueError("source requires ref and per-file etags, with optional version/digest")
        origin = ResourceProvenance(
            kind="imported", source_refs=[source.get("ref")],
            source_version=source.get("version"), package_digest=source.get("digest"))
        etags = source.get("etags", {})
        if not isinstance(etags, dict):
            raise ValueError("source.etags must map canonical file paths to exact body etags")
        incoming: dict[str, ResourceMetadata] = {}
        incoming_names: set[str] = set()
        normalized: dict[str, str] = {}
        metadata_bytes = 0
        for path, value in resources.items():
            path = resource_path(path)
            if path.casefold() in incoming_names:
                raise ProjectResourceConflict("import metadata has colliding canonical paths")
            incoming_names.add(path.casefold())
            metadata = ResourceMetadata.model_validate(value)
            if metadata.deleted:
                raise ValueError("import metadata must describe existing, non-deleted resources")
            metadata_bytes += len(encode(metadata.model_dump(mode="json")))
            if metadata_bytes > self.max_file_bytes:
                raise ProjectResourceLimit("Project imported metadata exceeds the provider limit")
            incoming[path] = metadata
        for path, value in etags.items():
            path = resource_path(path)
            if path in normalized or not isinstance(value, str):
                raise ValueError("source.etags must contain unique canonical paths and sha256 etags")
            value = value.removeprefix("sha256:")
            if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
                raise ValueError("source.etags values must be sha256 content etags")
            normalized[path] = value
        approved: dict[str, int] | None = None
        if expected_revisions is not None:
            if not isinstance(expected_revisions, dict) or len(expected_revisions) > 100_000:
                raise ValueError("expected_revisions must map canonical paths to approved metadata revisions")
            approved = {}
            for path, revision in expected_revisions.items():
                path = resource_path(path)
                if path in approved or type(revision) is not int or revision < 0:
                    raise ValueError("expected_revisions values must be nonnegative integer metadata revisions")
                approved[path] = revision
            if set(approved) != set(incoming):
                raise ValueError("expected_revisions must cover exactly the imported metadata paths")
        with self._errors(), self._operation("write", "import-metadata", project_scope=True), self.store.locked():
            self._ready()
            before, metadata_etag = self._metadata.load()
            if approved is not None:
                for path, revision in approved.items():
                    if self._metadata.get(before, path).revision != revision:
                        raise ProjectResourceConflict(f"Project imported metadata revision mismatch: {path}")
            after = before.model_copy(deep=True)
            inventory = {row["path"]: row for row in self._resource_inventory(max_entries=100_000)}
            revisions: dict[str, int] = {}
            changed, expected_files = 0, set()
            for path, metadata in incoming.items():
                if path not in inventory:
                    raise FileNotFoundError(f"Project metadata import target does not exist with that exact spelling: {path}")
                facts = inventory[path]
                file_etag = None
                if facts["kind"] == "file":
                    expected_files.add(path)
                    file_etag = self.files.stat(path, hash_content=True)["etag"].removeprefix("sha256:")
                    if normalized.get(path) != file_etag:
                        raise ProjectResourceConflict(f"Project imported metadata body etag mismatch: {path}")
                elif facts["kind"] != "directory":
                    raise ProjectResourceTypeError("Project metadata import target has an unsupported kind")
                upstream = metadata.provenance.model_dump(mode="json", exclude={"lineage"})
                if metadata.curation is not None:
                    upstream["source_curation"] = metadata.curation.model_dump(mode="json")
                provenance = ResourceProvenance.model_validate({
                    **origin.model_dump(mode="json"), "source_etag": file_etag,
                    "lineage": [ResourceOrigin.model_validate(upstream), *metadata.provenance.lineage],
                })
                current = self._metadata.get(before, path)
                candidate = ResourceMetadata(
                    revision=current.revision, doc_type=metadata.doc_type, tags=metadata.tags,
                    provenance=provenance, curation=None, deleted=False)
                if candidate != current:
                    if approved is None and current.revision != 0:
                        raise ProjectResourceConflict(
                            f"Project destination metadata already exists; use an explicit revisioned update: {path}")
                    candidate.revision += 1
                    after.records[path] = candidate
                    changed += 1
                revisions[path] = candidate.revision
            if set(normalized) != expected_files:
                raise ValueError("source.etags must match exactly the imported file paths")
            if changed:
                plan = self._stage_metadata(
                    before, after, metadata_etag, action="metadata",
                    path=next(iter(incoming)), aggregate=True)
                self._finish_metadata(plan)
            return {"ref": f"project://{self.project}", "imported": changed,
                    "unchanged": len(incoming) - changed, "revisions": revisions,
                    "curation_imported": False}

    def search(self, query: str, path: str = "", *, limit: int = 20) -> dict:
        path = resource_path(path, allow_root=True)
        self.store.require_ready()
        self._ready()
        physical = self.files.physical(path, allow_root=True)
        files = self._raw_files.scope(physical) if physical else self._raw_files
        branch = self.store.config.root_uri + "/" + self._raw_files.prefix + "/"
        hits = []
        with self._errors():
            for row in files.find(query, limit=limit):
                relative = resource_path(canonical_legacy_path(row["uri"][len(branch):]))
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
        path = resource_path(path)
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise TypeError("Project Resource data must be bytes-like")
        data = bytes(data)
        if len(data) > self.max_file_bytes:
            raise ProjectResourceLimit("file exceeds provider max_file_bytes (at most 8 MiB)")
        with self._errors(), self._operation("write", path), self.store.locked():
            self._ready()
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
            # Preserve both immutable versions before the cross-medium business
            # write. A history-object failure must not look like a failed save.
            after = None if self._history is None else self._history.keep(data)
            mutation = self._prepare("write", path, size=len(data), before=before, after=after,
                                     before_exists=old is not None)
            index, metadata_etag = self._metadata.load()
            metadata = index.records.get(path)
            recovery = None
            if metadata is not None and metadata.deleted:
                updated_index = index.model_copy(deep=True)
                updated_index.records[path] = metadata.model_copy(
                    update={"deleted": False, "revision": metadata.revision + 1})
                recovery = self._stage_metadata(
                    index, updated_index, metadata_etag, action="write", path=path,
                    body_etag="sha256:" + hashlib.sha256(data).hexdigest(),
                    mutations=[mutation] if mutation else [],
                )
            result = self._info(self.files.write(path, data, expected_etag=expected_etag,
                                                 create_only=expected_etag is None))
            self._applied(mutation)
            self._record("write", path, size=len(data), before=before, after=after, _mutation=mutation)
            if recovery is not None:
                self._finish_after_body(recovery)
        return result

    def mkdir(self, path: str) -> dict:
        path = resource_path(path)
        with self._errors(), self._operation("mkdir", path), self.store.locked():
            self._ready()
            try:
                existing = self.files.stat(path, hash_content=False)
            except FileNotFoundError:
                existing = None
            mutation = self._prepare("mkdir", path, kind="directory", before_exists=existing is not None)
            index, metadata_etag = self._metadata.load()
            metadata = index.records.get(path)
            recovery = None
            if metadata is not None and metadata.deleted:
                updated_index = index.model_copy(deep=True)
                updated_index.records[path] = metadata.model_copy(
                    update={"deleted": False, "revision": metadata.revision + 1})
                recovery = self._stage_metadata(
                    index, updated_index, metadata_etag, action="mkdir", path=path,
                    mutations=[mutation] if mutation else [])
            self.files.mkdir(path)
            self._applied(mutation)
            result = self._stat(path)
            self._record("mkdir", path, _mutation=mutation)
            if recovery is not None:
                self._finish_after_body(recovery)
        return result

    def _directory_version(self, source: str, target: str, rows: list[dict],
                           kept: dict[str, str | None]) -> str | None:
        if self._history is None:
            return None
        if any(value is None for value in kept.values()):
            raise ProjectResourceLimit("directory history requires complete immutable file versions")
        relocate = lambda path: target + path[len(source):]
        snapshot = {
            "schema": "oc.project-directory-history/1", "root": target,
            "directories": sorted(relocate(row["path"]) for row in rows if row["kind"] == "directory"),
            "files": {relocate(path): digest for path, digest in sorted(kept.items())},
        }
        return self._history.keep(encode(snapshot))

    def move(self, source: str, target: str, *, expected_etag: str) -> dict:
        source, target = resource_path(source), resource_path(target)
        if source == target or target.startswith(source + "/"):
            raise ValueError("a Project Resource cannot move into itself")
        with self._errors(), self._operation("move", source, target), self.store.locked():
            self._ready()
            current = self._stat(source)
            if current["etag"] != expected_etag:
                raise ProjectResourceConflict("etag mismatch")
            try:
                self.files.stat(target, hash_content=False)
            except FileNotFoundError:
                pass
            else:
                raise ProjectResourceConflict("Project Resource move target already exists")
            self.files._check_spelling(target)
            items = [(source, self._keep(source) if current["kind"] == "file" else None,
                      current["kind"])]
            rows = [current]
            if current["kind"] == "directory":
                rows, _ = self._tree(source)
                if self._history is not None:
                    items.extend((row["path"], self._keep(row["path"]), "file")
                                 for row in rows if row["kind"] == "file")
                directory_version = self._directory_version(
                    source, target, rows, {path: digest for path, digest, kind in items if kind == "file"})
                items[0] = (source, directory_version, "directory")
            elif self._history is not None and items[0][1] is None:
                raise ProjectResourceLimit("move requires a complete immutable file version")
            prepared = []
            physical_paths = {}
            for path, digest, kind in items:
                destination = target + path[len(source):]
                physical_paths[path] = (self._space_path(path), self._space_path(destination))
                prepared.append((path, destination, digest, self._prepare(
                    "move-directory" if kind == "directory" else "move",
                    path, target=destination, before=None if kind == "directory" else digest,
                    after=digest, kind=kind,
                )))
            index, metadata_etag = self._metadata.load()
            changed = index.model_copy(deep=True)
            metadata_paths = {row["path"] for row in rows} | {
                key for key in index.records if key == source or key.startswith(source + "/")}
            for path in sorted(metadata_paths):
                metadata = self._metadata.get(index, path)
                changed.records[path] = metadata.model_copy(
                    update={"deleted": True, "revision": metadata.revision + 1})
                changed.records[target + path[len(source):]] = metadata.model_copy(
                    update={"revision": metadata.revision + 1})
            recovery = self._stage_metadata(
                index, changed, metadata_etag, action="move", path=source, target=target,
                body_etag=expected_etag, mutations=[row[3] for row in prepared if row[3]],
            )
            self.files.move(source, target)
            for _, _, _, mutation in prepared:
                self._applied(mutation)
            result = self._stat(target)
            for path, destination, digest, mutation in prepared:
                directory = path == source and current["kind"] == "directory"
                self._record("move-directory" if directory else "move", path, target=destination,
                             before=None if directory else digest, after=digest,
                             _mutation=mutation, _space_source=physical_paths[path][0],
                             _space_target=physical_paths[path][1])
            self._finish_after_body(recovery)
        return result

    def trash(self, path: str, *, expected_etag: str) -> dict:
        """Delete a file or directory; every removed file's bytes go into the history.

        There is no separate trash: the space change history keeps each removed
        file (one ``trash`` entry per file), and restoring is a history restore.
        """
        path = resource_path(path)
        with self._errors(), self._operation("trash", path), self.store.locked():
            self._ready()
            actual = self._stat(path)
            if actual["etag"] != expected_etag:
                raise ProjectResourceConflict("etag mismatch")
            if actual["kind"] == "file":
                removed = [path]
                rows = [actual]
            else:
                rows, _ = self._tree(path)
                removed = sorted(row["path"] for row in rows if row["kind"] == "file")
            kept = [(item, self._keep(item)) for item in removed]
            if self._history is not None and any(before is None for _, before in kept):
                raise ProjectResourceLimit("recycling requires complete immutable file versions")
            directory_version = (self._directory_version(path, path, rows, dict(kept))
                                 if actual["kind"] == "directory" else None)
            prepared = [(item, before, "file", self._prepare(
                "trash", item, before=before, after_exists=False,
            )) for item, before in kept]
            if actual["kind"] == "directory" and self._history is not None:
                prepared.append((path, directory_version, "directory", self._prepare(
                    "trash-directory", path, before=directory_version,
                    kind="directory", after_exists=False,
                )))
            index, metadata_etag = self._metadata.load()
            changed = index.model_copy(deep=True)
            for item in {row["path"] for row in rows} | {
                    key for key in index.records if key == path or key.startswith(path + "/")}:
                metadata = self._metadata.get(index, item)
                changed.records[item] = metadata.model_copy(
                    update={"deleted": True, "revision": metadata.revision + 1})
            recovery = self._stage_metadata(
                index, changed, metadata_etag, action="trash", path=path,
                body_etag=expected_etag, mutations=[row[3] for row in prepared if row[3]],
            )
            physical_paths = {item: self._space_path(item) for item, _, _, _ in prepared}
            self.files.delete(path, recursive=actual["kind"] != "file")
            for _, _, _, mutation in prepared:
                self._applied(mutation)
            history, directory_history = [], []
            for item, before, kind, mutation in prepared:
                entry = self._record("trash-directory" if kind == "directory" else "trash",
                                     item, before=before, _mutation=mutation,
                                     _space_source=physical_paths[item])
                if entry is not None and kind == "file":
                    history.append(entry["id"])
                elif entry is not None:
                    directory_history.append(entry["id"])
            self._finish_after_body(recovery)
        return dict(ref=self._ref(path), etag=actual["etag"], kind=actual["kind"],
                    history=history,
                    directory_history=directory_history,
                    directories=sorted((row["path"] for row in rows if row["kind"] == "directory"),
                                       key=lambda item: (item.count("/"), item)))

    def restore_history(self, entry_id: str) -> dict:
        if self._history is None:
            raise RuntimeError("Project file history is not configured")
        with self._errors(), self.store.locked():
            self._ready()
            try:
                entry = self._history.entry(entry_id)
            except KeyError as error:
                raise FileNotFoundError("Project history entry not found") from error
            physical = ((entry.get("target") or entry.get("path"))
                        if entry.get("after") else entry.get("path"))
            prefix = f"projects/{self.project}/"
            if not isinstance(physical, str) or not physical.startswith(prefix):
                raise PermissionError("history entry belongs to another Project or owner")
            root = resource_path(canonical_legacy_path(physical[len(prefix):]))
            digest = entry.get("after") or entry.get("before")
            if digest is not None and not isinstance(digest, str):
                raise ProjectResourceError("invalid Project history content digest")
            directory_entry = entry["op"] in {"trash-directory", "move-directory"}
            files: dict[str, bytes] = {}
            directories: set[str] = set()
            if directory_entry:
                if not digest:
                    raise ProjectResourceVersionUnavailable("source_version_unavailable")
                snapshot = json.loads(self._history.content(digest))
                if (not isinstance(snapshot, dict)
                        or set(snapshot) != {"schema", "root", "directories", "files"}
                        or snapshot["schema"] != "oc.project-directory-history/1"
                        or snapshot["root"] != root
                        or not isinstance(snapshot["directories"], list)
                        or not isinstance(snapshot["files"], dict)
                        or len(snapshot["directories"]) + len(snapshot["files"]) > 10_000):
                    raise ProjectResourceError("invalid Project directory history version")
                for path in snapshot["directories"]:
                    path = resource_path(path)
                    if path != root and not path.startswith(root + "/"):
                        raise ProjectResourceError("directory history escaped its recorded resource")
                    directories.add(path)
                if root not in directories or len(directories) != len(snapshot["directories"]):
                    raise ProjectResourceError("invalid or duplicate directory history paths")
                total = 0
                for path, version in snapshot["files"].items():
                    path = resource_path(path)
                    if not path.startswith(root + "/") or path in files or not isinstance(version, str):
                        raise ProjectResourceError("directory history escaped or duplicated a file")
                    data = self._history.content(version)
                    total += len(data)
                    if total > 64 * 1024**2:
                        raise ProjectResourceLimit("directory history restoration exceeds 64 MiB")
                    files[path] = data
            elif digest:
                files[root] = self._history.content(digest)
            elif entry["op"] == "mkdir":
                directories.add(root)
            else:
                raise ProjectResourceVersionUnavailable(
                    "source_version_unavailable: no complete file or explicit directory version")
            for path in [*directories, *files]:
                parts = path.split("/")
                directories.update("/".join(parts[:index]) for index in range(1, len(parts)))
            if set(files) & directories:
                raise ProjectResourceConflict("history version contains a file/directory collision")
            all_paths = [*directories, *files]
            if len(all_paths) > 10_000:
                raise ProjectResourceLimit("history restoration exceeds 10000 entries including ancestors")
            if len({path.casefold() for path in all_paths}) != len(all_paths):
                raise ProjectResourceConflict("history version contains a case-insensitive path collision")
            index, _ = self._metadata.load()
            mkdirs, writes = [], []
            delta, mutation_count = 0, 0
            for path in sorted(all_paths, key=lambda value: (value.count("/"), value)):
                self.files._check_spelling(path)
                try:
                    current = self.files.stat(path, hash_content=path in files)
                except FileNotFoundError:
                    current = None
                wanted_kind = "file" if path in files else "directory"
                if current is not None and current["kind"] != wanted_kind:
                    raise ProjectResourceConflict(f"history restore target has another kind: {path}")
                metadata = self._metadata.get(index, path)
                if wanted_kind == "directory":
                    if current is None or metadata.deleted:
                        mkdirs.append(path)
                        mutation_count += 2 if metadata.deleted else 1
                    continue
                data = files[path]
                if len(data) > self.max_file_bytes:
                    raise ProjectResourceLimit("history restore file exceeds the provider limit")
                expected = current["etag"] if current else None
                if expected != "sha256:" + hashlib.sha256(data).hexdigest() or metadata.deleted:
                    writes.append((path, data, expected))
                    mutation_count += 2 if metadata.deleted else 1
                    delta += len(data) - (current["size"] if current else 0)
            if writes and self._usage() + delta > self.quota_bytes:
                raise ProjectResourceLimit("history restoration exceeds the Project quota")
            if self._operations is not None:
                from oc_app.platform.operation_history import MAX_MUTATIONS
                if mutation_count > MAX_MUTATIONS:
                    raise ProjectResourceLimit("history restoration exceeds one Operation; restore individual file entries")
            committed = False
            if mkdirs or writes:
                with self._operation("write", "restore-history", project_scope=True):
                    try:
                        for path in mkdirs:
                            self.mkdir(path)
                            committed = True
                        for path, data, expected in writes:
                            self.write(path, data, expected_etag=expected)
                            committed = True
                    except ProjectResourceAuditError:
                        raise
                    except (OSError, ValueError, RuntimeError) as error:
                        if committed or getattr(error, "committed", False):
                            from oc_app.platform.operation_context import current_operation
                            operation = current_operation()
                            raise ProjectResourceAuditError(
                                "Project history restoration is partial; inspect owner state before retrying",
                                operation_id=operation.operation_id if operation is not None else None,
                                resource_ref=self._ref(root)) from error
                        raise
            return {"ref": self._ref(root), "path": self._space_path(root),
                    "restored_from": entry_id, "changed": committed,
                    "directories": len(mkdirs), "files": len(writes)}

    def _ready(self) -> None:
        for path, label in ((RECOVERY_PATH, "resource metadata"), (MIGRATION_PATH, "layout migration")):
            try:
                self._raw_files.stat(path, hash_content=False)
            except FileNotFoundError:
                continue
            raise ProjectResourceError(f"Project {label} recovery is pending; inspect resource_recovery_status")

    def _stage_metadata(self, before: MetadataIndex, after: MetadataIndex,
                        expected_etag: str | None, *, action: str, path: str,
                        body_etag: str | None = None, target: str | None = None,
                        mutations: list[dict] | None = None, aggregate: bool = False) -> dict:
        if len(self._metadata.body(after)) > self.max_file_bytes:
            raise ProjectResourceLimit("Project resource metadata index exceeds the provider limit")
        changed_paths = {key for key in before.records.keys() | after.records.keys()
                         if before.records.get(key) != after.records.get(key)}
        before_bytes = self._metadata.body(MetadataIndex(
            records={key: before.records[key] for key in changed_paths if key in before.records}))
        after_bytes = self._metadata.body(MetadataIndex(
            records={key: after.records[key] for key in changed_paths if key in after.records}))
        before_digest = self._history.keep(before_bytes) if self._history is not None else None
        after_digest = self._history.keep(after_bytes) if self._history is not None else None
        evidence_path = (f"projects/{self.project}/project-resources.json" if aggregate
                         else self._space_path(path) + "/project-resources.json")
        mutation = None
        if self._operations is not None:
            mutation = self._operations.prepare(
                actor=self.principal, op="write", path=evidence_path,
                before=before_digest, after=after_digest,
                before_exists=bool(before.records.keys() & changed_paths), after_exists=True,
                kind="metadata", projection="structured", size=len(after_bytes),
                resource_ref=f"project://{self.project}" if aggregate else self._ref(target or path),
            )
        plan = {
            "schema": "oc.project-resource-mutation/1", "id": "prm_" + uuid4().hex,
            "actor": self.principal,
            "action": action, "path": path, "target": target, "body_etag": body_etag,
            "expected_metadata_etag": expected_etag,
            "before": before.model_dump(mode="json", by_alias=True),
            "after": after.model_dump(mode="json", by_alias=True),
            "before_digest": before_digest, "after_digest": after_digest,
            "evidence_path": evidence_path,
            "mutation": mutation, "body_mutations": mutations or [],
        }
        self._raw_files.write(RECOVERY_PATH, encode(plan), create_only=True)
        return plan

    def _history_mutation(self, path: str, mutation_id: str) -> dict | None:
        if self._history is None:
            return None
        cursor = None
        for _ in range(50):
            entries, cursor = self._history.entries(prefix=path, limit=200, cursor=cursor)
            for entry in entries:
                if entry.get("mutation_id") == mutation_id:
                    return entry
            if cursor is None:
                return None
        raise ProjectResourceLimit("Project mutation recovery exceeds 10000 history entries")

    def _finish_metadata(self, plan: dict, *, recovered: bool = False) -> None:
        after = MetadataIndex.model_validate(plan["after"])
        current, current_etag = self._metadata.load()
        if current != after:
            if current_etag != plan["expected_metadata_etag"]:
                raise ProjectResourceAuditError(
                    f"Resource committed but metadata changed; recovery_id={plan['id']}",
                    operation_id=(plan["mutation"] or {}).get("operation_id"), recovery_id=plan["id"],
                    resource_ref=self._ref(plan["target"] or plan["path"]))
            self._metadata.save(after, expected_etag=current_etag)
        mutation = plan["mutation"]
        mutation_id = mutation["id"] if mutation else plan["id"]
        existing = self._history_mutation(plan["evidence_path"], mutation_id)
        if mutation is not None:
            self._applied(mutation)
        if existing is None and self._history is not None:
            try:
                evidence = {"operation_id": mutation["operation_id"],
                            "version_order": mutation["version_order"]} if mutation else {}
                entry = self._history.record(
                    actor=plan["actor"], op="write", path=plan["evidence_path"],
                    before=plan["before_digest"], after=plan["after_digest"],
                    mutation_id=mutation_id, recovered=recovered, **evidence)
                if mutation is not None:
                    self._operations.recorded(mutation, entry)
            except (OSError, ValueError, RuntimeError) as error:
                raise ProjectResourceAuditError(
                    f"Project metadata committed but history is incomplete; recovery_id={plan['id']}",
                    operation_id=(mutation or {}).get("operation_id"), recovery_id=plan["id"],
                    resource_ref=self._ref(plan["target"] or plan["path"]),
                ) from error
        elif existing is not None and mutation is not None:
            self._operations.recorded(mutation, existing)
        self._raw_files.delete(RECOVERY_PATH)

    def _finish_after_body(self, plan: dict) -> None:
        try:
            self._finish_metadata(plan)
        except ProjectResourceAuditError:
            raise
        except (OSError, ValueError, RuntimeError) as error:
            raise ProjectResourceAuditError(
                f"Project Resource committed but metadata is incomplete; recovery_id={plan['id']}",
                operation_id=(plan["mutation"] or {}).get("operation_id"), recovery_id=plan["id"],
                resource_ref=self._ref(plan["target"] or plan["path"]),
            ) from error

    def recovery_status(self) -> dict:
        with self.store.locked(shared=True):
            try:
                row = self._raw_files.read(RECOVERY_PATH, byte_budget=self.max_file_bytes)
            except FileNotFoundError:
                try:
                    row = self._raw_files.read(MIGRATION_PATH, byte_budget=self.max_file_bytes)
                except FileNotFoundError:
                    return {"pending": False}
                if row["truncated"]:
                    raise ProjectResourceError("Project layout recovery journal exceeds its limit")
                state = json.loads(bytes(row["data"]))
                if state.get("schema") != "oc.project-layout-migration/1":
                    raise ProjectResourceError("unknown Project layout recovery journal")
                return {"pending": True, "kind": "layout", "id": state["preview"]["digest"],
                        "action": "apply_resource_layout_migration"}
            if row["truncated"]:
                raise ProjectResourceError("Project resource recovery journal exceeds its limit")
            plan = json.loads(bytes(row["data"]))
            if plan.get("schema") != "oc.project-resource-mutation/1":
                raise ProjectResourceError("unknown Project resource recovery journal")
            return {key: plan[key] for key in ("id", "action", "path", "target")} | {
                "pending": True, "kind": "resource"}

    def repair_metadata(self, recovery_id: str) -> dict:
        """Reconcile the same prepared mutation; never repeat a body move/delete."""
        with self._errors(), self.store.locked():
            row = self._raw_files.read(RECOVERY_PATH, byte_budget=self.max_file_bytes)
            if row["truncated"]:
                raise ProjectResourceError("Project resource recovery journal exceeds its limit")
            plan = json.loads(bytes(row["data"]))
            if plan.get("schema") != "oc.project-resource-mutation/1" or plan.get("id") != recovery_id:
                raise ProjectResourceConflict("Project resource recovery key mismatch")
            if plan.get("actor") != self.principal:
                raise PermissionError("Project resource recovery belongs to another original actor")
            path, target = resource_path(plan["path"]), plan["target"]
            try:
                source = (self.files.stat(path, hash_content=False) if plan["action"] == "metadata"
                          else self._stat(path))
            except FileNotFoundError:
                source = None
            applied = plan["action"] == "metadata"
            if plan["action"] == "move":
                target = resource_path(target)
                try:
                    destination = self._stat(target)
                except FileNotFoundError:
                    destination = None
                applied = source is None and destination is not None and destination["etag"] == plan["body_etag"]
                unmodified = source is not None and source["etag"] == plan["body_etag"] and destination is None
            elif plan["action"] == "trash":
                applied = source is None
                unmodified = source is not None and source["etag"] == plan["body_etag"]
            elif plan["action"] == "write":
                applied = source is not None and source["etag"] == plan["body_etag"]
                unmodified = source is None
            elif plan["action"] == "mkdir":
                applied = source is not None and source["kind"] == "directory"
                unmodified = source is None
            elif plan["action"] == "metadata":
                if source is None:
                    raise ProjectResourceConflict("Project metadata recovery target no longer exists")
                unmodified = False
            else:
                raise ProjectResourceError("unknown Project resource recovery action")
            if not applied:
                if not unmodified:
                    raise ProjectResourceConflict("Project resource recovery body does not match either prepared state")
                self._raw_files.delete(RECOVERY_PATH)
                return {"recovery_id": recovery_id, "status": "not_applied", "retry_safe": True}
            for mutation in plan["body_mutations"]:
                self._applied(mutation)
                existing = self._history_mutation(mutation["path"], mutation["id"])
                if existing is None:
                    entry = self._history.record(
                        actor=self.principal, op=mutation["op"], path=mutation["path"],
                        target=mutation.get("target"), before=mutation.get("before"),
                        after=mutation.get("after"), operation_id=mutation["operation_id"],
                        mutation_id=mutation["id"], version_order=mutation["version_order"],
                        recovered=True,
                    )
                else:
                    entry = existing
                self._operations.recorded(mutation, entry)
            self._finish_metadata(plan, recovered=True)
            return {"recovery_id": recovery_id, "status": "repaired", "retry_safe": False}

    def metadata(self, path: str) -> dict:
        path = resource_path(path)
        with self._errors(), self.store.locked(shared=True):
            self._ready()
            index, _ = self._metadata.load()
            try:
                row = self._stat(path)
            except FileNotFoundError:
                retained = index.records.get(path)
                if retained is None:
                    raise
                if not retained.deleted:
                    raise ProjectResourceConflict("active Project metadata has no current resource; reconcile it")
                row = {"etag": None}
            return {"ref": self._ref(path), "history_path": self._space_path(path) + "/project-resources.json",
                    **self._metadata.get(index, path).view(
                etag=str(row["etag"]).removeprefix("sha256:"))}

    def metadata_revision(self, path: str) -> int:
        path = resource_path(path)
        with self.store.locked(shared=True):
            self._ready()
            index, _ = self._metadata.load()
            return self._metadata.get(index, path).revision

    def update_metadata(self, path: str, *, expected_revision: int, changes: dict,
                        trusted: bool = False) -> dict:
        path = resource_path(path)
        if type(expected_revision) is not int or expected_revision < 0:
            raise ValueError("expected_revision must be a nonnegative metadata revision")
        allowed = {"doc_type", "tags", "provenance"} | ({"curation"} if trusted else set())
        if not changes or set(changes) - allowed:
            raise ValueError("unknown or empty Project Resource metadata changes")
        with self._errors(), self._operation("write", path), self.store.locked():
            self._ready()
            row = self._stat(path)
            index, metadata_etag = self._metadata.load()
            current = self._metadata.get(index, path)
            if current.revision != expected_revision:
                raise ProjectResourceConflict("Project Resource metadata revision mismatch")
            updated = ResourceMetadata.model_validate({
                **current.model_dump(mode="json"), **changes, "deleted": False,
            })
            if not trusted and current.provenance.kind != "local" and updated.provenance != current.provenance:
                raise ValueError("recorded external provenance cannot be replaced by an ordinary metadata edit")
            if updated.curation is not None and "curation" in changes:
                if row["kind"] != "file" or updated.curation.etag != row["etag"].removeprefix("sha256:"):
                    raise ProjectResourceConflict("curation receipt must bind the current exact body etag")
            if updated == current:
                return {"ref": self._ref(path), **current.view(etag=row["etag"].removeprefix("sha256:"))}
            updated.revision += 1
            after = index.model_copy(deep=True)
            after.records[path] = updated
            plan = self._stage_metadata(index, after, metadata_etag, action="metadata", path=path)
            self._finish_metadata(plan)
            return {"ref": self._ref(path), **updated.view(etag=row["etag"].removeprefix("sha256:"))}

    def record_curation(self, path: str, *, receipt_ref: str, etag: str,
                        expected_revision: int, provenance: dict | None = None,
                        doc_type: str | None = None) -> dict:
        receipt = ResourceCuration(receipt_ref=receipt_ref, etag=etag.removeprefix("sha256:"))
        changes: dict[str, Any] = {"curation": receipt.model_dump(mode="json")}
        if provenance is not None:
            changes["provenance"] = ResourceProvenance.model_validate(provenance).model_dump(mode="json")
        if doc_type is not None:
            changes["doc_type"] = doc_type
        return self.update_metadata(
            path, expected_revision=expected_revision, changes=changes, trusted=True,
        )

    def read_version(self, path: str, *, expected_etag: str | None,
                     byte_budget: int) -> dict:
        path = resource_path(path)
        if type(byte_budget) is not int or not 0 <= byte_budget <= 1_048_576:
            raise ValueError("byte_budget must be an integer between 0 and 1048576")
        expected = expected_etag.removeprefix("sha256:") if expected_etag is not None else None
        if expected is not None and (len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected)):
            raise ValueError("expected_etag must be a sha256 content etag")
        with self._errors(), self.store.locked(shared=True):
            self._ready()
            try:
                current = self.files.read(path, byte_budget=self.max_file_bytes)
            except FileNotFoundError:
                if expected is None:
                    raise
                current = None
            if current is not None and (expected is None or current["etag"].removeprefix("sha256:") == expected):
                if current["truncated"]:
                    raise ProjectResourceLimit("selected Project Resource exceeds the complete-read provider limit")
                value = resource_content(path, bytes(current["data"]), ref=self._ref(path),
                                         etag=current["etag"], byte_budget=byte_budget)
                return {**value, "historical": False, "metadata": self.metadata(path)}
            if expected is not None and self._history is not None:
                cursor, locations = None, {path}
                for _ in range(50):
                    rows, cursor = self._history.entries(
                        prefix=f"projects/{self.project}", limit=200, cursor=cursor)
                    for entry in rows:
                        if entry["op"] in {"trash-directory", "move-directory", "mkdir"}:
                            continue
                        prefix = f"projects/{self.project}/"
                        source = canonical_legacy_path(str(entry["path"]).removeprefix(prefix))
                        target = canonical_legacy_path(str(entry.get("target") or "").removeprefix(prefix))
                        if source not in locations and target not in locations:
                            continue
                        if entry["op"] == "move" and target in locations:
                            locations.add(source)
                        if "sha256:" + expected not in (entry.get("before"), entry.get("after")):
                            continue
                        try:
                            data = self._history.content("sha256:" + expected)
                        except FileNotFoundError as error:
                            raise ProjectResourceVersionUnavailable("source_version_unavailable") from error
                        return {**resource_content(path, data, ref=self._ref(path), etag=expected,
                                                   byte_budget=byte_budget), "historical": True}
                    if cursor is None:
                        break
            raise ProjectResourceVersionUnavailable("source_version_unavailable")

    def candidates(self, *, query: str = "", limit: int = 32) -> dict:
        if not isinstance(query, str) or len(query) > 2000 or any(ord(char) < 32 for char in query):
            raise ValueError("query must contain at most 2000 readable characters")
        if type(limit) is not int or not 1 <= limit <= 32:
            raise ValueError("limit must be an integer between 1 and 32")
        query = query.strip().casefold()
        with self._errors(), self.store.locked(shared=True):
            self._ready()
            index, _ = self._metadata.load()
            pending, candidates, scanned = [""], [], 0
            while pending and scanned < 2048:
                path = pending.pop(0)
                rows = self.files.list(path, hash_content=False, limit=min(2049 - scanned, 1000))
                for row in rows:
                    scanned += 1
                    metadata = self._metadata.get(index, row["path"])
                    searchable = " ".join((row["path"], metadata.doc_type or "", *metadata.tags)).casefold()
                    if query and row["kind"] == "directory":
                        pending.append(row["path"])
                    if query and query not in searchable:
                        continue
                    candidates.append({
                        "ref": self._ref(row["path"]), "name": row["name"],
                        "path": row["path"], "kind": row["kind"],
                        "doc_type": metadata.doc_type, "tags": metadata.tags,
                        **({"etag": row["etag"].removeprefix("sha256:")} if row.get("etag") else {}),
                    })
                    if len(candidates) > limit:
                        return {"candidates": candidates[:limit], "truncated": True, "mode": "metadata"}
                if len(rows) >= min(2049 - (scanned - len(rows)), 1000):
                    return {"candidates": candidates, "truncated": True, "mode": "metadata"}
            return {"candidates": candidates, "truncated": bool(pending), "mode": "metadata"}


class ProjectContextFiles:
    """ContextTree file capability scoped to one Project collection."""

    def __init__(self, project_files: ProjectFiles, prefix: str):
        self._project_files, self._prefix = project_files, resource_path(prefix, allow_root=True)

    def _path(self, path):
        relative = resource_path(path)
        return self._prefix + "/" + relative if self._prefix else relative

    def locked(self, *, shared=False, create=False):
        return self._project_files.store.locked(shared=shared, create=create)

    def list(self, path="", *, hash_content=False, limit=200):
        relative = _visible(path, allow_root=True)
        full = "/".join(part for part in (self._prefix, relative) if part)
        rows = self._project_files.list(full)
        result = []
        for row in rows[:limit]:
            path = row["path"][len(self._prefix):].lstrip("/")
            result.append({**row, "path": path, "name": path.rsplit("/", 1)[-1]})
        return result

    def read(self, path, *, byte_budget):
        return self._project_files.read(self._path(path), byte_budget=byte_budget)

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
        prefix = self._prefix + "/" if self._prefix else ""
        if not path.startswith(prefix):
            raise PermissionError("Project Resource mutation escaped its collection")
        return {**row, "path": path[len(prefix):]}


__all__ = [
    "ProjectContextFiles", "ProjectFiles", "ProjectFilesFactory",
    "ProjectResourceAuditError",
    "ProjectResourceConflict", "ProjectResourceError", "ProjectResourceLimit",
    "ProjectResourceTypeError", "ProjectResourceVersionUnavailable", "resource_content",
]
