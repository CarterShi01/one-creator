"""Bounded, authorized navigation metadata, never a second content store."""

from __future__ import annotations

import hashlib
from typing import Protocol

from contexture.core.graph.canonical import canonical_json


class ProjectNavigationReader(Protocol):
    def list_projects(self) -> dict: ...
    def get_project(self, slug: str) -> dict: ...
    def list_resources(self, subject_ref: str, *, path: str = "", limit: int = 200) -> dict: ...

class ManagedProjectNavigation(Protocol):
    def review(self, *, idempotency_key: str, correlation_id: str, expires_at: str) -> dict: ...
    def commit(self, review: dict, *, approval_ref: str) -> dict: ...


def navigation_snapshot(api: ProjectNavigationReader) -> dict:
    listed = api.list_projects()["projects"]
    if not isinstance(listed, list) or len(listed) > 1000:
        raise ValueError("project_navigation_limit: at most 1000 visible Projects")
    visible = {row["slug"] for row in listed}
    if len(visible) != len(listed):
        raise ValueError("project_navigation_invalid: duplicate Project identity")
    projects = []
    total = 0
    for slug in sorted(visible):
        project = api.get_project(slug)
        metadata = {name: project[name] for name in (
            "slug", "title", "description", "revision", "types", "tags", "status",
        )}
        parent = project["parent"]
        metadata["parent"] = parent if parent in visible else None
        metadata["restricted_parent"] = parent is not None and parent not in visible
        prefix = f"project://{slug}/context/"
        entries = []
        seen = set()
        pending = [""]
        while pending:
            path = pending.pop()
            listing = api.list_resources(f"project://{slug}", path=path, limit=1000)
            rows = listing["entries"]
            if not isinstance(rows, list) or len(rows) >= 1000 or listing.get("next_cursor"):
                raise ValueError("project_navigation_limit: incomplete Resource listing")
            for row in rows:
                ref, kind = row["ref"], row["kind"]
                if (not isinstance(ref, str) or not ref.startswith(prefix)
                        or ref in seen or kind not in {"collection", "directory", "file"}):
                    raise ValueError("project_navigation_invalid: Resource identity or kind")
                relative = ref[len(prefix):]
                if (not relative or any(part in {"", ".", ".."} or part.startswith(".")
                                        for part in relative.split("/"))):
                    raise ValueError("project_navigation_invalid: Resource path")
                seen.add(ref)
                entry = {name: row[name] for name in (
                    "ref", "name", "kind", "etag", "bytes", "enabled", "location",
                ) if name in row}
                entries.append(entry)
                total += 1
                if total > 10000:
                    raise ValueError("project_navigation_limit: at most 10000 Resource entries")
                if (kind in {"collection", "directory"} and row.get("enabled") is not False
                        and row.get("location") != "project-git"):
                    pending.append(relative)
        metadata["resources"] = sorted(entries, key=lambda row: row["ref"])
        projects.append(metadata)
    subject = {"schema": "oc.project-navigation-source/1", "projects": projects}
    return {**subject, "source_digest": "sha256:" + hashlib.sha256(canonical_json(subject)).hexdigest()}
