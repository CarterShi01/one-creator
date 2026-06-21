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

try:
    import projects_registry as _registry
except Exception:  # noqa: BLE001 — registry optional; dir→slug falls back to marker/remote/basename
    _registry = None


def _registry_slug(path):
    """注册表反查(中心化权威):某 local_workdir == path 的项目 → slug,否则 None。
    .oc-project marker 已迁入 registry,所以本地身份优先走注册表显式映射。"""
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
    """Project-side slug anchor, first non-comment line → slug. Host- & clone-dir-name-
    independent, **git not required** (a plain file in any dir) — the robust cross-machine
    key for non-git projects (ADR 0039). Unified location `.oc/project`; legacy single-file
    `.oc-project` still read for back-compat. New writers use `.oc/project`."""
    for rel in (".oc/project", ".oc-project"):   # 统一 .oc/ 优先;legacy 单文件兜底
        try:
            p = os.path.join(root, rel)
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
      projects registry (centralized, .oc-project 迁入此) > .oc-project marker (legacy) >
      git remote name (unifies clones/worktrees) > dir name.
    Any plain dir is a project = its folder name; a git repo is one project across all its
    worktrees/clones; the registry pins a custom / cross-machine slug (ADR 0004)."""
    if not path:
        return None
    p = os.path.abspath(os.path.expanduser(path))
    root = _git_root(p)
    proj_root = root or (p if os.path.isdir(p) else os.path.dirname(p) or p)
    # 中心化注册表反查优先(launch 路径或 git root 命中);marker 留作 legacy 兜底。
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


def _board_exists(slug):
    """Best-effort existence check via kanban_tools (lazy import so this module stays
    dependency-light and offline-testable). Returns True/False, or None when it can't
    check (no hermes_cli) — in which case the caller must NOT guard."""
    try:
        import kanban_tools as K
        return K.board_known(slug)
    except Exception:
        return None


def _known_boards():
    try:
        import kanban_tools as K
        return K.known_boards()
    except Exception:
        return []


async def slug_only(ctx=None, *, project=None):
    """Resolve just the project slug — **no board-exists guard** (unlike resolve()).
    For per-project assets (squad/memory, ADR 0039) that exist independent of whether a
    kanban board was created yet: explicit project > roots(launch dir) > None."""
    if project:
        s = normalize(project)
        if s:
            return s
    return await _roots_slug(ctx)


async def resolve(ctx=None, *, project=None, board=None, exists_check=None):
    """Return {"board": slug, "via": …} for the request, or {"error": …}.

    explicit project/board > roots(CC launch dir → project root) > error.
    Convention: slug == kanban board name.

    Alignment guard (两侧对齐): 脑侧 board 是人显式建的(current/?board=);手侧目录
    派生的 slug 若不匹配,connect() 会**静默新建**一个分叉 board.db。所以当 slug 是
    【自动从 roots 识别】且 Hermes 里**没有**这个 board 时,不静默放行,而是报响亮错误,
    列出现有 board,提示用 .oc-project / 显式 project= 对齐。**显式传 project= 视为用户
    断言意图(允许首次创建),不拦。** exists_check 可注入(测试)。"""
    check = exists_check or _board_exists
    explicit = project or board
    if explicit:
        s = normalize(explicit)
        if s:
            return {"board": s, "via": "explicit"}   # 显式 = 信任,允许首次创建,不 guard
    s = await _roots_slug(ctx)
    if s:
        if check(s) is False:                        # 仅在能确认"不存在"时拦(None=测不了→放行)
            known = _known_boards()
            return {"error": f"自动识别到项目 '{s}',但 Hermes 看板里没有这个 board。"
                             f"现有 board:{known or '(无)'}。这通常是项目身份没对齐——"
                             f"在项目根放 .oc-project=<上面某个现有 board>,或显式传 project=;"
                             f"若确属新项目,显式传 project='{s}' 确认创建(自动识别不静默建库,以免串项目)。",
                    "resolved": s, "via": "roots", "known_boards": known}
        return {"board": s, "via": "roots"}
    return {"error": "无法确定 project:请传 project=<名字>,或确保你的客户端(如 CC)"
                     "上报 roots(roots/list)。不静默退回全局看板,以免串项目。"}
