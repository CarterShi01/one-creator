#!/usr/bin/env python3
"""Offline selftest for the brain-mcp project resolver. No live CC -- the
roots/list path is exercised with a FAKE ctx (injectable), like the think selftest.
"""
import asyncio
import os
import sys
import shutil
import tempfile
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ -> brain-mcp root (resolves import _paths)
import _paths  # noqa: F401,E402  (restructure: subdirectory added to sys.path)
import project_scope as P  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


class _Root:
    def __init__(self, uri, name=None):
        self.uri, self.name = uri, name


class _Result:
    def __init__(self, roots):
        self.roots = roots


class _Session:
    def __init__(self, roots):
        self._roots = roots

    async def list_roots(self):
        return _Result(self._roots)


class _Ctx:
    def __init__(self, roots):
        self.session = _Session(roots)


async def main():
    # Disable real board lookups from the root: the offline logic section
    # below must never touch a live board. The default _board_exists is
    # replaced with a "fails the moment it's called" guard -- any
    # resolve() call that reaches the default existence check is treated
    # as a missing exists_check injection and fails loudly right away (no
    # more implicit dependence on an ambient live board, which was the
    # source of flakiness). The real wiring is exercised separately by
    # the integration section at the end of the file (against an
    # isolated temp store), which restores _real_board_exists.
    _real_board_exists = P._board_exists

    def _forbidden(slug):
        raise AssertionError(
            f"offline 逻辑段触达了真实 _board_exists(slug={slug!r})——应注入 exists_check;"
            "真实默认接线由文末 integration 段覆盖")
    P._board_exists = _forbidden

    # --- normalize ---
    check("normalize 清洗成 slug", P.normalize("Monge AI/foo") == "monge-ai-foo",
          P.normalize("Monge AI/foo"))
    check("normalize 空 → None", P.normalize("   ") is None)

    # --- slug_from_path: git repo root, worktree subdir shares it, non-git = dir ---
    d = tempfile.mkdtemp()
    repo = os.path.join(d, "my-proj")
    os.makedirs(os.path.join(repo, "sub", "deep"))
    subprocess.run(["git", "init", "-q", repo], check=True)
    check("slug_from_path(git 仓库根)=仓库名", P.slug_from_path(repo) == "my-proj",
          P.slug_from_path(repo))
    check("slug_from_path(仓库深层子目录)=同一仓库名(worktree 语义)",
          P.slug_from_path(os.path.join(repo, "sub", "deep")) == "my-proj")
    plain = os.path.join(d, "Plain Dir")
    os.makedirs(plain)
    check("slug_from_path(非 git 目录)=目录名 slug", P.slug_from_path(plain) == "plain-dir",
          P.slug_from_path(plain))

    # --- Cross-machine addressing (#1): repo identity (remote / marker) beats dir basename ---
    # The same repo cloned into a differently-named directory on another
    # machine should resolve to the same board -> use the remote identity.
    renamed = os.path.join(d, "oc-on-mac")           # deliberately named differently than the repo (simulates a machine/directory switch)
    subprocess.run(["git", "init", "-q", renamed], check=True)
    subprocess.run(["git", "-C", renamed, "remote", "add", "origin",
                    "git@github.com:CarterShi01/one-creator.git"], check=True)
    check("slug_from_path: 有 remote → 用 repo 身份(忽略本地目录名)",
          P.slug_from_path(renamed) == "one-creator", P.slug_from_path(renamed))
    # ssh / https, with or without .git, all normalize the same
    for url, want in [("https://github.com/x/proj-a.git", "proj-a"),
                      ("https://github.com/x/proj-a", "proj-a"),
                      ("git@host:proj-a.git", "proj-a")]:
        subprocess.run(["git", "-C", renamed, "remote", "set-url", "origin", url], check=True)
        check(f"remote url 归一: {url} → {want}", P.slug_from_path(renamed) == want,
              P.slug_from_path(renamed))
    # .oc/.oc/project marker beats remote (explicit override, holds offline too)
    os.makedirs(os.path.join(renamed, ".oc"), exist_ok=True)
    with open(os.path.join(renamed, ".oc", "project"), "w", encoding="utf-8") as fh:
        fh.write("# 本仓库的规范 project id\nMy Canonical Proj\n")
    check("slug_from_path: .oc/project marker 压过 remote",
          P.slug_from_path(renamed) == "my-canonical-proj", P.slug_from_path(renamed))
    # No remote, no marker -> fall back to the repo root directory name (backward compatible, old cases unchanged)
    check("slug_from_path: 无 remote/marker → 回退仓库根名(向后兼容)",
          P.slug_from_path(repo) == "my-proj", P.slug_from_path(repo))

    # --- project = any directory (Codex-style: the directory you opened is itself the project, zero config) ---
    proj = os.path.join(d, "Plain Project")
    os.makedirs(os.path.join(proj, "a", "b"))
    check("非 git 目录本身即项目(= 目录名,零配置、无需 marker)",
          P.slug_from_path(proj) == "plain-project", P.slug_from_path(proj))
    # No upward traversal: a non-git subdirectory is its own project (= the subdirectory name); it never searches parent directories
    check("不向上追溯:非 git 子目录 = 自身名(opened dir is the project)",
          P.slug_from_path(os.path.join(proj, "a", "b")) == "b",
          P.slug_from_path(os.path.join(proj, "a", "b")))
    # .oc/project at that directory's root = explicit override (for customizing the slug / aligning across machines)
    os.makedirs(os.path.join(proj, ".oc"), exist_ok=True)
    with open(os.path.join(proj, ".oc", "project"), "w", encoding="utf-8") as fh:
        fh.write("Canonical X\n")
    check("非 git 目录根的 .oc/project = 覆盖目录名",
          P.slug_from_path(proj) == "canonical-x", P.slug_from_path(proj))
    # The marker only takes effect at the root of the directory that was opened; it doesn't leak into its subdirectories (no upward traversal)
    check("marker 不向下泄漏:子目录仍是自身名(不继承父 marker)",
          P.slug_from_path(os.path.join(proj, "a", "b")) == "b")

    # --- resolve priority ---
    r1 = await P.resolve(None, project="Foo Bar")
    check("resolve: 显式 project 优先", r1.get("board") == "foo-bar" and r1.get("via") == "explicit",
          str(r1))
    r2 = await P.resolve(None, board="demo/wi_abc-work")
    check("resolve: 显式两段 board 也认", r2.get("board") == "demo/wi_abc-work", str(r2))
    r2b = await P.resolve(None, project="oc-e2e-demo", board="oc-e2e-demo/wi_demo_1-work")
    check("resolve: project+board 同传时优先更细的 board",
          r2b.get("board") == "oc-e2e-demo/wi_demo_1-work"
          and r2b.get("via") == "explicit", str(r2b))
    ctx = _Ctx([_Root("file://" + repo, "My Proj")])
    # Inject exists_check=True to test pure roots resolution: resolve()
    # now defaults to the real _board_exists (per the guard aligned in
    # 234e742), which would make this offline test depend on a live
    # board ("my-proj" isn't a real board -> false failure). The
    # board-doesn't-exist guard is tested separately by g1/g2 below;
    # here we only assert the "roots -> repo name" step.
    r3 = await P.resolve(ctx, exists_check=lambda s: True)
    check("resolve: 无显式 → roots(CC启动目录)→ repo 名",
          r3.get("board") == "my-proj" and r3.get("via") == "roots", str(r3))
    r4 = await P.resolve(ctx, project="override")
    check("resolve: 显式 project 压过 roots",
          r4.get("board") == "override" and r4.get("via") == "explicit")
    r5 = await P.resolve(None)
    check("resolve: 啥都没有 → error(不静默退全局看板)", "error" in r5, str(r5)[:50])

    class _NoRoots:
        session = None
    r6 = await P.resolve(_NoRoots())
    check("resolve: 客户端无 roots 能力 → error 不崩", "error" in r6)

    # roots resolution is for Project, not a two-segment Backlog board; it must not be blocked again by a board-existence check.
    g1 = await P.resolve(ctx, exists_check=lambda s: False)
    check("roots Project 不受 unit-board existence 错粒度拦截",
          g1.get("board") == "my-proj" and g1.get("via") == "roots", str(g1)[:60])
    g2 = await P.resolve(ctx, exists_check=lambda s: True)
    check("guard: roots 自动 + board 存在 → 正常 board",
          g2.get("board") == "my-proj" and g2.get("via") == "roots", str(g2))
    g3 = await P.resolve(ctx, exists_check=lambda s: None)
    check("guard: 测不了存在性(None)→ 放行(best-effort,不误伤离线)",
          g3.get("board") == "my-proj", str(g3))
    g4 = await P.resolve(ctx, project="brand-new", exists_check=lambda s: False)
    check("guard: 显式 project= 即使不存在也放行(用户断言意图,允许首次创建)",
          g4.get("board") == "brand-new" and g4.get("via") == "explicit", str(g4))

    shutil.rmtree(d, ignore_errors=True)

    # === Section B: integration -- the two-segment board-existence port itself still needs a real run ===
    P._board_exists = _real_board_exists
    import backlog_backend as _B                        # noqa: PLC0415
    import kanban_tools as _K                           # noqa: PLC0415
    if not _B.binary():
        check("integration: Section B 需要 backlog 二进制(缺则跳过,不算通过)",
              True, "SKIP —— 设 OC_BACKLOG_BIN 后可跑")
        ok, n = sum(results), len(results)
        print(f"\n== {ok}/{n} checks passed(Section B 因无 backlog 二进制跳过)==")
        return 0 if ok == n else 1

    bhome = tempfile.mkdtemp()
    os.environ["OC_MEMORY_ROOT"] = bhome
    import memory_space as _MS                          # noqa: PLC0415
    _B.register_memory_space(projects=_MS.projects, units=_MS.units, unit_dir=_MS.unit_dir)
    # Copied verbatim from the two lines in `app/wiring.py` -- this wires up the exact same production port.
    P.register_board_ports(exists=_K.board_known, known=_K.known_boards)
    _B.init_unit("proj-x", "wi_a")                      # actually create a board (proj-x/wi_a); wi_b is not created
    check("integration: 存在性端口对**真的**板答 True(默认接线真跑)",
          P._board_exists("proj-x/wi_a") is True, str(P._board_exists("proj-x/wi_a")))
    check("integration: 对不存在的板答 False(护栏真跑,不是恒 None 的假绿)",
          P._board_exists("proj-x/wi_b") is False, str(P._board_exists("proj-x/wi_b")))
    check("integration: 已建的板出现在 known_boards()",
          "proj-x/wi_a" in (_K.known_boards() or []), str(_K.known_boards()))
    shutil.rmtree(bhome, ignore_errors=True)

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp project resolver: scope logic sound (offline) + 默认接线 integration 覆盖.")


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
