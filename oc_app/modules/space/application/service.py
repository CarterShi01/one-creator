"""The space as one plain folder: browse, history, export and import (ADR 0157).

Physical layout below the shared content root: ``projects/<slug>/...``,
``work/<task>/...``, ``agents/<agent key>/self.md`` and ``.oc/history/``. ``projects/<slug>/project.md`` is the
readable card of the Project row; ``team/`` is the author's Team graph nodes in
the framework directory form. Writes go through their owners: Project content
through the Project owner (rules and authorization stay there), Team through
an ordinary graph transaction; only a space administrator imports or exports.
"""

from __future__ import annotations

import base64
from collections.abc import Callable, Mapping
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import hashlib
import json
import mimetypes
from threading import Lock
from typing import IO, Any
from uuid import uuid4
from urllib.parse import unquote
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher
from oc_app.kernel.failures import RevisionConflict

from ..domain import (
    ProjectCard, SpacePath, context_path, parse_project_card, parse_space_path,
    render_project_card,
)
from ..domain.paths import PROJECT_CARD, history_prefixes
from .archive import read_space_archive, write_space_archive, SPACE_FORMAT
from .ports import SpaceFolder, SpaceProjects, SpaceTeam, SpaceWork

FORMAT = SPACE_FORMAT
_VIEW_BYTES = 2 * 1024 * 1024
_FILE_BYTES = 8 * 1024 * 1024
_STAGED_SECONDS = 1800
# What an import does not do, said with every preview (01-12).
_IMPORT_LIMITS = (
    "已有项目的卡片（project.md）不改，按预览导入材料及分类/来源；被覆盖资源不继承来源的本地认可。",
    "任务记录（work/）不导入；ZIP 不恢复事项、租约或执行现场，不替代正式存储备份。",
    "外来来源与审阅记录保留为来源说明，不授予本地认可。",
    "新项目默认私有；不重放来源空间的公开权限、归档状态或租约。",
    "Agent 自述（agents/）不导入：每个 Agent 连上后自己重写它的自述。",
    "这份预览 30 分钟内有效，OC 重启后要重新预览。",
)


def _digest(data: bytes) -> str:
    """The Project Resource wire etag (bare SHA-256 hex) of some bytes."""
    return hashlib.sha256(data).hexdigest()


def _etag(value: str | None) -> str | None:
    return None if value is None else value.removeprefix("sha256:")


def _import_failure(path: str, error: Exception) -> dict[str, Any]:
    if (isinstance(error, RuntimeError) and not isinstance(error, RevisionConflict)
            and not getattr(error, "committed", False)):
        raise error
    result: dict[str, Any] = {"path": path, "reason": str(error)[:300]}
    if getattr(error, "committed", False):
        result["committed"] = True
    if getattr(error, "error_code", None):
        result["code"] = error.error_code
    return result


def _adopt_metadata_revision(expected: dict[str, dict[str, int]], slug: str, path: str,
                             receipt: dict[str, Any], *, applied: bool) -> None:
    versions = expected.get(slug, {})
    if path not in versions:
        return
    before, after = receipt.get("metadata_before_revision"), receipt.get("metadata_revision")
    if type(before) is not int or type(after) is not int or after < before:
        raise RuntimeError("Project mutation omitted its locked metadata revision receipt")
    if before != versions[path]:
        error = RevisionConflict("Project metadata changed after preview; preview again")
        error.committed = applied
        raise error
    versions[path] = after


def _content_view(path: str, data: bytes, *, size: int, truncated: bool = False) -> dict[str, Any]:
    media = mimetypes.guess_type(path)[0] or ("text/markdown" if path.endswith(".md") else None)
    view: dict[str, Any] = {"size": size, "truncated": truncated}
    try:
        text = data.decode("utf-8")
        if "\x00" in text:
            raise UnicodeDecodeError("utf-8", data, 0, 1, "binary")
    except UnicodeDecodeError:
        view["content_base64"] = base64.b64encode(data).decode("ascii")
        view["media_type"] = media or "application/octet-stream"
    else:
        view["text"] = text
        view["media_type"] = media or "text/plain"
    return view


