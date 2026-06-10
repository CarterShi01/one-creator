"""brain-mcp · project — resolve the canonical project (scope) for each request.

ADR 0004: "project" is the single scope axis. Each client expresses it differently
— CC = the launch DIRECTORY (via MCP roots/list); Codex/desktop = a SELECTED name;
any client may pass it explicitly. This module maps all of them to ONE canonical
slug, which by convention IS the kanban board (and later the memory namespace).

Resolution priority (per request):
  1. explicit `project` (or `board`) param — override / name-based clients (Codex).
  2. MCP roots/list (the dir CC was launched from) → git repo root → slug — auto, CC.
  3. no info → {"error": …}; NEVER silently fall back to a global board (that串项目).

Path → slug uses the REPO IDENTITY, not the host path, so the SAME project resolves
to the SAME board no matter which machine/path/clone-dir-name it lives in (Ubuntu
`/home/.../one-creator`, a Mac `/Users/x/dev/one-creator`, a `git worktree`, or a
clone renamed `oc2` all map to one board). Identity priority, inside a git repo:
  a. `.oc-project` marker file at repo root (one non-comment line = canonical slug) —
     explicit, offline, host- & clone-name-independent; the override of last resort.
  b. git `remote.origin.url` repo name — identity-derived; every clone/worktree of one
     repo shares it regardless of local dir name. THIS is what makes cross-machine work.
  c. git repo-root basename — fallback for local-only repos with no remote/marker.
Outside any git repo: the directory basename (a bare dir still becomes a project).

Why not the old plain-basename: `git worktree`s each have their OWN toplevel basename,
so basename alone did NOT actually unify worktrees (the docstring's old promise); and a
clone renamed on another machine would silently fork into a second board. Identity fixes
both — see brain-mcp/selftest_project.py and team/harness/cc/README.md (跨机寻址).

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


def _marker_upwards(path):
    """Walk UP from path looking for `.oc-project` — works for ANY directory, git or not.
    The marker is the cross-cutting truth source both OC (board naming) and hands
    (this resolver) honor, so a project need NOT be a git repo (ADR 0004)."""
    d = os.path.abspath(path if os.path.isdir(path) else os.path.dirname(path) or ".")
    home = os.path.abspath(os.path.expanduser("~"))
    prev = None
    while d and d != prev:
        slug = _marker_slug(d)
        if slug:
            return slug
        if d in (home, "/"):          # don't climb above $HOME / root looking for a stray marker
            break
        prev, d = d, os.path.dirname(d)
    return None


def slug_from_path(path):
    """A filesystem path → canonical project slug by IDENTITY, not host path. Priority:
    .oc-project marker (any dir, walked upward) > git remote name > git repo basename >
    plain dir basename. Same project → same slug on any machine/path/clone-name, and a
    project can be ANY directory, not only a git repo (ADR 0004; 跨机对齐)."""
    if not path:
        return None
    p = os.path.abspath(os.path.expanduser(path))
    marker = _marker_upwards(p)               # explicit truth, git or not — top priority
    if marker:
        return marker
    root = _git_root(p)
    if root:
        return _git_remote_slug(root) or normalize(os.path.basename(root.rstrip("/")))
    base = p if os.path.isdir(p) else os.path.dirname(p)
    return normalize(os.path.basename(base.rstrip("/")))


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
