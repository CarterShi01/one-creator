"""Memory-owned formatting and TaskContext over the shared public Store."""

from datetime import datetime
from urllib.parse import quote

from storage import OpenVikingStore, UnsafePath, normalize_relative_path
from storage.api import validate_scope_value
from oc_app.platform.context_storage import ContextTree
from ..domain import GLOBAL_NAMES, MemoryRef, parse_memory_ref, task_context_ref


class OpenVikingMemoryRepository:
    def __init__(self, store: OpenVikingStore):
        if store.prefix:
            raise ValueError("Memory requires the shared root Store")
        self.store = store

    def _path(self, ref: MemoryRef):
        selected = parse_memory_ref(ref.uri)
        if selected.scope == "global":
            return "content/memory/global/" + selected.name
        return f"content/memory/projects/{selected.name}/memory.md"

    def project_context(self, principal: str, project: str, collection: str) -> ContextTree:
        validate_scope_value("principal", principal)
        if collection != "memory":
            raise ValueError("Memory only owns the memory collection")
        path = self._path(MemoryRef("project", project)).rpartition("/")[0]
        return ContextTree(None, ref_prefix=f"project://{project}/context/memory",
                           files=_VisibleFiles(self.store.scope(path), excluded=("tasks",)))

    def _metadata(self, ref):
        path = self._path(ref)
        try:
            row = self.store.stat(path, hash_content=False)
            size, mtime = row["size"], row["mtime_ns"]
        except FileNotFoundError:
            self.store.stat("", hash_content=False)
            size, mtime = 0, None
        return dict(ref=ref.uri, scope=ref.scope,
                    **{"name" if ref.scope == "global" else "slug": ref.name},
                    bytes=size, mtime_ns=mtime)

    def list_metadata(self, *, projects: list[str] | None = None,
                      include_global: bool = False) -> list[dict]:
        # None is NOT authority to enumerate the mixed-permission parent.
        self.store.require_ready()
        refs = [MemoryRef("global", name) for name in sorted(GLOBAL_NAMES)] if include_global else []
        refs.extend(MemoryRef("project", slug) for slug in sorted(set(projects or ())))
        return [self._metadata(ref) for ref in refs]

    def find(self, query: str, *, projects: list[str], include_global: bool = False,
             limit: int = 20) -> list[dict]:
        self.store.require_ready()
        # Build all scopes before issuing requests; never search memory/projects itself.
        scopes = [("global", None, "content/memory/global")] if include_global else []
        for project in sorted(set(projects)):
            self._path(MemoryRef("project", project))  # same validation as reads
            scopes.append(("project", project, f"content/memory/projects/{project}"))
        hits = []
        for scope, project, prefix in scopes:
            branch = self.store.config.root_uri + "/" + prefix + "/"
            for row in self.store.scope(prefix).find(query, limit=limit):
                path = row["uri"][len(branch):]
                if scope == "global":
                    if path not in GLOBAL_NAMES:
                        continue
                    ref = MemoryRef("global", path).uri
                    hit_scope = "global"
                elif path == "memory.md":
                    ref = MemoryRef("project", project).uri
                    hit_scope = "project"
                elif path.split("/")[0] == "tasks":
                    parts = path.split("/")
                    if len(parts) < 4 or parts[2] != "context":
                        continue
                    try:
                        ContextTree._document("/".join(parts[3:]))
                        ref = task_context_ref(project, parts[1], "/".join(parts[3:]))
                    except ValueError:
                        continue
                    hit_scope = "task"
                else:
                    try:
                        ContextTree._document(path)
                    except ValueError:
                        continue
                    ref = f"project://{project}/context/memory/{quote(path, safe='/')}"
                    hit_scope = "project-context"
                hits.append(dict(ref=ref, name=path.rsplit("/", 1)[-1],
                                 snippet=row["abstract"], score=row["score"], scope=hit_scope,
                                 **({"project": project} if project else {})))
        return sorted(hits, key=lambda hit: (-hit["score"], hit["ref"]))[:limit]

    def read(self, ref: MemoryRef, *, byte_budget: int) -> dict:
        with self.store.locked(shared=True):
            row = self.store.read(self._path(ref), byte_budget=byte_budget)
            return {**self._metadata(ref), "body": row["data"].decode("utf-8", errors="replace"),
                    "truncated": row["truncated"], "returned_bytes": len(row["data"])}

    def _current(self, path):
        try:
            return self.store.read(path, byte_budget=self.store.config.max_file_bytes)
        except FileNotFoundError:
            return None

    def _save_append(self, path, row, addition):
        self.store.write(path, (row["data"] if row else b"") + addition,
                         expected_etag=row["etag"] if row else None, create_only=row is None)

    def append(self, ref: MemoryRef, body: str, *, title: str | None = None) -> dict:
        text = str(body or "").strip()
        if not text:
            raise ValueError("Memory body must not be empty")
        path = self._path(ref)
        stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
        entry = f"\n## {title} ({stamp})\n{text}\n" if title else f"\n- ({stamp}) {text}\n"
        addition = entry.encode("utf-8")
        with self.store.locked():
            self._save_append(path, self._current(path), addition)
            return {**self._metadata(ref), "appended_bytes": len(addition)}

    def append_under_heading(self, ref: MemoryRef, heading: str, entry: str) -> dict:
        path = self._path(ref)
        with self.store.locked():
            row = self._current(path)
            existing = row["data"].decode("utf-8") if row else ""
            if entry in existing:
                return {**self._metadata(ref), "deduped": True, "appended_bytes": 0}
            prefix = "" if heading in existing else "\n" + heading + "\n"
            addition = (prefix + entry + "\n").encode("utf-8")
            self._save_append(path, row, addition)
            return {**self._metadata(ref), "deduped": False, "appended_bytes": len(addition)}


