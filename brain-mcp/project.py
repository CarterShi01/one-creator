"""brain-mcp · project — resolve the canonical project (scope) for each request.

ADR 0004: "project" is the single scope axis. Each client expresses it differently
— CC = the launch DIRECTORY (via MCP roots/list); Codex/desktop = a SELECTED name;
any client may pass it explicitly. This module maps all of them to ONE canonical
slug, which by convention IS the kanban board (and later the memory namespace).

Resolution priority (per request):
  1. explicit `project` (or `board`) param — override / name-based clients (Codex).
  2. MCP roots/list (the dir CC was launched from) → git repo root → slug — auto, CC.
  3. no info → {"error": …}; NEVER silently fall back to a global board (that串项目).

Path → slug uses the GIT REPO ROOT when the path is inside a repo, so multiple
worktrees of the SAME repo resolve to the SAME project (one shared board/memory) —
the correct semantics for parallel work on one project (ADR 0004 §parallelism).

roots/list is per-MCP-session, so one shared HTTP brain-mcp serving N parallel CC
sessions scopes each to its own project automatically.
"""
import os
import re
import subprocess
import urllib.parse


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


def slug_from_path(path):
    """A filesystem path → canonical project slug (git repo root basename, else dir)."""
    if not path:
        return None
    p = os.path.abspath(os.path.expanduser(path))
    root = _git_root(p) or (p if os.path.isdir(p) else os.path.dirname(p))
    return normalize(os.path.basename(root.rstrip("/")))


def _uri_to_path(uri):
    if not uri:
        return None
    if uri.startswith("file://"):
        return urllib.parse.unquote(urllib.parse.urlsplit(uri).path) or None
    if uri.startswith("/"):
        return uri
    return None


async def _roots_slug(ctx):
    """Ask the client (CC) for roots/list → slug from the first usable root.
    Defensive: any failure (client has no roots capability, transport hiccup) → None."""
    if ctx is None:
        return None
    try:
        sess = getattr(ctx, "session", None)
        if sess is None or not hasattr(sess, "list_roots"):
            return None
        result = await sess.list_roots()
        for r in (getattr(result, "roots", None) or []):
            slug = slug_from_path(_uri_to_path(getattr(r, "uri", None)))
            if slug:
                return slug
    except Exception:
        return None
    return None


async def resolve(ctx=None, *, project=None, board=None):
    """Return {"board": slug, "via": …} for the request, or {"error": …}.

    explicit project/board > roots(CC launch dir → repo root) > error.
    Convention: slug == kanban board name. Unknown slug auto-provisions an empty
    board on first use (kanban_db.connect auto-inits) — so any dir becomes a project.
    """
    explicit = project or board
    if explicit:
        s = normalize(explicit)
        if s:
            return {"board": s, "via": "explicit"}
    s = await _roots_slug(ctx)
    if s:
        return {"board": s, "via": "roots"}
    return {"error": "无法确定 project:请传 project=<名字>,或确保你的客户端(如 CC)"
                     "上报 roots(roots/list)。不静默退回全局看板,以免串项目。"}