def _card(row: Mapping[str, Any]) -> ProjectCard:
    return ProjectCard(slug=str(row["slug"]), title=str(row.get("title") or row["slug"]),
                       description=str(row.get("description") or ""),
                       parent=row.get("parent"), types=tuple(row.get("types") or ()),
                       tags=tuple(row.get("tags") or ()), status=str(row.get("status") or "active"),
                       exposure=str(row.get("exposure") or "private"))


def _dir(name: str, path: str, area: str, *, modified_at: str | None = None,
         editable: bool = False) -> dict[str, Any]:
    return {"name": name, "path": path, "kind": "dir", "size": None, "modified_at": modified_at,
            "editable": editable, "area": area}


class SpaceApplication:
    def __init__(self, *, folder: SpaceFolder, history: Any, projects: SpaceProjects,
                 authorize_admin: Callable[[], None], actor: Callable[[], str],
                 clock: Callable[[], str], team: SpaceTeam | None = None,
                 work: SpaceWork | None = None, oc_version: str = "",
                 changes: ChangePublisher | None = None) -> None:
        self.folder, self.history, self.projects = folder, history, projects
        self.authorize_admin, self.actor, self.clock = authorize_admin, actor, clock
        self.team, self.work, self.oc_version = team, work, oc_version
        self.changes = changes
        self._staged: dict[str, tuple[datetime, str, dict[str, Any]]] = {}
        self._lock = Lock()

    # -- browse --------------------------------------------------------------

    def _project_or_missing(self, slug: str) -> dict[str, Any]:
        row = self.projects.project(slug)
        if row is None:
            raise FileNotFoundError(f"projects/{slug}")
        return row

    def _team_files(self) -> dict[str, bytes]:
        return {} if self.team is None else self.team.files()

    def tree(self, path: str = "") -> dict[str, Any]:
        where = parse_space_path(path)
        if where.area is None:
            entries = [_dir("projects", "projects", "projects"), _dir("team", "team", "team"),
                       _dir("work", "work", "work"), _dir("agents", "agents", "agents")]
            return {"path": "", "local_path": self.folder.local_path(), "entries": entries}
        if where.area == "projects":
            return {"path": where.path, "local_path": None, "entries": self._project_entries(where)}
        if where.area == "team":
            return {"path": where.path, "local_path": None, "entries": self._team_entries(where)}
        # work/ and agents/ are read-only records of their owners.
        self.authorize_admin()
        rows = self.folder.list(where.path)
        return {"path": where.path, "local_path": None, "entries": [
            {**row, "path": f"{where.path}/{row['name']}", "editable": False, "area": where.area}
            for row in rows]}

    def _project_entries(self, where: SpacePath) -> list[dict[str, Any]]:
        if where.slug is None:
            return [_dir(str(row["slug"]), f"projects/{row['slug']}", "projects",
                         modified_at=row.get("updated_at"))
                    for row in sorted(self.projects.visible(), key=lambda r: str(r["slug"]))]
        row = self._project_or_missing(where.slug)
        entries: list[dict[str, Any]] = []
        if not where.rest:
            card = render_project_card(_card(row))
            entries.append({"name": PROJECT_CARD, "path": f"{where.path}/{PROJECT_CARD}",
                            "kind": "file", "size": len(card), "modified_at": row.get("updated_at"),
                            "editable": False, "area": "projects"})
        relative = context_path(where.rest) if where.rest else ""
        listing = self.projects.resources(where.slug, relative)
        if listing.get("truncated") or len(listing.get("entries") or []) > 1000:
            raise ValueError("Project folder exceeds the complete Space listing budget")
        prefix = f"project://{where.slug}/context/"
        for item in listing.get("entries") or []:
            ref = str(item.get("ref") or "")
            if not ref.startswith(prefix):
                raise RuntimeError("Project returned a resource outside its scope")
            child_path = unquote(ref[len(prefix):])
            child = parse_space_path(f"projects/{where.slug}/{child_path}")
            modified = item.get("updated_at")
            if type(modified) is int:
                modified = datetime.fromtimestamp(modified / 1_000_000_000, timezone.utc).isoformat(
                    timespec="seconds").replace("+00:00", "Z")
            entries.append({
                "name": item["name"], "path": child.path,
                "kind": "file" if item.get("kind") == "file" else "dir",
                "size": item.get("size", item.get("bytes")),
                "modified_at": modified,
                "editable": child.editable and row.get("status") != "archived",
                "area": "projects",
            })
        return entries

    def _team_entries(self, where: SpacePath) -> list[dict[str, Any]]:
        prefix = f"{where.rest}/" if where.rest else ""
        children: dict[str, dict[str, Any]] = {}
        for path, data in self._team_files().items():
            if not path.startswith(prefix):
                continue
            name, _, more = path[len(prefix):].partition("/")
            full = f"team/{prefix}{name}"
            if more:
                children.setdefault(name, _dir(name, full, "team"))
            else:
                children[name] = {"name": name, "path": full, "kind": "file", "size": len(data),
                                  "modified_at": None, "editable": False, "area": "team"}
        if where.rest and not children and f"{where.rest}" not in self._team_files():
            raise FileNotFoundError(where.path)
        return sorted(children.values(), key=lambda e: (e["kind"] != "dir", e["name"]))

    def file(self, path: str) -> dict[str, Any]:
        where = parse_space_path(path)
        if where.area == "team":
            data = self._team_files().get(where.rest)
            if data is None:
                raise FileNotFoundError(where.path)
            return {"path": where.path, "area": "team", "editable": False, "etag": _digest(data),
                    **_content_view(where.path, data, size=len(data))}
        if where.area == "projects" and where.slug is not None:
            row = self._project_or_missing(where.slug)
            if not where.rest:
                raise IsADirectoryError(where.path)
            if where.rest == PROJECT_CARD:
                data = render_project_card(_card(row))
                return {"path": where.path, "area": "projects", "editable": False,
                        "etag": _digest(data), **_content_view(where.path, data, size=len(data))}
            value = self.projects.resource(where.slug, context_path(where.rest), byte_budget=_VIEW_BYTES)
            return {"path": where.path, "area": where.area,
                    "editable": where.editable and row.get("status") != "archived",
                    "etag": None if value["truncated"] else _etag(value["etag"]),
                    **_content_view(where.path, value["data"], size=value["size"],
                                    truncated=value["truncated"])}
        elif where.area in ("work", "agents"):
            self.authorize_admin()
        else:
            raise IsADirectoryError(where.path)
        value = self.folder.read(where.path, byte_budget=_VIEW_BYTES)
        return {"path": where.path, "area": where.area, "editable": where.editable,
                "etag": None if value["truncated"] else _etag(value["etag"]),
                **_content_view(where.path, value["data"], size=value["size"],
                                truncated=value["truncated"])}

    # -- history -------------------------------------------------------------

    def _authorize_history(self, where: SpacePath) -> None:
        if where.area == "projects" and where.slug is not None:
            self._project_or_missing(where.slug)
        elif where.area != "team":
            self.authorize_admin()

    def _external_change(self, where: SpacePath) -> None:
        """Record a change made outside OC (e.g. in a file manager) when one is seen."""
        if where.area != "projects" or where.slug is None or not where.rest:
            return
        if where.rest == PROJECT_CARD:
            return
        previous = [entry for prefix in history_prefixes(where)
                    if (entry := self.history.latest(prefix)) is not None]
        latest = max(previous, key=lambda row: row.get("version_order", 0), default=None)
        if latest is None or (latest.get("op") in ("trash", "move") and latest.get("path") == where.path):
            return
        try:
            value = self.projects.resource(where.slug, context_path(where.rest), byte_budget=_FILE_BYTES)
        except (FileNotFoundError, IsADirectoryError):
            return
        if value["truncated"] or _etag(latest.get("after")) == _etag(value["etag"]):
            return
        self.history.record(actor="external", op="external", path=where.path, size=value["size"],
                            before=latest.get("after"), after=self.history.keep(value["data"]))

    def history_entries(self, path: str = "", *, limit: int = 50,
                        cursor: str | None = None) -> dict[str, Any]:
        where = parse_space_path(path)
        self._authorize_history(where)
        if where.area == "team":
            entries = [] if self.team is None or cursor else self.team.history(limit=limit)
            return {"entries": entries, "next_cursor": None}
        self._external_change(where)
        pages = [self.history.entries(prefix=prefix, limit=limit, cursor=cursor)
                 for prefix in history_prefixes(where)]
        unique = {row["id"]: row for rows, _ in pages for row in rows}
        ordered = sorted(unique.values(), key=lambda row: (
            str(row["id"]).rsplit(".", 1)[0], int(str(row["id"]).rsplit(".", 1)[1]),
        ), reverse=True)
        rows = ordered[:limit]
        next_cursor = (rows[-1]["id"] if rows and (
            len(ordered) > limit or any(next_page for _, next_page in pages)) else None)
        entries = [{**row, "source": "files"} for row in rows]
        if where.area is None and cursor is None and self.team is not None:
            entries = sorted(entries + self.team.history(limit=limit),
                             key=lambda e: str(e.get("at") or ""), reverse=True)[:limit]
        return {"entries": entries, "next_cursor": next_cursor}

    def _entry(self, entry_id: str) -> dict[str, Any]:
        try:
            entry = self.history.entry(entry_id)
        except KeyError:
            raise FileNotFoundError(f"history entry {entry_id}") from None
        self._authorize_history(parse_space_path(str(entry["path"])))
        return entry

    def version(self, entry_id: str) -> dict[str, Any]:
        entry = self._entry(entry_id)
        digest = entry.get("after") or entry.get("before")
        if not digest:
            raise ValueError("this history entry keeps no file content")
        data = self.history.content(digest)
        path = str(entry.get("target") or entry["path"]) if entry.get("after") else str(entry["path"])
        return {"id": entry_id, "path": path, **_content_view(path, data, size=len(data))}

    def restore(self, entry_id: str) -> dict[str, Any]:
        entry = self._entry(entry_id)
        path = str(entry.get("target") or entry["path"]) if entry.get("after") else str(entry["path"])
        where = parse_space_path(path)
        if where.area != "projects" or where.slug is None or not where.rest:
            raise PermissionError("only Project files are restored here")
        result = self.projects.restore(where.slug, entry_id)
        emit_change(self.changes, "space", where.path)
        return {**result, "path": where.path, "restored_from": entry_id}

    # -- export --------------------------------------------------------------

    def export(self, *, include_history: bool = False) -> IO[bytes]:
        """The whole space as a zip (administrator only)."""
        self.authorize_admin()
        team = self._team_files()
        rows = sorted(self.projects.visible(), key=lambda r: str(r["slug"]))
        manifest: dict[str, Any] = {"format": FORMAT, "exported_at": self.clock(), "oc_version": self.oc_version,
                    "projects": [str(row["slug"]) for row in rows], "includes_history": include_history,
                    "team_files": len(team), "resources": {}, "directories": {},
                    "layout": "oc.project-layout/2"}

        def files():
            for row in rows:
                slug = str(row["slug"])
                snapshot = self.projects.export_resources(slug)
                manifest["resources"][slug] = snapshot["resources"]
                manifest["directories"][slug] = snapshot["directories"]
                yield f"projects/{slug}/{PROJECT_CARD}", render_project_card(_card(row))
                for path, data in sorted(snapshot["files"].items()):
                    yield f"projects/{slug}/{path}", data
            for path, data in sorted(team.items()):
                yield f"team/{path}", data
            cards = {} if self.work is None else self.work.task_cards()
            for task, data in sorted(cards.items()):
                yield f"work/{task}/task.md", data
            for path in self.folder.walk("work"):
                yield path, self._whole(path)
            for path in self.folder.walk("agents"):
                yield path, self._whole(path)
            if include_history:
                for path in self.folder.walk(".oc/history", hidden=True):
                    yield path, self._whole(path)
            yield ".oc/manifest.json", (json.dumps(manifest, ensure_ascii=False, indent=2)
                                        + "\n").encode("utf-8")

        return write_space_archive(files())

    def _whole(self, path: str) -> bytes:
        value = self.folder.read(path, byte_budget=_FILE_BYTES)
        if value["truncated"]:
            raise ValueError(f"{path} exceeds 8 MiB")
        return bytes(value["data"])

    # -- import --------------------------------------------------------------

    def _plan(self, files: Mapping[str, bytes]) -> dict[str, Any]:
        plan: dict[str, Any] = {"cards": {}, "writes": {}, "team": {}, "work": 0, "agents": 0,
                                "refused": [], "directories": {}, "metadata": {}}
        manifest = json.loads(files.get(".oc/manifest.json", b"{}"))
        versioned = manifest.get("format") == FORMAT
        collisions: set[str] = set()
        for path, data in sorted(files.items()):
            area = path.split("/", 1)[0]
            if area == ".oc":
                continue
            if area == "work":
                plan["work"] += 1
                continue
            if area == "agents":
                # An Agent's self-description is its own record; it rewrites it when it connects.
                plan["agents"] += 1
                continue
            if area == "team":
                plan["team"][path[len("team/"):]] = data
                continue
            try:
                where = parse_space_path(path)
                if where.area != "projects" or where.slug is None or not where.rest:
                    raise ValueError("not a Project file")
                if where.rest == PROJECT_CARD:
                    plan["cards"][where.slug] = parse_project_card(where.slug, data)
                elif not versioned and where.rest.split("/", 1)[0] == "work":
                    raise ValueError("task records belong to work/")
                else:
                    relative = context_path(where.rest)
                    if not relative or (versioned and relative != where.rest):
                        raise ValueError("versioned Project files must use canonical material paths")
                    canonical = f"projects/{where.slug}/{relative}"
                    if canonical in plan["writes"] or canonical in collisions:
                        plan["writes"].pop(canonical, None)
                        collisions.add(canonical)
                        raise ValueError("multiple archive paths name the same Project material")
                    plan["writes"][canonical] = data
            except (ValueError, UnicodeDecodeError) as error:
                plan["refused"].append({"path": path, "reason": str(error)[:300]})
        if versioned:
            if manifest.get("layout") != "oc.project-layout/2":
                raise ValueError("unsupported Project layout in Space archive")
            for key in ("resources", "directories"):
                if not isinstance(manifest.get(key), dict):
                    raise ValueError(f"Space manifest requires a {key} map")
            for slug, paths in manifest["directories"].items():
                subject = parse_space_path(f"projects/{slug}/{PROJECT_CARD}")
                if subject.slug != slug or subject.rest != PROJECT_CARD:
                    raise ValueError("invalid Project slug in directory manifest")
                if not isinstance(paths, list):
                    raise ValueError("Project directories must be an array")
                accepted = set()
                for path in paths:
                    if not isinstance(path, str) or not path or context_path(path) != path:
                        raise ValueError("Project directory is not a canonical material path")
                    accepted.add(path)
                plan["directories"][slug] = sorted(accepted, key=lambda p: (p.count("/"), p))
            for slug, resources in manifest["resources"].items():
                subject = parse_space_path(f"projects/{slug}/{PROJECT_CARD}")
                if subject.slug != slug or subject.rest != PROJECT_CARD:
                    raise ValueError("invalid Project slug in resource manifest")
                if not isinstance(resources, dict):
                    raise ValueError("Project resource metadata must be a path map")
                accepted = {}
                for path, metadata in resources.items():
                    if not isinstance(path, str) or not path or context_path(path) != path or not isinstance(metadata, dict):
                        raise ValueError("Project resource metadata is not canonical")
                    if (f"projects/{slug}/{path}" not in plan["writes"]
                            and path not in plan["directories"].get(slug, ())):
                        raise ValueError("Project metadata has no corresponding material or directory")
                    accepted[path] = metadata
                plan["metadata"][slug] = accepted
        return plan

    def import_preview(self, archive_base64: str) -> dict[str, Any]:
        self.authorize_admin()
        try:
            raw = base64.b64decode(archive_base64, validate=True)
        except (ValueError, TypeError) as error:
            raise ValueError("archive_base64 is not base64") from error
        plan = self._plan(read_space_archive(raw))
        existing = {str(row["slug"]): row for row in self.projects.visible()}
        slugs = ({parse_space_path(p).slug for p in plan["writes"]} | set(plan["cards"])
                 | set(plan["directories"]) | set(plan["metadata"]))
        candidates = {s for s in slugs if s and s not in existing and s in plan["cards"]}
        children: dict[str, list[str]] = defaultdict(list)
        ready = deque()
        for slug in sorted(candidates):
            parent = plan["cards"][slug].parent
            if not parent or parent in existing:
                ready.append(slug)
            elif parent in candidates:
                children[parent].append(slug)
        create = []
        while ready:
            slug = ready.popleft()
            create.append(slug)
            ready.extend(children[slug])
        allowed = set(create) | {s for s, row in existing.items() if row.get("status") != "archived"}
        for slug in sorted(s for s in slugs if s and s not in allowed):
            reason = ("目标项目已归档" if slug in existing else
                      "新项目缺少卡片、上级项目缺失或形成循环，无法创建")
            plan["refused"].append({"path": f"projects/{slug}/", "reason": reason})
        plan["writes"] = {p: d for p, d in plan["writes"].items()
                          if parse_space_path(p).slug in allowed}
        for key in ("directories", "metadata"):
            plan[key] = {s: value for s, value in plan[key].items() if s in allowed}
        plan["expected_etags"] = {}
        plan["expected_metadata"] = {}
        update = unchanged = 0
        for path, data in plan["writes"].items():
            where = parse_space_path(path)
            try:
                current = (self.projects.resource(where.slug, where.rest, byte_budget=_FILE_BYTES)
                           if where.slug in existing else None)
            except FileNotFoundError:
                current = None
            plan["expected_etags"][path] = None if current is None else _etag(current["etag"])
            if current is not None and not current["truncated"] and current["data"] == data:
                unchanged += 1
            else:
                update += 1
        metadata_preview = []
        metadata_count = 0
        for slug, metadata in plan["metadata"].items():
            plan["expected_metadata"][slug] = {}
            for path, incoming in metadata.items():
                current = None
                if slug in existing:
                    try:
                        current = self.projects.metadata(slug, path)
                    except FileNotFoundError:
                        pass
                plan["expected_metadata"][slug][path] = 0 if current is None else current["revision"]
                metadata_count += 1
                if len(metadata_preview) < 128:
                    metadata_preview.append({
                        "path": f"projects/{slug}/{path}",
                        "before": {"doc_type": (current or {}).get("doc_type"),
                                   "tags": (current or {}).get("tags", []),
                                   "curated": bool((current or {}).get("curation"))},
                        "after": {"doc_type": incoming.get("doc_type"),
                                  "tags": incoming.get("tags", []), "curated": False},
                    })
        team: dict[str, Any] = {"changes": 0, "refused": []}
        if plan["team"]:
            if self.team is None:
                team["refused"].append({"path": "team/", "reason": "团队服务未就绪"})
            else:
                team = self.team.preview(plan["team"])
                if not team.get("refused") and not isinstance(team.get("version"), dict):
                    raise RuntimeError("Team import preview did not provide its exact base version")
        import_id = uuid4().hex
        result = {"import_id": import_id,
                  "projects": {"create": sorted(create), "update": update, "unchanged": unchanged,
                               "directories": sum(len(paths) for paths in plan["directories"].values()),
                               "metadata": sum(len(rows) for rows in plan["metadata"].values()),
                               "metadata_preview": metadata_preview,
                               "metadata_preview_truncated": metadata_count > len(metadata_preview),
                               "refused": plan["refused"]},
                  "team": team, "work": {"skipped": plan["work"]},
                  "agents": {"skipped": plan["agents"]},
                  "limits": list(_IMPORT_LIMITS)}
        with self._lock:
            now = datetime.now(timezone.utc)
            self._staged = {k: v for k, v in self._staged.items() if v[0] > now}
            while len(self._staged) >= 3:
                self._staged.pop(next(iter(self._staged)))
            self._staged[import_id] = (now + timedelta(seconds=_STAGED_SECONDS), self.actor(),
                                       {**plan, "create": create, "team_preview": team,
                                        "source_digest": _digest(raw)})
        return result

    def import_commit(self, import_id: str) -> dict[str, Any]:
        self.authorize_admin()
        actor = self.actor()
        with self._lock:
            staged = self._staged.get(str(import_id))
            if staged is None or staged[0] <= datetime.now(timezone.utc):
                self._staged.pop(str(import_id), None)
                raise FileNotFoundError("the import preview expired; preview it again")
            if staged[1] != actor:
                raise PermissionError("the import preview belongs to another person")
            self._staged.pop(str(import_id))
        plan = staged[2]
        failed: list[dict[str, Any]] = []
        created = 0
        known = {str(row["slug"]) for row in self.projects.visible()}
        for slug in plan["create"]:
            card: ProjectCard = plan["cards"][slug]
            try:
                if slug in known:
                    known.remove(slug)
                    raise RevisionConflict("Project appeared after preview; preview again")
                if card.parent and card.parent not in known:
                    raise ValueError("parent Project was not created")
                changes = {**card.as_changes(), "exposure": "private"}
                self.projects.create(slug, changes)
                known.add(slug)
                created += 1
            except (ValueError, PermissionError, LookupError, RuntimeError) as error:
                failed.append(_import_failure(f"projects/{slug}/{PROJECT_CARD}", error))
        blocked: set[str] = set()
        for slug, directories in plan["directories"].items():
            if slug not in known:
                continue
            for path in directories:
                try:
                    try:
                        receipt = self.projects.mkdir(slug, path)
                    except FileExistsError:
                        self.projects.resources(slug, path)
                        current = self.projects.metadata(slug, path)
                        receipt = {"metadata_before_revision": current["revision"],
                                   "metadata_revision": current["revision"]}
                    _adopt_metadata_revision(plan["expected_metadata"], slug, path, receipt,
                                             applied=bool(receipt.get("created") or receipt.get("metadata_changed")))
                except (ValueError, PermissionError, OSError, RuntimeError) as error:
                    full = f"projects/{slug}/{path}"
                    blocked.add(full)
                    failed.append(_import_failure(full, error))
        written = 0
        for path, data in plan["writes"].items():
            where = parse_space_path(path)
            if where.slug not in known:
                failed.append({"path": path, "reason": "target Project was not created"})
                continue
            try:
                try:
                    current = self.projects.resource(where.slug, where.rest, byte_budget=_FILE_BYTES)
                except FileNotFoundError:
                    current = None
                etag = None if current is None else _etag(current["etag"])
                if etag != plan["expected_etags"][path]:
                    raise RevisionConflict("Project file changed after preview; preview again")
                if current is None or current["truncated"] or current["data"] != data:
                    receipt = self.projects.upload(where.slug, where.rest, data, etag)
                    written += 1
                    emit_change(self.changes, "space", path)
                    _adopt_metadata_revision(plan["expected_metadata"], where.slug, where.rest,
                                             receipt, applied=True)
            except (ValueError, PermissionError, OSError, RuntimeError) as error:
                blocked.add(path)
                failed.append(_import_failure(path, error))
        for slug, resources in plan["metadata"].items():
            if slug not in known:
                continue
            try:
                approved = {}
                for path, metadata in resources.items():
                    parts = f"projects/{slug}/{path}".split("/")
                    if not any("/".join(parts[:end]) in blocked for end in range(3, len(parts) + 1)):
                        approved[path] = metadata
                if not approved:
                    continue
                self.projects.import_metadata(
                    slug, approved, {
                        "ref": f"space-archive://{plan['source_digest']}",
                        "digest": plan["source_digest"],
                        "etags": {path: _digest(plan["writes"][f"projects/{slug}/{path}"])
                                  for path in approved if f"projects/{slug}/{path}" in plan["writes"]},
                    },
                    expected_revisions={path: plan["expected_metadata"][slug][path] for path in approved},
                )
            except (ValueError, PermissionError, OSError, RuntimeError) as error:
                failed.append(_import_failure(f"projects/{slug}/", error))
        revision = None
        if plan["team"] and self.team is not None and not plan["team_preview"].get("refused"):
            try:
                revision = self.team.commit(
                    plan["team"], expected_version=plan["team_preview"]["version"],
                ).get("revision")
            except (ValueError, PermissionError, RuntimeError) as error:
                failed.append(_import_failure("team/", error))
        elif plan["team"]:
            failed.extend(plan["team_preview"].get("refused") or [
                {"path": "team/", "reason": "Team service is unavailable"},
            ])
        return {"projects": {"created": created, "files_written": written},
                "team": {"revision": revision}, "failed": failed, "complete": not failed,
                "refused": plan["refused"]}


__all__ = ["FORMAT", "SpaceApplication"]
