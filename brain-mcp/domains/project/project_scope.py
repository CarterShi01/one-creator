"""Resolve the canonical project slug for each request.

Single scope axis: explicit parameter > MCP roots (dir CC launched from) > error.
A directory IS a project; resolution is not walked upward. Slug priority at project root:
  registry (cross-machine explicit) > .oc/project marker > git remote name > dir basename.

See docs/design/2-interfaces/boundaries.md.
"""
import asyncio
import os
import re
import subprocess
import urllib.parse

from ports import PortSet

try:
    import projects_registry as _registry
except Exception:  # noqa: BLE001 — registry optional; dir→slug falls back to marker/remote/basename
    _registry = None

_PORTS = PortSet()


def register_board_ports(*, exists=None, known=None):
    _PORTS.configure(board_exists=exists, known_boards=known)


def _registry_slug(path):
    """Look up registered slug for this path; centralized authority for cross-machine keys."""
    if _registry is None or not path:
        return None
    try:
        return _registry.slug_for_workdir(path)
    except Exception:  # noqa: BLE001 — best-effort; never break resolution on registry hiccup
        return None


def normalize(name):
    """A name/path-basename → a safe canonical slug (== board name)."""
    s = (name or "").strip().lower()
    s = re.sub(r"[^a-z0-9._-]+", "-", s).strip("-_.")
    return s or None


def _git_root(path):
    """Git toplevel of `path`, or None. Makes worktrees of one repo share a slug."""
    d = path if os.path.isdir(path) else os.path.dirname(path) or "."
    try:
        out = subprocess.run(
            ["git", "-C", d, "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=5)
        if out.returncode == 0:
            return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def _marker_slug(root):
    """Read .oc/project marker file (first non-comment line) for explicit slug.

    Host-independent, no git required: cross-machine key for non-git projects.
    """
    try:
        p = os.path.join(root, ".oc", "project")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        return normalize(line)
    except OSError:
        pass
    return None


def _git_remote_slug(path):
    """`remote.origin.url` repo name → slug. Identity-derived, so every clone/worktree
    of one repo shares it regardless of local dir name or host (cross-machine key)."""
    d = path if os.path.isdir(path) else os.path.dirname(path) or "."
    try:
        out = subprocess.run(
            ["git", "-C", d, "config", "--get", "remote.origin.url"],
            capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            # git@host:Org/repo.git | https://host/Org/repo(.git) | host:repo.git → repo
            name = out.stdout.strip().rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1]
            if name.endswith(".git"):
                name = name[:-4]
            return normalize(name)
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def slug_from_path(path):
    """Resolve slug from directory. A directory IS a project; never walked upward.

    Priority at project root: registry > .oc/project marker > git remote name > dir name.
    """
    if not path:
        return None
    p = os.path.abspath(os.path.expanduser(path))
    root = _git_root(p)
    proj_root = root or (p if os.path.isdir(p) else os.path.dirname(p) or p)
    # Priority: registry > marker > git remote > basename.
    return (_registry_slug(p) or _registry_slug(proj_root)
            or _marker_slug(proj_root)
            or (_git_remote_slug(root) if root else None)
            or normalize(os.path.basename(proj_root.rstrip("/"))))


def _uri_to_path(uri):
    if not uri:
        return None
    if uri.startswith("file://"):
        return urllib.parse.unquote(urllib.parse.urlsplit(uri).path) or None
    if uri.startswith("/"):
        return uri
    return None


# Timeout for list_roots: bare clients may hang indefinitely without it.
# Prevents e2e hangs when client fails to report roots capability.
_ROOTS_TIMEOUT_SECONDS = float(os.environ.get("OC_ROOTS_TIMEOUT_SECONDS", "3"))


async def _roots_slug(ctx):
    """DEPRECATED: Query client roots/list as fallback for project resolution.

    MCP spec deprecated roots (SEP-2577); explicit project parameter is the forward path.
    This remains as backward-compatibility fallback with timeout to prevent hangs.
    """
    if ctx is None:
        return None
    try:
        sess = getattr(ctx, "session", None)
        if sess is None or not hasattr(sess, "list_roots"):
            return None
        # Timeout is critical: bare clients may hang indefinitely without it.
        result = await asyncio.wait_for(sess.list_roots(), timeout=_ROOTS_TIMEOUT_SECONDS)
        for r in (getattr(result, "roots", None) or []):
            slug = slug_from_path(_uri_to_path(getattr(r, "uri", None)))
            if slug:
                return slug
    except Exception:   # Including TimeoutError: any failure degrades gracefully.
        return None
    return None


def _board_exists(slug):
    """Best-effort existence check supplied by app/wiring.

    Returns True/False, or None when the runtime can't check (no hermes_cli) — in
    which case the caller must NOT guard.
    """
    exists = _PORTS.get("board_exists")
    if exists is None:
        return None
    try:
        return exists(slug)
    except Exception:  # noqa: BLE001
        return None


def _known_boards():
    known = _PORTS.get("known_boards")
    if known is None:
        return []
    try:
        return known()
    except Exception:  # noqa: BLE001
        return []


async def slug_only(ctx=None, *, project=None):
    """Resolve project slug only (no board-existence guard).

    For per-project assets (squad/memory) that exist independent of board creation.
    """
    if project:
        s = normalize(project)
        if s:
            return s
    return await _roots_slug(ctx)


async def resolve(ctx=None, *, project=None, board=None, exists_check=None):
    """Return canonical project/board scope.

    Explicit board > explicit project > roots (deprecated fallback) > error.
    board is `<project>/<unit>` (fine-grained); project is single slug (coarse-grained).

    See docs/design/2-interfaces/boundaries.md.
    """
    # When both board and project are passed, board takes precedence (finer-grained scope).
    if board:
        parts = str(board).strip().split("/", 1)
        if len(parts) == 2:
            project_slug, unit_slug = normalize(parts[0]), normalize(parts[1])
            if project_slug and unit_slug:
                return {"board": "%s/%s" % (project_slug, unit_slug), "via": "explicit"}
        return {"error": "board must be <project>/<unit>; got %r" % board}
    if project:
        s = normalize(project)
        if s:
            return {"board": s, "via": "explicit"}
    s = await _roots_slug(ctx)                       # DEPRECATED fallback (SEP-2577)
    if s:
        return {"board": s, "via": "roots"}
    # Error message teaches explicit project parameter (MCP-standard forward path, not deprecated roots).
    return {"error": "Cannot determine project: pass explicit project=<name> parameter. "
                     "Implicit fallback to global board would risk cross-project data leak."}
