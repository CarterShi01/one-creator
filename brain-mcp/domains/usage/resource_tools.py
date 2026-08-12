"""brain-mcp · resource tools — OC shared/project resource layer.

Resources are brain-side durable knowledge files, not team executable resources.
Their physical locations are resolved from the Storage Catalog.

This module is intentionally plain file IO. It is used by learn_deposit after
the caller explicitly chooses a non-memory destination.
"""
from __future__ import annotations

import os
import re
import time

from ports import PortSet
import storage_port

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}$")
_SAFE_PART_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,119}$")
_PORTS = PortSet()


def register_project_dir(fn):
    _PORTS.configure(project_dir=fn)


def common_root():
    if storage_port.configured():
        return storage_port.container("resource.common")
    override = os.environ.get("OC_RESOURCE_ROOT")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    raise RuntimeError(
        "Storage port is not configured; set OC_RESOURCE_ROOT only for an isolated test")


def _project_dir(slug):
    project_dir = _PORTS.get("project_dir")
    if project_dir is not None:
        return project_dir(slug)
    root = os.environ.get("OC_PROJECTS_ROOT")
    if root:
        return os.path.join(os.path.abspath(os.path.expanduser(root)), slug)
    raise RuntimeError(
        "project directory port is not configured; set OC_PROJECTS_ROOT in an isolated test")


def project_resource_root(slug, kind):
    slug = _slug(slug)
    if kind not in {"docs", "notes", "resources"}:
        raise ValueError("kind must be docs|notes|resources")
    if storage_port.configured():
        return storage_port.container("project.%s" % kind, project=slug)
    return os.path.join(_project_dir(slug), kind)


def _slug(value, field="slug"):
    value = (value or "").strip()
    if not _SLUG_RE.match(value):
        raise ValueError(f"bad {field}")
    return value


def _safe_part(value, field="path"):
    value = (value or "").strip()
    if value in {"", ".", ".."} or "/" in value or "\\" in value or not _SAFE_PART_RE.match(value):
        raise ValueError(f"bad {field}")
    return value


def _safe_rel(path, default_name):
    raw = (path or "").strip()
    if not raw:
        raw = default_name
    raw = raw.replace("\\", "/").strip("/")
    parts = [_safe_part(part, "path segment") for part in raw.split("/") if part]
    if not parts:
        parts = [default_name]
    if not os.path.splitext(parts[-1])[1]:
        parts[-1] += ".md"
    if len(parts) > 6:
        raise ValueError("path too deep")
    return "/".join(parts)


def _default_name(title):
    base = (title or "learned-resource").strip().lower()
    base = re.sub(r"[^a-z0-9._ -]+", "-", base)
    base = re.sub(r"[-\s]+", "-", base).strip("-. ")
    return (base or "learned-resource")[:80] + ".md"


def _append_markdown(path, content, title=None, source=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime())
    heading = (title or "").strip()
    block = []
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        block.append(f"# {heading or os.path.splitext(os.path.basename(path))[0]}\n\n")
    block.append(f"\n## {stamp}")
    if heading:
        block.append(f" · {heading}")
    block.append("\n\n")
    if source:
        block.append(f"> source: {source}\n\n")
    block.append(content.strip() + "\n")
    with open(path, "a", encoding="utf-8") as f:
        f.write("".join(block))


def write_project(slug, content, *, kind="docs", path=None, title=None, source=None):
    """Append content under projects/<slug>/<kind>/<path>.md.

    kind is docs|notes|resources. Returns metadata only.
    """
    slug = _slug(slug)
    if kind not in {"docs", "notes", "resources"}:
        raise ValueError("kind must be docs|notes|resources")
    content = (content or "").strip()
    if not content:
        return {"error": "empty content"}
    rel = _safe_rel(path, _default_name(title))
    root = project_resource_root(slug, kind)
    dest = os.path.abspath(os.path.join(root, rel))
    if not dest.startswith(os.path.abspath(root) + os.sep):
        return {"error": "path escapes project resource root"}
    _append_markdown(dest, content, title=title, source=source)
    return {
        "ok": True,
        "scope": "project",
        "slug": slug,
        "kind": kind,
        "file": "projects/%s/%s/%s" % (slug, kind, rel),
        "ref": "resource://project/%s/%s/%s" % (slug, kind, rel),
        "bytes": os.path.getsize(dest),
    }


def write_common(content, *, domain=None, path=None, title=None, source=None):
    """Append content under resources/<domain>/<path>.md."""
    content = (content or "").strip()
    if not content:
        return {"error": "empty content"}
    domain = _safe_part(domain or "general", "domain")
    rel = _safe_rel(path, _default_name(title))
    root = os.path.join(common_root(), domain)
    dest = os.path.abspath(os.path.join(root, rel))
    if not dest.startswith(os.path.abspath(root) + os.sep):
        return {"error": "path escapes resource root"}
    _append_markdown(dest, content, title=title, source=source)
    return {
        "ok": True,
        "scope": "common",
        "domain": domain,
        "kind": "resource",
        "file": "resources/%s/%s" % (domain, rel),
        "ref": "resource://common/%s/%s" % (domain, rel),
        "bytes": os.path.getsize(dest),
    }