class _VisibleFiles:
    """Hide provider internals; Project Memory cannot bypass Task workflow policy."""

    def __init__(self, files, excluded=()):
        self._files, self._excluded = files, excluded

    def _path(self, path, *, allow_root=False):
        relative = normalize_relative_path(path, allow_root=allow_root)
        if any(p.startswith(".") for p in relative.split("/")):
            raise UnsafePath("hidden context paths are forbidden")
        if relative.split("/")[0] in self._excluded:
            raise PermissionError("Task context must be accessed through Work/Memory Task APIs")
        return relative

    def locked(self, *, create=False, shared=False):
        return self._files.locked(create=create, shared=shared)

    def list(self, path="", *, hash_content=False, limit=200):
        relative = self._path(path, allow_root=True)
        rows = self._files.list(relative, hash_content=hash_content,
                                limit=min(10000, limit + len(self._excluded)))
        return [row for row in rows if row["path"].split("/")[0] not in self._excluded][:limit]

    def read(self, path, *, byte_budget):
        return self._files.read(self._path(path), byte_budget=byte_budget)

    def write(self, path, data, *, expected_etag=None, create_only=False, max_bytes=None):
        return self._files.write(self._path(path), data, expected_etag=expected_etag,
                                 create_only=create_only, max_bytes=max_bytes)


class OpenVikingTaskContextStorage:
    def __init__(self, store: OpenVikingStore):
        if store.prefix:
            raise ValueError("TaskContext requires the shared root Store")
        self.store = store

    def _tree(self, project: str, task_id: str) -> ContextTree:
        ref = task_context_ref(project, task_id)
        files = self.store.scope(f"content/memory/projects/{project}/tasks/{task_id}/context")
        return ContextTree(None, ref_prefix=ref, files=_VisibleFiles(files))

    def list(self, project: str, task_id: str, path: str = "", *, limit: int = 200) -> dict:
        return self._tree(project, task_id).list(path, limit=limit)

    def read(self, project: str, task_id: str, path: str, *, byte_budget: int) -> dict:
        return self._tree(project, task_id).read(path, byte_budget=byte_budget)

    def write(self, project: str, task_id: str, path: str, body: str,
              *, expected_etag: str | None) -> dict:
        return self._tree(project, task_id).write(path, body, expected_etag=expected_etag)

    def append(self, project: str, task_id: str, path: str, body: str, *, title: str | None,
               expected_etag: str | None) -> dict:
        return self._tree(project, task_id).append(path, body, title=title, expected_etag=expected_etag)


__all__ = ["OpenVikingMemoryRepository", "OpenVikingTaskContextStorage"]