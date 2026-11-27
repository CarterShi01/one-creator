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
from ..domain.resource_metadata import ResourceMetadata, ResourceOrigin, ResourceProvenance
from ..domain.resource_paths import LEGACY_GENRES, resource_path


_SLUG = TypeAdapter(Slug)
PROJECT_DECLARATION_SCHEMA = "oc.project-declaration/2"
PROJECT_LAYOUT_SCHEMA = "oc.project-layout/2"
_LEGACY_COLLECTIONS = frozenset({"notes", "resources", "documents"})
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

    def _files(self, slug: str, paths: list[str] | None) -> tuple[
            dict[str, bytes], list[str], dict[str, dict], list[str]]:
        if paths is not None and (not isinstance(paths, list) or not paths or len(paths) > MAX_FILES):
            raise ValueError("share_paths_invalid")
        requested = sorted(set(paths)) if paths is not None else [""]
        requested = [
            path.removeprefix("documents/") if path.startswith("documents/")
            and path.split("/")[1] in LEGACY_GENRES else path for path in requested
        ]
        for path in requested:
            resource_path(path, allow_root=True)
        result: dict[str, bytes] = {}
        excluded: list[str] = []
        metadata: dict[str, dict] = {}
        directories: set[str] = set()
        pending = list(requested)
        visited: set[str] = set()
        while pending:
            path = pending.pop()
            if path in visited:
                continue
            visited.add(path)
            if len(visited) > MAX_FILES * 2:
                raise ValueError("share_source_too_many_entries")
            parent, _, name = path.rpartition("/")
            if path:
                try:
                    listing = self.projects.list_resources(f"project://{slug}", path=parent, limit=1000)
                except FileNotFoundError as error:
                    raise ValueError(f"share_path_not_found: {path}") from error
                if listing.get("truncated"):
                    raise ValueError("share_directory_listing_exceeds_budget")
                facts = next((row for row in listing["entries"] if row["name"] == name), None)
                if facts is None:
                    raise ValueError(f"share_path_not_found: {path}")
                value = self.projects.read_resource_metadata(f"project://{slug}", ref=path)
                metadata[path] = {key: value[key] for key in ResourceMetadata.model_fields}
            else:
                facts = {"kind": "directory"}
            if facts["kind"] in {"dir", "directory", "collection"}:
                if path:
                    directories.add(path)
                listing = self.projects.list_resources(f"project://{slug}", path=path, limit=1000)
                if listing.get("truncated"):
                    raise ValueError("share_directory_listing_exceeds_budget")
                for child in listing["entries"]:
                    pending.append(f"{path}/{child['name']}" if path else child["name"])
                continue
            package_path(path)
            if any(part.startswith(".") for part in path.split("/")):
                excluded.append(path)
                continue
            full = facts.get("space_path")
            if not isinstance(full, str) or not full.startswith(f"projects/{slug}/"):
                raise RuntimeError("Project owner listing did not provide its canonical Space mapping")
            value = self.folder.read(full, byte_budget=MAX_FILE_BYTES)
            data = bytes(value["data"])
            if value["truncated"]:
                raise ValueError(f"share_file_exceeds_budget: {path}")
            if _PRIVATE_KEY in data and b"-----BEGIN " in data:
                raise ValueError(f"share_private_key_refused: {path}")
            result[path] = data
            if len(result) > MAX_FILES:
                raise ValueError("share_source_too_many_files")
        return result, excluded, metadata, sorted(directories)

    def snapshot(self, slug: str, *, paths: list[str] | None = None) -> ResourcePackage:
        project = self.projects.get_project(slug)
        store = getattr(self.folder, "store", None)
        lock = store.locked() if store is not None else nullcontext()
        with lock:
            files, excluded, resources, directories = self._files(slug, paths)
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
        declaration["schema"] = PROJECT_DECLARATION_SCHEMA
        return build_resource_package(
            kind="project", source={
                "ref": f"project://{slug}", "title": project["title"],
                "revision": str(project["revision"]),
            },
            files=files, metadata={
                "project": declaration, "layout": PROJECT_LAYOUT_SCHEMA,
                "resources": resources, "directories": directories,
            }, dependencies=dependencies,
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
        if not isinstance(declaration, dict):
            raise ValueError("share_project_declaration_invalid")
        legacy = set(declaration) == {"title", "description", "types", "tags"}
        if not legacy and (set(declaration) != {"schema", "title", "description", "types", "tags"}
                           or declaration.get("schema") != PROJECT_DECLARATION_SCHEMA):
            raise ValueError("share_project_declaration_version_unsupported")
        declaration = {key: value for key, value in declaration.items() if key != "schema"}
        draft_edits = metadata.get("draft_edits", [])
        if (not isinstance(draft_edits, list) or len(draft_edits) > MAX_FILES
                or any(not isinstance(path, str) or path not in package.files for path in draft_edits)
                or len(set(draft_edits)) != len(draft_edits)):
            raise ValueError("share_project_draft_edits_invalid")
        if legacy and set(metadata) - {"project", "draft_edits"}:
            raise ValueError("share_project_legacy_metadata_unsupported")
        resource_metadata: dict[str, ResourceMetadata] = {}
        directories: list[str] = []
        if not legacy:
            if (set(metadata) - {"draft_edits"} != {"project", "layout", "resources", "directories"}
                    or metadata["layout"] != PROJECT_LAYOUT_SCHEMA
                    or not isinstance(metadata["resources"], dict)
                    or not isinstance(metadata["directories"], list)
                    or any(not isinstance(path, str) for path in metadata["directories"])
                    or len(metadata["directories"]) > MAX_FILES * 2):
                raise ValueError("share_project_layout_invalid")
            directories = sorted(set(metadata["directories"]), key=lambda path: (path.count("/"), path))
            if len(directories) != len(metadata["directories"]):
                raise ValueError("share_project_directories_invalid")
            for path in directories:
                package_path(path)
                resource_path(path)
                if path in package.files:
                    raise ValueError("share_project_file_directory_collision")
            if set(metadata["resources"]) != set(package.files) | set(directories):
                raise ValueError("share_project_resource_metadata_incomplete")
            resource_metadata = {
                path: ResourceMetadata.model_validate(value)
                for path, value in metadata["resources"].items()
            }
            if any(value.deleted for value in resource_metadata.values()):
                raise ValueError("share_project_deleted_metadata_invalid")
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
            if legacy and path.split("/", 1)[0] not in _LEGACY_COLLECTIONS:
                raise ValueError("share_project_file_outside_materials")
            destination = ("resources/shared-documents/" + path.removeprefix("documents/")
                           if legacy and path.startswith("documents/") else path)
            resource_path(destination)
            if legacy and not destination.startswith("resources/"):
                try:
                    package.files[path].decode("utf-8")
                except UnicodeDecodeError as error:
                    raise ValueError("share_binary_material_must_be_in_resources") from error
            files.append({
                "path": destination, "source_path": path, "size": len(package.files[path]),
                "sha256": next(row["sha256"] for row in package.manifest["files"] if row["path"] == path),
                "action": "create_as_untrusted_material" if destination != path else "create",
            })
        destinations = [row["path"] for row in files] + directories
        if len({path.casefold() for path in destinations}) != len(destinations):
            conflicts.append("import_destination_collision")
        file_paths = {row["path"].casefold() for row in files}
        if any("/".join(path.split("/")[:i]).casefold() in file_paths
               for path in destinations for i in range(1, len(path.split("/")))):
            conflicts.append("import_file_ancestor_collision")
        imported_metadata = {}
        for entry in [*files, *({"path": path, "source_path": path} for path in directories)]:
            source_path = entry["source_path"]
            original = resource_metadata.get(source_path, ResourceMetadata(
                doc_type=source_path.split("/")[1] if legacy and source_path.startswith("documents/")
                and source_path.split("/")[1] in LEGACY_GENRES else None))
            upstream = original.provenance.model_dump(mode="json", exclude={"lineage"})
            upstream["source_curation"] = original.curation.model_dump(mode="json") if original.curation else upstream["source_curation"]
            lineage = [ResourceOrigin.model_validate(upstream), *original.provenance.lineage]
            if len(lineage) > 16:
                raise ValueError("share_project_provenance_lineage_exceeds_budget")
            provenance = ResourceProvenance(
                kind="imported", source_refs=[
                    package.manifest["source"]["ref"],
                    f"package://{package.digest}/{source_path}",
                ], source_version=package.manifest["source"].get("revision"),
                source_etag=next((row["sha256"] for row in package.manifest["files"]
                                  if row["path"] == source_path), None),
                package_digest=package.digest, lineage=lineage, draft_edited=source_path in draft_edits,
            )
            imported_metadata[entry["path"]] = {
                "doc_type": original.doc_type, "tags": original.tags,
                "provenance": provenance.model_dump(mode="json"),
            }
        return {
            "kind": "project", "source_ref": package.manifest["source"]["ref"],
            "target_slug": candidate.slug, "files": files, "dependencies": dependencies,
            "conflicts": conflicts, "can_commit": not conflicts,
            "declaration": declaration,
            "owner_schema": "legacy" if legacy else PROJECT_DECLARATION_SCHEMA,
            "directories": directories, "resource_metadata": imported_metadata,
        }

    def commit(self, package: ResourcePackage, plan: Mapping[str, Any]) -> dict:
        fresh = self.preview(package, target_slug=str(plan["target_slug"]))
        reviewed = {key: value for key, value in plan.items() if not key.startswith("_")}
        if not fresh["can_commit"] or fresh != reviewed:
            raise RuntimeError("share_import_target_conflict")
        target = fresh["target_slug"]
        self.projects.upsert_project(slug=target, **fresh["declaration"])
        written = []
        current_path = None
        try:
            created = self.projects.get_project(target)
            self.projects.pause_project(slug=target, expected_revision=created["revision"])
            for path in fresh["directories"]:
                current_path = path
                self.projects.mkdir_resource(f"project://{target}", path=path)
                self.projects.update_resource_metadata(
                    f"project://{target}", ref=path, expected_revision=0,
                    **fresh["resource_metadata"][path])
                current_path = None
            for entry in fresh["files"]:
                current_path = entry["path"]
                data = package.files[entry["source_path"]]
                import base64
                self.projects.upload_resource(
                    f"project://{target}", ref=entry["path"],
                    content=base64.b64encode(data).decode("ascii"),
                )
                written.append(entry["path"])
                self.projects.update_resource_metadata(
                    f"project://{target}", ref=entry["path"], expected_revision=0,
                    **fresh["resource_metadata"][entry["path"]])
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
