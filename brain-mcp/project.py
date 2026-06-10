"""brain-mcp · project — resolve the canonical project (scope) for each request.

ADR 0004: "project" is the single scope axis. Each client expresses it differently
— CC = the launch DIRECTORY (via MCP roots/list); Codex/desktop = a SELECTED name;
any client may pass it explicitly. This module maps all of them to ONE canonical
slug, which by convention IS the kanban board (and later the memory namespace).

Resolution priority (per request):
  1. explicit `project` (or `board`) param — override / name-based clients (Codex).
  2. MCP roots/list (the dir CC was launched from) → git repo root → slug — auto, CC.
  3. no info → {"error": …}; NEVER silently fall back to a global board (that串项目).

A DIRECTORY *is* a project (Codex-desktop style): the dir you open / launch CC in IS
the project — no git required, no marker required, never walked up to a parent. The
project root is the git repo root when inside a repo (so all of a repo's worktrees /
clones are ONE project), otherwise the directory itself. At that project root, slug is:
  a. `.oc-project` (one non-comment line) — explicit override; host-, clone-name- and
     git-independent. Use it to pin a custom slug or align across machines.
  b. git `remote.origin.url` repo name — identity-derived; every clone/worktree of one
     repo shares it regardless of local dir name. THIS is what makes cross-machine work.
  c. the directory's own basename — the zero-config default: any plain dir = a project
     named after its folder.
So a Mac `/Users/x/dev/one-creator` and Ubuntu `/home/.../one-creator` map to one board
(via remote/marker), and a bare `~/notes` is simply project `notes`. We do NOT walk
upward hunting for a marker — the opened directory is the project, full stop.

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


def _marker_slug(root):
    """`<repo-root>/.oc-project` first non-comment line → slug. Explicit override that
    is host- & clone-dir-name-independent (the most robust cross-machine key)."""
    try:
        p = os.path.join(root, ".oc-project")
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
    """A DIRECTORY is a project (Codex-desktop style): the dir you open/launch in IS the
    project, identified by itself — no marker required, git not required, never walked up.
    Resolution at the project root (= git repo root if inside a repo, else the dir itself):
      .oc-project (explicit override) > git remote name (unifies clones/worktrees) > dir name.
    Any plain dir is a project = its folder name; a git repo is one project across all its
    worktrees/clones; .oc-project pins a custom / cross-machine slug (ADR 0004)."""
    if not path:
        return None
    p = os.path.abspath(os.path.expanduser(path))
    root = _git_root(p)
    proj_root = root or (p if os.path.isdir(p) else os.path.dirname(p) or p)
    return (_marker_slug(proj_root)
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
