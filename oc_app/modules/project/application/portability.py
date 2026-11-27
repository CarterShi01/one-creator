"""Selected Project snapshots and non-destructive imports through the owner."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import nullcontext
from typing import Any

from pydantic import TypeAdapter

from oc_app.platform.resource_package import (
    MAX_FILES, MAX_FILE_BYTES, ResourcePackage, build_resource_package, package_path,
)

from ..api import ProjectAPI
from ..domain.entities import RESERVED_SLUGS, Slug


_SLUG = TypeAdapter(Slug)
_COLLECTIONS = frozenset({"notes", "resources", "documents"})
_PRIVATE_KEY = b"PRIVATE KEY-----"


class ProjectPortability:
    def __init__(self, *, projects: ProjectAPI, folder: Any,
                 resolve_types: Callable[[list[str]], dict], clock: Callable[[], str]):
        self.projects = projects
        self.folder = folder
        self.resolve_types = resolve_types
        self.clock = clock

    def authorize(self, ref: str) -> None:
        self.projects.get_project(ref.removeprefix("project://"))

    def _files(self, slug: str, paths: list[str] | None) -> tuple[dict[str, bytes], list[str]]:
        if paths is not None and (not isinstance(paths, list) or not paths or len(paths) > MAX_FILES):
            raise ValueError("share_paths_invalid")
        requested = sorted(set(paths)) if paths is not None else sorted(_COLLECTIONS)
        for path in requested:
            package_path(path)
            if path.split("/", 1)[0] not in _COLLECTIONS:
                raise ValueError("share_path_outside_project_materials")
        result: dict[str, bytes] = {}
        excluded: list[str] = []
        pending = list(requested)
        visited: set[str] = set()
        while pending:
            path = pending.pop()
            if path in visited:
                continue
            visited.add(path)
            if len(visited) > MAX_FILES * 2:
                raise ValueError("share_source_too_many_entries")
            full = f"projects/{slug}/{path}"
            try:
                facts = self.folder.stat(full)
            except FileNotFoundError:
                if paths is not None:
                    raise ValueError(f"share_path_not_found: {path}") from None
                continue
            if facts["kind"] == "dir":
                children = self.folder.list(full)
                if len(children) >= 10_000:
                    raise ValueError("share_directory_listing_exceeds_budget")
                for child in children:
                    name = child["name"]
                    child_path = f"{path}/{name}"
                    if name.startswith("."):
                        excluded.append(child_path)
                    else:
                        pending.append(child_path)
                continue
            package_path(path)
            if any(part.startswith(".") for part in path.split("/")):
                excluded.append(path)
                continue
            value = self.folder.read(full, byte_budget=MAX_FILE_BYTES)
            data = bytes(value["data"])
            if value["truncated"]:
                raise ValueError(f"share_file_exceeds_budget: {path}")
            if _PRIVATE_KEY in data and b"-----BEGIN " in data:
                raise ValueError(f"share_private_key_refused: {path}")
            result[path] = data
            if len(result) > MAX_FILES:
                raise ValueError("share_source_too_many_files")
        return result, excluded

    def snapshot(self, slug: str, *, paths: list[str] | None = None) -> ResourcePackage:
        project = self.projects.get_project(slug)
        store = getattr(self.folder, "store", None)
        lock = store.locked() if store is not None else nullcontext()
        with lock:
            files, excluded = self._files(slug, paths)
        current = self.projects.get_project(slug)
        if current["revision"] != project["revision"]:
            raise RuntimeError("share_source_revision_conflict")
        types = list(project.get("types") or ())
        resolution = self.resolve_types(types)
        if not resolution.get("complete"):
            raise ValueError("share_project_type_unresolved")
        dependencies = []
        for role in resolution.get("required_roles", ()):
            version = role.get("graph_version") or {}
            dependencies.append({
                "ref": role["role_ref"],
                "version": version.get("profile_digest") or version.get("definition_digest"),
                "required": True,
            })
        declaration = {name: project[name] for name in ("title", "description", "types", "tags")}
        return build_resource_package(
            kind="project", source={
                "ref": f"project://{slug}", "title": project["title"],
                "revision": str(project["revision"]),
            },
            files=files, metadata={"project": declaration}, dependencies=dependencies,
            excluded=excluded, created_at=self.clock(),
        )

    def _target(self, source: str, selected: str | None) -> str:
        if selected is not None:
            value = _SLUG.validate_python(selected)
            if value in RESERVED_SLUGS:
                raise ValueError("share_target_slug_reserved")
            return value
        stem = source.removeprefix("project://")[:24].rstrip("._-") or "project"
        existing = {row["slug"] for row in self.projects.list_projects()["projects"]}
        for suffix in ("-shared", *(f"-shared-{i}" for i in range(2, 100))):
            candidate = (stem[:32 - len(suffix)].rstrip("._-") + suffix)
            if candidate not in existing:
                return candidate
        raise ValueError("share_target_slug_required")

    def preview(self, package: ResourcePackage, *, target_slug: str | None = None) -> dict:
        if package.manifest["kind"] != "project":
            raise ValueError("share_project_package_required")
        metadata = package.manifest["metadata"]
        declaration = metadata.get("project")
        if (not isinstance(declaration, dict)
                or set(declaration) != {"title", "description", "types", "tags"}):
            raise ValueError("share_project_declaration_invalid")
        from ..domain.entities import Project
        candidate = Project(
            slug=self._target(package.manifest["source"]["ref"], target_slug),
            owner_ref="principal://owner", revision=1,
            created_at=self.clock(), updated_at=self.clock(), **declaration,
        )
        conflicts: list[str] = []
        if candidate.slug in {row["slug"] for row in self.projects.list_projects()["projects"]}:
            conflicts.append("target_project_already_exists")
        resolution = self.resolve_types(list(candidate.types))
        by_ref = {row["role_ref"]: row for row in resolution.get("required_roles", ())}
        dependencies = []
        for item in package.manifest["dependencies"]:
            role = by_ref.get(item["ref"])
            version = role.get("graph_version") or {} if role else {}
            target_version = version.get("profile_digest") or version.get("definition_digest")
            resolved = role is not None and (item["version"] is None or item["version"] == target_version)
            dependencies.append({"ref": item["ref"], "resolved": resolved})
            if item["required"] and not resolved:
                conflicts.append(f"required_type_missing_or_different: {item['ref']}")
        if not resolution.get("complete"):
            conflicts.append("required_project_type_unresolved")
        files = []
        for path in package.files:
            if path.split("/", 1)[0] not in _COLLECTIONS:
                raise ValueError("share_project_file_outside_materials")
            destination = ("resources/shared-documents/" + path.removeprefix("documents/")
                           if path.startswith("documents/") else path)
            if not destination.startswith("resources/"):
                try:
                    package.files[path].decode("utf-8")
                except UnicodeDecodeError as error:
                    raise ValueError("share_binary_material_must_be_in_resources") from error
            files.append({
                "path": destination, "source_path": path, "size": len(package.files[path]),
                "sha256": next(row["sha256"] for row in package.manifest["files"] if row["path"] == path),
                "action": "create_as_untrusted_material" if destination != path else "create",
            })
        if len({row["path"].casefold() for row in files}) != len(files):
            conflicts.append("import_destination_collision")
        return {
            "kind": "project", "source_ref": package.manifest["source"]["ref"],
            "target_slug": candidate.slug, "files": files, "dependencies": dependencies,
            "conflicts": conflicts, "can_commit": not conflicts,
            "declaration": declaration,
        }

    def commit(self, package: ResourcePackage, plan: Mapping[str, Any]) -> dict:
        fresh = self.preview(package, target_slug=str(plan["target_slug"]))
        if not fresh["can_commit"] or fresh["files"] != plan["files"]:
            raise RuntimeError("share_import_target_conflict")
        target = fresh["target_slug"]
        self.projects.upsert_project(slug=target, **fresh["declaration"])
        written = []
        current_path = None
        try:
            created = self.projects.get_project(target)
            self.projects.pause_project(slug=target, expected_revision=created["revision"])
            for entry in fresh["files"]:
                current_path = entry["path"]
                data = package.files[entry["source_path"]]
                import base64
                if entry["path"].startswith("resources/"):
                    self.projects.upload_resource(
                        f"project://{target}", ref=entry["path"],
                        content=base64.b64encode(data).decode("ascii"),
                    )
                else:
                    self.projects.write_resource(
                        f"project://{target}", ref=entry["path"], body=data.decode("utf-8"),
                    )
                written.append(entry["path"])
                current_path = None
            project = self.projects.get_project(target)
            self.projects.resume_project(slug=target, expected_revision=project["revision"])
        except (OSError, ValueError, RuntimeError, PermissionError) as error:
            return {
                "kind": "project", "status": "partial", "project_ref": f"project://{target}",
                "written": written,
                "uncertain": [current_path] if current_path is not None
                and getattr(error, "committed", False) else [],
                "message": f"Import stopped; inspect the retained Project before retrying: "
                           f"{type(error).__name__}: {error}",
            }
        return {"kind": "project", "status": "imported", "project_ref": f"project://{target}"}


__all__ = ["ProjectPortability"]
