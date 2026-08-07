"""brain-mcp · projection/adapters/resources — shared/project resource index.

Truth source: `$HERMES_HOME/resources/` plus project-side resource folders under
`$HERMES_HOME/projects/<slug>/{resources,docs,notes}`.

Snapshot discipline is the same as memory/notebook: metadata only. File bodies,
absolute paths and hidden runtime state never leave the private host.
"""
import os

import _repo
import egress as W


_PROJECT_RESOURCE_DIRS = ("resources", "docs", "notes")
_MAX_FILES_PER_ROOT = 80


def _home():
    return os.path.abspath(os.path.expanduser(
        os.environ.get("HERMES_HOME") or "~/workspace/one-creator/hermes-home"))


def _common_root():
    return os.path.abspath(os.path.expanduser(
        os.environ.get("OC_RESOURCE_ROOT") or os.path.join(_home(), "resources")))


def _project_root():
    _repo.ensure_brain_mcp()
    import projects_registry as R
    return R.root()


def _skip_dir(name):
    return name.startswith(".") or name in {"__pycache__", "node_modules", ".git", ".cache"}


def _walk(root, prefix, scope, project=None, project_kind=None):
    out = []
    if not os.path.isdir(root):
        return out
    for current, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not _skip_dir(d)]
        rel_dir = os.path.relpath(current, root)
        for name in sorted(files):
            if name.startswith(".") or name.endswith((".lock", ".tmp")):
                continue
            path = os.path.join(current, name)
            rel = name if rel_dir == "." else os.path.join(rel_dir, name)
            item_path = "/".join((prefix, rel)).replace(os.sep, "/")
            item = {
                "name": item_path,
                "path": item_path,
                "scope": scope,
                "kind": "file",
                "bytes": os.path.getsize(path),
            }
            if project:
                item["project"] = project
                if project_kind:
                    item["resource_kind"] = project_kind
                item["ref"] = "resource://project/%s/%s" % (
                    project, "/".join(p for p in (project_kind, rel.replace(os.sep, "/")) if p))
            else:
                item["ref"] = "resource://common/%s" % rel.replace(os.sep, "/")
            out.append(item)
            if len(out) >= _MAX_FILES_PER_ROOT:
                return out
    return out


def index():
    """Resource index. Empty is valid: the resource layer may not be initialized yet."""
    items = []
    items.extend(_walk(_common_root(), "resources", "common"))

    projects = _project_root()
    if os.path.isdir(projects):
        for slug in sorted(os.listdir(projects)):
            if slug.startswith("."):
                continue
            base = os.path.join(projects, slug)
            if not os.path.isdir(base):
                continue
            for dirname in _PROJECT_RESOURCE_DIRS:
                root = os.path.join(base, dirname)
                items.extend(_walk(root, "projects/%s/%s" % (slug, dirname), "project", slug, dirname))
    return W.index(items, limit=500)
