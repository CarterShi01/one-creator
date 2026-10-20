"""Semantic search across the physical branches of one Project Resource tree."""

from __future__ import annotations

from urllib.parse import quote

from storage import OpenVikingStore
from storage.api import validate_scope_value
from oc_app.platform.context_storage import ContextTree


class OpenVikingProjectResourceSearch:
    def __init__(self, store: OpenVikingStore) -> None:
        if store.prefix:
            raise ValueError("Project Resource search requires the shared root Store")
        self.store = store

    def find(self, query: str, *, projects: list[str], limit: int = 20) -> list[dict]:
        self.store.require_ready()
        hits: list[dict] = []
        for project in sorted(set(projects)):
            slug = validate_scope_value("project", project)
            hits.extend(self._branch(
                query, slug, f"content/projects/{slug}", limit,
            ))
        unique = {str(hit["ref"]): hit for hit in hits}
        return sorted(
            unique.values(), key=lambda hit: (-float(hit.get("score") or 0), str(hit["ref"])),
        )[:limit]

    @staticmethod
    def _ref(project: str, path: str) -> tuple[str, str] | None:
        parts = path.split("/")
        if len(parts) >= 5 and parts[0] == "work" and parts[1] == "tasks" and parts[3] == "context":
            if not parts[2].isdigit() or not int(parts[2]):
                return None
            relative = "/".join(parts[4:])
            try:
                ContextTree._document(relative)
            except ValueError:
                return None
            return (
                f"project://{project}/work/tasks/{parts[2]}/context/"
                f"{quote(relative, safe='/')}",
                "task",
            )
        if len(parts) >= 3 and parts[0] == "documents":
            path = "/".join(parts[1:])
        try:
            ContextTree._document(path)
        except ValueError:
            return None
        return f"project://{project}/context/{quote(path, safe='/')}", "project-resource"

    def _branch(self, query: str, project: str, prefix: str, limit: int) -> list[dict]:
        branch = self.store.config.root_uri + "/" + prefix + "/"
        try:
            rows = self.store.scope(prefix).find(query, limit=limit)
        except FileNotFoundError:
            return []
        result = []
        for row in rows:
            path = str(row["uri"])[len(branch):]
            if not path or any(part.startswith(".") for part in path.split("/")):
                continue
            canonical = self._ref(project, path)
            if canonical is None:
                continue
            result.append({
                "ref": canonical[0], "name": path.rsplit("/", 1)[-1],
                "snippet": row["abstract"], "score": row["score"],
                "scope": canonical[1], "project": project,
            })
        return result


__all__ = ["OpenVikingProjectResourceSearch"]
