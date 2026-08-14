"""Metadata-only projection over the first-class Memory Authority."""

import _repo
import egress as W


def index(principal=None, slug=None):
    _repo.ensure_brain_mcp()
    import projects_registry as projects
    import surface as SURFACE

    owner = str(principal or "founder").strip().lower()
    declarations = projects.declarations()
    founder = owner in SURFACE.cockpit_principals()
    allowed = tuple(sorted(declarations)) if founder else tuple(projects.projects_for_member(owner))
    manager = _repo.memory_api().manager()
    catalog = _repo.storage_api().catalog()
    project_root = catalog.collection_path("project.memory")
    global_root = catalog.location("memory.global").path
    if not project_root.is_dir() and not global_root.is_dir():
        raise FileNotFoundError("Memory Authority is unavailable")
    rows = manager.list_metadata(allowed_projects=allowed, founder=founder)
    rendered = []
    for item in rows:
        if item.get("mtime_ns") is None:
            continue
        scope = item.get("scope")
        name = item.get("name") if scope == "global" else item.get("slug")
        declaration = declarations.get(str(name)) or {}
        rendered.append({"scope": scope, "name": name if scope == "global" else None,
                         "slug": name if scope == "project" else None,
                         "bytes": max(0, int(item.get("bytes") or 0)),
                         "remote": bool(declaration.get("remote")), "ref": item.get("ref")})
    global_rows = [item for item in rendered if item.get("scope") == "global"]
    project_rows = [item for item in rendered if item.get("scope") == "project"]
    current = next((item for item in project_rows if item.get("slug") == slug), None)
    return W.memory_snapshot({"global": global_rows, "projects": project_rows,
                              "current": current})
