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
  a. `.oc/project` (one non-comment line) — explicit override; host-, clone-name- and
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
    """注册表反查(中心化权威):某 local_workdir == path 的项目 → slug,否则 None。
    .oc/project marker 已迁入 registry,所以本地身份优先走注册表显式映射。"""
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
    key for non-git projects (ADR 0039). Unified, single anchor `.oc/project`."""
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
    """A DIRECTORY is a project (Codex-desktop style): the dir you open/launch in IS the
    project, identified by itself — no marker required, git not required, never walked up.
    Resolution at the project root (= git repo root if inside a repo, else the dir itself):
      projects registry (centralized, .oc/project 迁入此) > .oc/project marker (统一唯一锚) >
      git remote name (unifies clones/worktrees) > dir name.
    Any plain dir is a project = its folder name; a git repo is one project across all its
    worktrees/clones; the registry pins a custom / cross-machine slug (ADR 0004)."""
    if not path:
        return None
    p = os.path.abspath(os.path.expanduser(path))
    root = _git_root(p)
    proj_root = root or (p if os.path.isdir(p) else os.path.dirname(p) or p)
    # 中心化注册表反查优先(launch 路径或 git root 命中);marker(.oc/project)留作兜底。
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


# roots 探测的超时(秒)。为什么必须有:`sess.list_roots()` 是**等客户端回话**的往返;
# 裸客户端(不报 roots capability 的 MCP 客户端)可能**永不应答**,而 `except Exception`
# 捕不到"不返回"——它只捕异常,不捕挂起。这就是实测过的 e2e hang(signal 调用漏带 board →
# 服务端 P.resolve 在这里死等)。加超时把"不应答"变成"探测失败→走兜底",不再拖死整个请求。
_ROOTS_TIMEOUT_SECONDS = float(os.environ.get("OC_ROOTS_TIMEOUT_SECONDS", "3"))


async def _roots_slug(ctx):
    """【DEPRECATED · 兜底路径】向客户端要 roots/list → 取第一个可用 root 的 slug。

    ⚠️ **roots 已于 MCP 规范 2026-07-28 正式废弃**(SEP-2577)。规范原文:新实现
    **SHOULD NOT** 采用;现有实现 **SHOULD** 迁移到「工具参数 / resource URI / 服务端配置」。
    按 feature-lifecycle,它在该版发布后至少保留 12 个月才可能被移除。

    OC 的迁移路径**早就在手上**:每个意图工具都有 `project=` 形参,`resolve()` 的 explicit
    分支永远优先。所以本函数保留为**兜底**(老客户端仍能自动识别),但:
      ① 加了超时——见 `_ROOTS_TIMEOUT_SECONDS`,这同时修掉那个 e2e hang;
      ② 不再出现在面向手的错误提示里(错误只教 `project=`,不再教"让你的客户端报 roots");
      ③ 新代码请勿新增对它的依赖。
    Defensive: 任何失败(无 roots capability / 传输抖动 / 超时)→ None。
    """
    if ctx is None:
        return None
    try:
        sess = getattr(ctx, "session", None)
        if sess is None or not hasattr(sess, "list_roots"):
            return None
        # 超时是这里的要害:裸客户端不应答时,没有超时就是永久挂起(见常量注释)。
        result = await asyncio.wait_for(sess.list_roots(), timeout=_ROOTS_TIMEOUT_SECONDS)
        for r in (getattr(result, "roots", None) or []):
            slug = slug_from_path(_uri_to_path(getattr(r, "uri", None)))
            if slug:
                return slug
    except Exception:   # 含 asyncio.TimeoutError:超时与其余失败同等对待——降级走兜底,不拖死请求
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

    explicit project/board > roots(**DEPRECATED 兜底**) > error。
    Convention: slug == kanban board name.

    ⚠️ **roots 已于 MCP 规范 2026-07-28 废弃**(SEP-2577);官方迁移方向 = 工具参数。
    OC 的工具参数**早就有**:每个意图都带 `project=`,走的就是下面第一个分支。所以
    **显式 `project=` 是主路径,roots 只是给老客户端的兜底**(带超时,见 `_roots_slug`)。
    新代码/新客户端一律显式传 `project=`。

    Alignment guard (两侧对齐): 脑侧 board 是人显式建的(current/?board=);手侧目录
    派生的 slug 若不匹配,connect() 会**静默新建**一个分叉 board.db。所以当 slug 是
    【自动从 roots 识别】且 Hermes 里**没有**这个 board 时,不静默放行,而是报响亮错误,
    列出现有 board,提示用 .oc/project / 显式 project= 对齐。**显式传 project= 视为用户
    断言意图(允许首次创建),不拦。** exists_check 可注入(测试)。"""
    check = exists_check or _board_exists
    # `board` 是比 `project` 更细的落点(例如一活一板后的 `wi_*`)。
    # 当两者同时传入时必须优先吃 `board`,否则 `work_next` 回传了卡自己的
    # board 之后,调用方再把 `project=<项目板>` 一并带回 `work_context/work_signal`
    # 会被这里静默改回项目板,最终在错板上查卡→ `unknown task`。
    explicit = board or project
    if explicit:
        s = normalize(explicit)
        if s:
            return {"board": s, "via": "explicit"}   # 显式 = 信任,允许首次创建,不 guard
    s = await _roots_slug(ctx)                       # DEPRECATED 兜底(SEP-2577),带超时
    if s:
        if check(s) is False:                        # 仅在能确认"不存在"时拦(None=测不了→放行)
            known = _known_boards()
            return {"error": f"自动识别到项目 '{s}',但 Hermes 看板里没有这个 board。"
                             f"现有 board:{known or '(无)'}。这通常是项目身份没对齐——"
                             f"在项目根放 .oc/project=<上面某个现有 board>,或显式传 project=;"
                             f"若确属新项目,显式传 project='{s}' 确认创建(自动识别不静默建库,以免串项目)。",
                    "resolved": s, "via": "roots", "known_boards": known}
        return {"board": s, "via": "roots"}
    # 提示只教 `project=`:roots 已废弃(SEP-2577),不该再引导调用方去满足一个将被移除的特性。
    return {"error": "无法确定 project:请显式传 project=<名字>(推荐,且是 MCP 废弃 roots 后的官方方向)。"
                     "不静默退回全局看板,以免串项目。"}
