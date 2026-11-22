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
from datetime import datetime, timedelta, timezone
import hashlib
import json
import mimetypes
from threading import Lock
from typing import IO, Any
from uuid import uuid4
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher

from ..domain import (
    ProjectCard, SpacePath, context_path, parse_project_card, parse_space_path,
    render_project_card,
)
from ..domain.paths import PROJECT_CARD
from .archive import read_archive, write_archive
from .ports import SpaceFolder, SpaceProjects, SpaceTeam, SpaceWork

FORMAT = "oc.space/v1"
_VIEW_BYTES = 2 * 1024 * 1024
_FILE_BYTES = 8 * 1024 * 1024
_STAGED_SECONDS = 1800
# What an import does not do, said with every preview (01-12).
_IMPORT_LIMITS = (
    "已有项目的卡片（project.md）不改，只导入它们的文件。",
    "任务记录（work/）不导入。",
    "Agent 自述（agents/）不导入：每个 Agent 连上后自己重写它的自述。",
    "这份预览 30 分钟内有效，OC 重启后要重新预览。",
)


def _digest(data: bytes) -> str:
    """The Project Resource wire etag (bare SHA-256 hex) of some bytes."""
    return hashlib.sha256(data).hexdigest()


def _etag(value: str | None) -> str | None:
    return None if value is None else value.removeprefix("sha256:")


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
        for item in self.folder.list(where.path):
            if item["name"].startswith(".") or (not where.rest and item["name"] == "work"):
                continue
            child = parse_space_path(f"{where.path}/{item['name']}")
            entries.append({**item, "path": child.path, "editable": child.editable, "area": "projects"})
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
            if where.rest == PROJECT_CARD:
                data = render_project_card(_card(row))
                return {"path": where.path, "area": "projects", "editable": False,
                        "etag": _digest(data), **_content_view(where.path, data, size=len(data))}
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
        latest = self.history.latest(where.path)
        if latest is None or (latest.get("op") in ("trash", "move") and latest.get("path") == where.path):
            return
        try:
            value = self.folder.read(where.path, byte_budget=_FILE_BYTES)
        except (FileNotFoundError, IsADirectoryError):
            return
        if value["truncated"] or latest.get("after") == value["etag"]:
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
        rows, next_cursor = self.history.entries(prefix=where.path, limit=limit, cursor=cursor)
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
        digest = entry.get("after") or entry.get("before")
        if not digest:
            raise ValueError("this history entry keeps no file content")
        path = str(entry.get("target") or entry["path"]) if entry.get("after") else str(entry["path"])
        where = parse_space_path(path)
        if where.area != "projects" or where.slug is None or not where.rest:
            raise PermissionError("only Project files are restored here")
        data = self.history.content(digest)
        try:
            current = self.folder.read(where.path, byte_budget=_FILE_BYTES)
            etag = _etag(current["etag"])
            if not current["truncated"] and current["data"] == data:
                return {"path": where.path, "restored_from": entry_id, "changed": False}
        except FileNotFoundError:
            etag = None
        self.projects.upload(where.slug, context_path(where.rest), data, etag)
        emit_change(self.changes, "space", where.path)
        return {"path": where.path, "restored_from": entry_id, "changed": True}

    # -- export --------------------------------------------------------------

    def export(self, *, include_history: bool = False) -> IO[bytes]:
        """The whole space as a zip (administrator only)."""
        self.authorize_admin()
        team = self._team_files()
        rows = sorted(self.projects.visible(), key=lambda r: str(r["slug"]))
        manifest = {"format": FORMAT, "exported_at": self.clock(), "oc_version": self.oc_version,
                    "projects": [str(row["slug"]) for row in rows], "includes_history": include_history,
                    "team_files": len(team)}

        def files():
            yield ".oc/manifest.json", (json.dumps(manifest, ensure_ascii=False, indent=2)
                                        + "\n").encode("utf-8")
            for row in rows:
                slug = str(row["slug"])
                yield f"projects/{slug}/{PROJECT_CARD}", render_project_card(_card(row))
                for path in self.folder.walk(f"projects/{slug}"):
                    if path.startswith(f"projects/{slug}/work/"):
                        continue
                    yield path, self._whole(path)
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

        return write_archive(files())

    def _whole(self, path: str) -> bytes:
        value = self.folder.read(path, byte_budget=_FILE_BYTES)
        if value["truncated"]:
            raise ValueError(f"{path} exceeds 8 MiB")
        return bytes(value["data"])

    # -- import --------------------------------------------------------------

    def _plan(self, files: Mapping[str, bytes]) -> dict[str, Any]:
        plan: dict[str, Any] = {"cards": {}, "writes": {}, "team": {}, "work": 0, "agents": 0,
                                "refused": []}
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
                elif where.rest.split("/", 1)[0] == "work":
                    raise ValueError("task records belong to work/")
                else:
                    context_path(where.rest)
                    plan["writes"][path] = data
            except (ValueError, UnicodeDecodeError) as error:
                plan["refused"].append({"path": path, "reason": str(error)[:300]})
        return plan

    def import_preview(self, archive_base64: str) -> dict[str, Any]:
        self.authorize_admin()
        try:
            raw = base64.b64decode(archive_base64, validate=True)
        except (ValueError, TypeError) as error:
            raise ValueError("archive_base64 is not base64") from error
        plan = self._plan(read_archive(raw))
        existing = {str(row["slug"]) for row in self.projects.visible()}
        slugs = {parse_space_path(p).slug for p in plan["writes"]} | set(plan["cards"])
        create = sorted(s for s in slugs if s and s not in existing and s in plan["cards"])
        for slug in sorted(s for s in slugs if s and s not in existing and s not in plan["cards"]):
            plan["refused"].append({"path": f"projects/{slug}/",
                                    "reason": "新项目缺少 project.md，无法创建"})
            plan["writes"] = {p: d for p, d in plan["writes"].items()
                              if parse_space_path(p).slug != slug}
        update = unchanged = 0
        for path, data in plan["writes"].items():
            try:
                current = self.folder.read(path, byte_budget=_FILE_BYTES)
            except FileNotFoundError:
                update += 1
                continue
            if not current["truncated"] and current["data"] == data:
                unchanged += 1
            else:
                update += 1
        team: dict[str, Any] = {"changes": 0, "refused": []}
        if plan["team"]:
            if self.team is None:
                team["refused"].append({"path": "team/", "reason": "团队服务未就绪"})
            else:
                team = self.team.preview(plan["team"])
        import_id = uuid4().hex
        result = {"import_id": import_id,
                  "projects": {"create": create, "update": update, "unchanged": unchanged,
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
                                       {**plan, "create": create})
        return result

    def import_commit(self, import_id: str) -> dict[str, Any]:
        self.authorize_admin()
        with self._lock:
            staged = self._staged.pop(str(import_id), None)
        if staged is None or staged[0] <= datetime.now(timezone.utc):
            raise FileNotFoundError("the import preview expired; preview it again")
        _, owner, plan = staged
        actor = self.actor()
        if owner != actor:
            raise PermissionError("the import preview belongs to another person")
        failed: list[dict[str, str]] = []
        created = 0
        pending = list(plan["create"])
        known = {str(row["slug"]) for row in self.projects.visible()}
        while pending:
            progressed = False
            for slug in list(pending):
                card: ProjectCard = plan["cards"][slug]
                if card.parent and card.parent not in known and card.parent in pending:
                    continue
                changes = card.as_changes()
                if card.parent and card.parent not in known:
                    changes.pop("parent", None)
                try:
                    self.projects.create(slug, changes)
                    known.add(slug)
                    created += 1
                except (ValueError, PermissionError, LookupError) as error:
                    failed.append({"path": f"projects/{slug}/{PROJECT_CARD}", "reason": str(error)[:300]})
                pending.remove(slug)
                progressed = True
            if not progressed:
                for slug in pending:
                    failed.append({"path": f"projects/{slug}/{PROJECT_CARD}", "reason": "上级项目循环引用"})
                break
        written = 0
        for path, data in plan["writes"].items():
            if parse_space_path(path).slug not in known:
                continue
            try:
                if self.folder.write(path, data, actor=actor, op="import")["changed"]:
                    written += 1
                    emit_change(self.changes, "space", path)
            except ValueError as error:
                failed.append({"path": path, "reason": str(error)[:300]})
        revision = None
        if plan["team"] and self.team is not None:
            try:
                revision = self.team.commit(plan["team"]).get("revision")
            except (ValueError, PermissionError) as error:
                failed.append({"path": "team/", "reason": str(error)[:300]})
        return {"projects": {"created": created, "files_written": written},
                "team": {"revision": revision}, "failed": failed}


__all__ = ["FORMAT", "SpaceApplication"]
