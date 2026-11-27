"""Explicit, resumable physical conversion without changing Project URIs."""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING

from storage import UnsafePath

from .resource_layout import (
    CONTROL_NAMES, LAYOUT_PATH, LEGACY_GENRES, MIGRATION_PATH, RECOVERY_PATH,
    canonical_legacy_path,
)
from .resource_metadata import encode
from .project_files import ProjectResourceAuditError, ProjectResourceConflict, ProjectResourceError
from oc_app.platform.operation_history import MAX_MUTATIONS

if TYPE_CHECKING:
    from .project_files import ProjectFiles


class ProjectLayoutMigration:
    def __init__(self, project_files: ProjectFiles) -> None:
        self.owner = project_files
        self.raw = project_files._raw_files

    def _json(self, path: str) -> dict | None:
        try:
            row = self.raw.read(path, byte_budget=self.owner.max_file_bytes)
        except FileNotFoundError:
            return None
        if row["truncated"]:
            raise ProjectResourceError("Project migration state exceeds the provider limit")
        return json.loads(bytes(row["data"]))

    def _save(self, path: str, value: dict) -> None:
        try:
            current = self.raw.stat(path)
        except FileNotFoundError:
            current = None
        self.raw.write(path, encode(value), expected_etag=current["etag"] if current else None,
                       create_only=current is None)

    def _inventory(self, path: str = "") -> list[dict]:
        pending, rows = [path], []
        while pending:
            current = pending.pop()
            if current:
                row = self.raw.stat(current, hash_content=True)
                rows.append({
                    "source": current, "target": canonical_legacy_path(current),
                    "ref": self.owner._ref(canonical_legacy_path(current)),
                    "kind": row["kind"], "bytes": row["size"] if row["kind"] == "file" else 0,
                    "etag": row["etag"] if row["kind"] == "file" else None,
                })
                if row["kind"] == "file":
                    continue
            try:
                children = self.raw.list(current, hash_content=False, limit=10_000)
            except FileNotFoundError:
                if current:
                    raise
                children = []
            if len(children) >= 10_000 or len(rows) + len(pending) + len(children) > 100_000:
                raise ProjectResourceError("Project migration inventory exceeds its explicit inspection limit")
            for child in children:
                if not current and (child["name"].casefold() in CONTROL_NAMES
                                    or child["name"] == ".oc-meta"):
                    continue
                pending.append(child["path"])
        return sorted(rows, key=lambda row: row["source"])

    def preview(self) -> dict:
        with self.owner.store.locked(shared=True):
            pending = self._json(MIGRATION_PATH)
            if pending is not None:
                return {**pending["preview"], "pending": True}
            blockers = []
            try:
                inventory = self._inventory()
            except (UnsafePath, OSError) as error:
                inventory = []
                blockers.append({"path": "", "reason": type(error).__name__, "message": str(error)})
            names: dict[str, str] = {}
            for row in inventory:
                source, target = row["source"], row["target"]
                if source.split("/")[0].casefold() == "documents" and source.split("/")[0] != "documents":
                    blockers.append({"path": source, "reason": "legacy_root_case_conflict"})
                if any(part.startswith(".") for part in source.split("/")):
                    blockers.append({"path": source, "reason": "hidden_or_unknown_layout"})
                if source == "documents":
                    continue
                if source.startswith("documents/") and source.split("/")[1] not in LEGACY_GENRES:
                    blockers.append({"path": source, "reason": "unknown_legacy_layout"})
                if (source.count("/") == 1 and source.startswith("documents/")
                        and row["kind"] != "directory"):
                    blockers.append({"path": source, "reason": "legacy_genre_is_not_a_directory"})
                key = target.casefold()
                previous = names.setdefault(key, source)
                if previous != source:
                    blockers.append({"path": source, "reason": "destination_collision", "other": previous})
                if source != target and row["kind"] == "file" and row["bytes"] > self.owner.max_file_bytes:
                    blockers.append({"path": source, "reason": "history_provider_capacity_exceeded"})
            if self._json(RECOVERY_PATH) is not None:
                blockers.append({"path": "", "reason": "resource_metadata_recovery_pending"})
            index, metadata_etag = self.owner._metadata.load()
            moves = [row for row in inventory if row["source"] != row["target"]]
            if self.owner._operations is not None and len(moves) > MAX_MUTATIONS:
                blockers.append({"path": "", "reason": "operation_mutation_capacity_exceeded"})
            core = {
                "schema": "oc.project-layout-preview/1", "project": self.owner.project,
                "target_layout": "oc.project-layout/2", "inventory": inventory,
                "moves": moves,
                "links": [{
                    "old_space_path": f"projects/{self.owner.project}/{row['source']}",
                    "new_space_path": f"projects/{self.owner.project}/{row['target']}",
                    "canonical_ref": row["ref"],
                } for row in moves],
                "files": sum(row["kind"] == "file" for row in inventory),
                "bytes": sum(row["bytes"] for row in inventory),
                "metadata_etag": metadata_etag, "metadata_records": len(index.records),
                "blockers": blockers, "can_apply": not blockers,
            }
            return {**core, "digest": hashlib.sha256(encode(core)).hexdigest()}

    def _verify(self, rows: list[dict], *, after: bool) -> None:
        for item in rows:
            path = item["target"] if after else item["source"]
            actual = self.raw.stat(path, hash_content=True)
            if actual["kind"] != item["kind"] or (
                item["kind"] == "file" and (actual["etag"] != item["etag"] or actual["size"] != item["bytes"])
            ):
                raise ProjectResourceConflict(f"Project migration content changed: {path}")

    def _group_matches(self, rows: list[dict], *, after: bool) -> None:
        root = rows[0]["target" if after else "source"].split("/")
        prefix = root[0] if after else "/".join(root[:2])
        expected = {item["target" if after else "source"] for item in rows}
        actual = {item["source"] for item in self._inventory(prefix)}
        if actual != expected:
            raise ProjectResourceConflict(f"Project migration inventory changed: {prefix}")
        self._verify(rows, after=after)

    def _evidence(self, item: dict, *, mutation: dict | None, recovered: bool, key: str) -> None:
        history = self.owner._history
        if mutation is not None:
            self.owner._applied(mutation)
        mutation_id = mutation["id"] if mutation else key
        path = f"projects/{self.owner.project}/{item['source']}"
        existing = self.owner._history_mutation(path, mutation_id)
        if existing is None:
            evidence = {
                "operation_id": mutation["operation_id"], "version_order": mutation["version_order"],
            } if mutation else {}
            existing = history.record(
                actor=self.owner.principal, op="move", path=path,
                target=f"projects/{self.owner.project}/{item['target']}",
                before=item["etag"], after=item["etag"], mutation_id=mutation_id,
                recovered=recovered, **evidence,
            )
        if mutation is not None:
            self.owner._operations.recorded(mutation, existing)

    def apply(self, plan: dict) -> dict:
        if not isinstance(plan, dict) or plan.get("schema") != "oc.project-layout-preview/1":
            raise ValueError("an exact Project layout preview is required")
        supplied = {key: value for key, value in plan.items() if key != "pending"}
        core = {key: value for key, value in supplied.items() if key != "digest"}
        if hashlib.sha256(encode(core)).hexdigest() != supplied.get("digest"):
            raise ProjectResourceConflict("Project migration preview digest mismatch")
        if supplied.get("project") != self.owner.project or not supplied.get("can_apply"):
            raise ProjectResourceConflict("Project migration preview is blocked or belongs to another Project")
        if self.owner._history is None:
            raise RuntimeError("Project layout conversion requires the existing file history port")
        with self.owner._operation("move", "legacy-layout", project_scope=True), self.owner.store.locked():
            state = self._json(MIGRATION_PATH)
            marker = self._json(LAYOUT_PATH)
            if state is None and marker is not None and marker.get("migration_digest") == supplied["digest"]:
                self._verify([row for row in supplied["inventory"] if row["source"] != "documents"], after=True)
                return {"status": "already_applied", "digest": supplied["digest"], "files": supplied["files"]}
            if state is None:
                fresh = self.preview()
                if fresh != supplied:
                    raise ProjectResourceConflict("Project migration preview is stale; preview again")
                state = {"schema": "oc.project-layout-migration/1", "preview": supplied,
                         "actor": self.owner.principal, "groups": {}}
                self._save(MIGRATION_PATH, state)
            elif state.get("schema") != "oc.project-layout-migration/1" or state["preview"] != supplied:
                raise ProjectResourceConflict("another Project layout migration is pending")
            if state.get("actor") != self.owner.principal:
                raise PermissionError("Project layout recovery belongs to another original actor")
            groups = sorted({row["source"].split("/")[1] for row in supplied["moves"]})
            committed = False
            try:
                for genre in groups:
                    rows = [row for row in supplied["moves"] if row["source"].startswith(f"documents/{genre}/")
                            or row["source"] == f"documents/{genre}"]
                    group = state["groups"].get(genre)
                    if group is None:
                        self._group_matches(rows, after=False)
                        try:
                            self.raw.stat(genre, hash_content=False)
                        except FileNotFoundError:
                            pass
                        else:
                            raise ProjectResourceConflict(f"Project migration destination exists: {genre}")
                        prepared = []
                        for item in rows:
                            if item["kind"] == "file":
                                digest = self.owner._history.keep_file(self.raw, item["source"])
                                if digest != item["etag"]:
                                    raise ProjectResourceConflict("Project migration cannot preserve exact history bytes")
                            mutation = None
                            if self.owner._operations is not None:
                                mutation = self.owner._operations.prepare(
                                    actor=self.owner.principal, op="move",
                                    path=f"projects/{self.owner.project}/{item['source']}",
                                    target=f"projects/{self.owner.project}/{item['target']}",
                                    before=item["etag"], after=item["etag"], before_exists=True,
                                    after_exists=True, kind=item["kind"], size=item["bytes"],
                                    resource_ref=self.owner._ref(item["target"]),
                                )
                            prepared.append(mutation)
                        group = {"state": "prepared", "mutations": prepared}
                        state["groups"][genre] = group
                        self._save(MIGRATION_PATH, state)
                    try:
                        self.raw.stat(f"documents/{genre}", hash_content=False)
                    except FileNotFoundError:
                        self._group_matches(rows, after=True)
                        recovered = True
                    else:
                        self._group_matches(rows, after=False)
                        self.raw.move(f"documents/{genre}", genre)
                        recovered = False
                    committed = True
                    for index, item in enumerate(rows):
                        self._evidence(item, mutation=group["mutations"][index], recovered=recovered,
                                       key=f"layout:{supplied['digest']}:{item['source']}")
                    group["state"] = "recorded"
                    self._save(MIGRATION_PATH, state)
                self._verify([row for row in supplied["inventory"] if row["source"] != "documents"], after=True)
                try:
                    children = self.raw.list("documents", hash_content=False, limit=1)
                except FileNotFoundError:
                    children = None
                if children:
                    raise ProjectResourceConflict("unapproved legacy Project attachments remain")
                self._save(LAYOUT_PATH, {
                    "schema": "oc.project-layout/2", "migration_digest": supplied["digest"],
                    "aliases": {f"documents/{genre}": genre for genre in groups},
                    "verified_files": supplied["files"], "verified_bytes": supplied["bytes"],
                    "legacy_container_retained": children is not None,
                    "preview": supplied,
                })
                self.raw.delete(MIGRATION_PATH)
            except (OSError, ValueError, RuntimeError) as error:
                if committed:
                    raise ProjectResourceAuditError(
                        f"Project layout conversion is partial; resume the same preview digest={supplied['digest']}",
                        recovery_id=supplied["digest"], resource_ref=f"project://{self.owner.project}",
                    ) from error
                raise
            return {"status": "applied", "digest": supplied["digest"], "files": supplied["files"],
                    "bytes": supplied["bytes"], "layout": "oc.project-layout/2"}


__all__ = ["ProjectLayoutMigration"]
