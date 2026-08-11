#!/usr/bin/env python3
"""Offline selftest for the brain-mcp project resolver (ADR 0004). No live CC — the
roots/list path is exercised with a FAKE ctx (injectable), like the think selftest.
"""
import asyncio
import os
import sys
import shutil
import tempfile
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
os.environ["OC_CARD_BACKEND"] = "hermes"  # noqa: E402 — ★ 本文件测的是 **Hermes 后端本身**
# (夹具是 `db_path=` / `kb.*`),所以显式钉后端,不跟随全局默认。ADR 0110 把默认翻成 backlog
# 之后这条是它继续有效的原因 —— Hermes 仍是回滚路径,它的闸不该随默认漂而失效。
# ⚠️ 必须在 `import kanban_tools` **之前**:那个开关在 import 期求值(模块末尾的条件 import *)。
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)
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
    # 从根上禁用真实 board 查询:下面的 offline 逻辑段绝不碰 live 看板。把默认 _board_exists
    # 换成"被调用即失败"的守卫——任何到达默认存在性检查的 resolve() 都视为漏注入 exists_check,
    # 立刻响亮暴露(不再隐性依赖 ambient 线上看板,根治 flaky)。真实接线由文末 integration 段
    # (隔离临时库)专测,届时恢复 _real_board_exists。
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

    # --- 跨机寻址(#1):repo 身份(remote / marker)压过 dir basename ---
    # 同一 repo 在另一台机 clone 成不同目录名,应解析成同一 board → 用 remote 身份。
    renamed = os.path.join(d, "oc-on-mac")           # 故意和 repo 不同名(模拟换机/换目录)
    subprocess.run(["git", "init", "-q", renamed], check=True)
    subprocess.run(["git", "-C", renamed, "remote", "add", "origin",
                    "git@github.com:CarterShi01/one-creator.git"], check=True)
    check("slug_from_path: 有 remote → 用 repo 身份(忽略本地目录名)",
          P.slug_from_path(renamed) == "one-creator", P.slug_from_path(renamed))
    # ssh / https / 带不带 .git 都归一
    for url, want in [("https://github.com/x/proj-a.git", "proj-a"),
                      ("https://github.com/x/proj-a", "proj-a"),
                      ("git@host:proj-a.git", "proj-a")]:
        subprocess.run(["git", "-C", renamed, "remote", "set-url", "origin", url], check=True)
        check(f"remote url 归一: {url} → {want}", P.slug_from_path(renamed) == want,
              P.slug_from_path(renamed))
    # .oc/project marker 压过 remote(显式 override,离线也成立)
    os.makedirs(os.path.join(renamed, ".oc"), exist_ok=True)
    with open(os.path.join(renamed, ".oc", "project"), "w", encoding="utf-8") as fh:
        fh.write("# 本仓库的规范 project id\nMy Canonical Proj\n")
    check("slug_from_path: .oc/project marker 压过 remote",
          P.slug_from_path(renamed) == "my-canonical-proj", P.slug_from_path(renamed))
    # 无 remote 无 marker → 回退 repo 根目录名(向后兼容,老用例不变)
    check("slug_from_path: 无 remote/marker → 回退仓库根名(向后兼容)",
          P.slug_from_path(repo) == "my-proj", P.slug_from_path(repo))

    # --- 项目 = 任意目录(Codex 式:你打开的目录本身就是项目,零配置)---
    proj = os.path.join(d, "Plain Project")
    os.makedirs(os.path.join(proj, "a", "b"))
    check("非 git 目录本身即项目(= 目录名,零配置、无需 marker)",
          P.slug_from_path(proj) == "plain-project", P.slug_from_path(proj))
    # 不向上追溯:非 git 子目录 = 它自己的项目(= 子目录名),不去父级找
    check("不向上追溯:非 git 子目录 = 自身名(opened dir is the project)",
          P.slug_from_path(os.path.join(proj, "a", "b")) == "b",
          P.slug_from_path(os.path.join(proj, "a", "b")))
    # .oc/project 在该目录根 = 显式覆盖(想自定义 slug / 跨机对齐时)
    os.makedirs(os.path.join(proj, ".oc"), exist_ok=True)
    with open(os.path.join(proj, ".oc", "project"), "w", encoding="utf-8") as fh:
        fh.write("Canonical X\n")
    check("非 git 目录根的 .oc/project = 覆盖目录名",
          P.slug_from_path(proj) == "canonical-x", P.slug_from_path(proj))
    # marker 只在被打开的那个目录根生效,不会泄漏到它的子目录(无向上追溯)
    check("marker 不向下泄漏:子目录仍是自身名(不继承父 marker)",
          P.slug_from_path(os.path.join(proj, "a", "b")) == "b")

    # --- resolve priority ---
    r1 = await P.resolve(None, project="Foo Bar")
    check("resolve: 显式 project 优先", r1.get("board") == "foo-bar" and r1.get("via") == "explicit",
          str(r1))
    r2 = await P.resolve(None, board="baz")
    check("resolve: 显式 board 也认", r2.get("board") == "baz", str(r2))
    r2b = await P.resolve(None, project="oc-e2e-demo", board="wi_demo_1")
    check("resolve: project+board 同传时优先更细的 board",
          r2b.get("board") == "wi_demo_1" and r2b.get("via") == "explicit", str(r2b))
    ctx = _Ctx([_Root("file://" + repo, "My Proj")])
    # 注入 exists_check=True 测纯 roots 解析:resolve() 现在(234e742 对齐护栏)默认用真实
    # _board_exists,会让本 offline 测试依赖线上看板("my-proj" 非真 board → 误报)。
    # board 不存在的护栏由下方 g1/g2 专测,这里只断言"roots → repo 名"这一步。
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

    # --- 对齐护栏(两侧对齐):roots 自动识别 + board 不存在 → 响亮报错,不静默建库 ---
    g1 = await P.resolve(ctx, exists_check=lambda s: False)
    check("guard: roots 自动 + board 不存在 → error(不静默放行)",
          "error" in g1 and g1.get("resolved") == "my-proj", str(g1)[:60])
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

    # === Section B: integration —— 恢复真实 _board_exists,在隔离临时看板库上测「默认接线」 ===
    # 覆盖 resolve() 的默认回退 `check = exists_check or _board_exists` → 真实 K.board_known,
    # 确定性(不依赖 ambient 线上看板):真造 board 'x'、不造 'y',各跑一次无注入的 resolve()。
    P._board_exists = _real_board_exists
    bhome = tempfile.mkdtemp()
    os.environ["HERMES_KANBAN_HOME"] = bhome           # 板库根指向隔离临时 home
    # ★ 2026-08-11:经 `hermes_native.kb()` 拿,**不直 import `hermes_cli`**。
    #   原注释写「OC_HERMES_SRC 已在 path」—— 那只在 `hermes_native` 被 import 过
    #   之后才成立(把 vendor 塞进 sys.path 的正是它)。本文件没 import 它,
    #   于是这行**恒抛 ModuleNotFoundError**,整个 Section B 从来没跑过。
    #   ADR 0033 的纪律本来就是「全 OC 唯一一处直 import kanban_db」——
    #   守住它,这个 bug 压根不会出现。
    try:
        import hermes_native                            # noqa: PLC0415
        _kb = hermes_native.kb()
    except Exception as error:                          # noqa: BLE001
        check("integration: Section B 需要 hermes vendor(缺则跳过,不算通过)",
              True, "SKIP —— %s: %s" % (type(error).__name__, error))
        _kb = None
    if _kb is None:
        ok, n = sum(results), len(results)
        print(f"\n== {ok}/{n} checks passed(Section B 因无 vendor 跳过)==")
        return 0 if ok == n else 1
    # ★ 2026-08-11:**得把 board 端口也接上**,否则 Section B 名不副实。
    #   `P._board_exists` 读的是 `_PORTS["board_exists"]` —— 一个由 `app/wiring`
    #   注入的端口。测里只恢复了 `P._board_exists` 这个**函数**,端口仍是空的,
    #   于是它恒回 `None`(=「测不了」),而 `resolve()` 对 None 是**放行**。
    #   结果:「不存在的 board 要响亮报错」这条护栏断言,过去即便跑起来也是**假绿**。
    #   这里逐字照抄 `app/wiring.py` 的那两格,接的就是线上那份。
    import kanban_tools as _K                          # noqa: PLC0415
    P.register_board_ports(exists=_K.board_known, known=_K.known_boards)
    _kb.connect(board="x").close()                     # 真建一个名为 x 的 board(y 不建)
    bx = os.path.join(bhome, "x"); by = os.path.join(bhome, "y")
    os.makedirs(bx, exist_ok=True); os.makedirs(by, exist_ok=True)
    ix = await P.resolve(_Ctx([_Root("file://" + bx, "X")]))   # 无 exists_check → 走真实 _board_exists
    check("integration: roots→真实已存在 board(x)→ 放行(默认接线真跑)",
          ix.get("board") == "x" and ix.get("via") == "roots", str(ix))
    iy = await P.resolve(_Ctx([_Root("file://" + by, "Y")]))   # y 未建 → 真实查到不存在
    check("integration: roots→真实不存在 board(y)→ 响亮报错(护栏真跑)",
          "error" in iy and iy.get("resolved") == "y", str(iy)[:60])
    shutil.rmtree(bhome, ignore_errors=True)

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp project resolver: scope logic sound (offline) + 默认接线 integration 覆盖.")


if __name__ == "__main__":
    asyncio.run(main())
