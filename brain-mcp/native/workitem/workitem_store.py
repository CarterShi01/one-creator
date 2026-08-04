"""Atomic YAML authority for WorkItem business manifests (ADR 0081)."""

import contextlib
import os
import tempfile
import threading

import yaml

import _repo
from workitem_errors import (
    WorkItemConflict,
    WorkItemCorrupt,
    WorkItemNotFound,
    WorkItemValidationError,
)


IDENTITY_FIELDS = frozenset(("schema_version", "id", "project_ref", "created_by_ref", "created_at"))
_THREAD_LOCKS = {}
_THREAD_LOCKS_GUARD = threading.Lock()


def default_root():
    override = os.environ.get("OC_WORKITEM_ROOT")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    # 实施计划 W6:多家模式下按调用者解析家。默认关时与改造前逐字节相同。
    home = _home_for_caller() or os.environ.get("HERMES_HOME")
    if not home:
        home = os.path.join(_repo.REPO, "hermes-home")
    return os.path.join(os.path.abspath(os.path.expanduser(home)), "projects")


def _home_for_caller():
    """当前调用者的家。多家模式关 → 基础 home;拿不到 → None(调用方退回旧逻辑)。"""
    try:
        import principal_ctx
        import home as _home
        return _home.home_for(principal_ctx.current_or(None))
    except Exception:  # noqa: BLE001
        return None


def _thread_lock(path):
    with _THREAD_LOCKS_GUARD:
        return _THREAD_LOCKS.setdefault(path, threading.RLock())


@contextlib.contextmanager
def _file_lock(path):
    """Cross-process advisory lock, with a process-local guard for threads."""
    local = _thread_lock(path)
    with local:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a+b") as handle:
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                try:
                    yield
                finally:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class WorkItemStore:
    def __init__(self, root=None, contract=None):
        self.root = os.path.abspath(root or default_root())
        self.contract = contract or _repo.workitem_api()

    def _parts(self, workitem_ref):
        try:
            project_ref, workitem_id = self.contract.parse_workitem_ref(workitem_ref)
        except ValueError as error:
            raise WorkItemValidationError(str(error)) from error
        return project_ref[len("project://"):], workitem_id

    def _workitems_dir(self, project_slug):
        return os.path.join(self.root, project_slug, "workitems")

    def _path(self, project_slug, workitem_id):
        return os.path.join(self._workitems_dir(project_slug), workitem_id + ".yaml")

    def _lock_path(self, project_slug):
        return os.path.join(self._workitems_dir(project_slug), ".lock")

    def _validate(self, document):
        errors = self.contract.validation_errors(document)
        if errors:
            raise WorkItemValidationError("; ".join(errors))

    @staticmethod
    def _read_path(path):
        try:
            with open(path, encoding="utf-8") as stream:
                document = yaml.safe_load(stream) or {}
        except OSError as error:
            raise WorkItemNotFound(path) from error
        except yaml.YAMLError as error:
            raise WorkItemCorrupt("invalid YAML: %s" % error) from error
        if not isinstance(document, dict):
            raise WorkItemCorrupt("WorkItem manifest must be an object")
        return document

    @staticmethod
    def _atomic_write(path, document):
        directory = os.path.dirname(path)
        os.makedirs(directory, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(prefix=".workitem-", suffix=".yaml", dir=directory)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
                yaml.safe_dump(document, stream, allow_unicode=True, sort_keys=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def create(self, document):
        self._validate(document)
        ref = self.contract.workitem_ref(document["project_ref"], document["id"])
        project_slug, workitem_id = self._parts(ref)
        path = self._path(project_slug, workitem_id)
        with _file_lock(self._lock_path(project_slug)):
            if os.path.exists(path):
                raise WorkItemConflict("WorkItem already exists")
            self._atomic_write(path, document)
        return dict(document)

    def get(self, workitem_ref):
        project_slug, workitem_id = self._parts(workitem_ref)
        path = self._path(project_slug, workitem_id)
        document = self._read_path(path)
        try:
            self._validate(document)
        except WorkItemValidationError as error:
            raise WorkItemCorrupt(str(error)) from error
        expected_ref = self.contract.workitem_ref(document["project_ref"], document["id"])
        if expected_ref != workitem_ref:
            raise WorkItemCorrupt("manifest identity does not match its path")
        return document

    def get_by_id(self, workitem_id):
        """Resolve one globally unique WorkItem id without guessing its Project."""
        try:
            self.contract.parse_workitem_ref("workitem://lookup/%s" % workitem_id)
        except ValueError as error:
            raise WorkItemValidationError("invalid WorkItem id") from error
        matches = []
        if os.path.isdir(self.root):
            for project_slug in sorted(os.listdir(self.root)):
                path = self._path(project_slug, workitem_id)
                if os.path.isfile(path):
                    matches.append("workitem://%s/%s" % (project_slug, workitem_id))
        if not matches:
            raise WorkItemNotFound(workitem_id)
        if len(matches) > 1:
            raise WorkItemCorrupt("WorkItem id is not globally unique")
        return self.get(matches[0])

    def replace(self, workitem_ref, document, expected_revision):
        project_slug, workitem_id = self._parts(workitem_ref)
        path = self._path(project_slug, workitem_id)
        with _file_lock(self._lock_path(project_slug)):
            current = self._read_path(path)
            if current.get("revision") != expected_revision:
                raise WorkItemConflict("WorkItem revision changed")
            for field in IDENTITY_FIELDS:
                if document.get(field) != current.get(field):
                    raise WorkItemConflict("immutable WorkItem field changed: %s" % field)
            if document.get("revision") != expected_revision + 1:
                raise WorkItemConflict("replacement revision must increment by one")
            self._validate(document)
            expected_ref = self.contract.workitem_ref(document["project_ref"], document["id"])
            if expected_ref != workitem_ref:
                raise WorkItemConflict("replacement identity does not match WorkItem ref")
            self._atomic_write(path, document)
        return dict(document)

    def list(self, project_ref=None):
        project_slug = None
        if project_ref is not None:
            if not isinstance(project_ref, str) or not project_ref.startswith("project://"):
                raise WorkItemValidationError("invalid project_ref")
            try:
                candidate_ref = self.contract.workitem_ref(project_ref, "wi_placeholder")
                project_slug, _unused = self._parts(candidate_ref)
            except (ValueError, WorkItemValidationError) as error:
                raise WorkItemValidationError("invalid project_ref") from error
        project_slugs = [project_slug] if project_slug else (
            sorted(name for name in os.listdir(self.root)
                   if os.path.isdir(os.path.join(self.root, name)))
            if os.path.isdir(self.root) else [])
        items = []
        errors = []
        for slug in project_slugs:
            directory = self._workitems_dir(slug)
            if not os.path.isdir(directory):
                continue
            for filename in sorted(os.listdir(directory)):
                if not filename.startswith("wi_") or not filename.endswith(".yaml"):
                    continue
                ref = "workitem://%s/%s" % (slug, filename[:-5])
                try:
                    items.append(self.get(ref))
                except (WorkItemNotFound, WorkItemCorrupt, WorkItemValidationError) as error:
                    errors.append({"ref": ref, "error": str(error)})
        items.sort(key=lambda item: (item.get("updated_at") or "", item.get("id") or ""), reverse=True)
        return {"items": items, "errors": errors}
