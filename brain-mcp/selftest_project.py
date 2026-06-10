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
sys.path.insert(0, HERE)
import project as P  # noqa: E402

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
    # .oc-project marker 压过 remote(显式 override,离线也成立)
    with open(os.path.join(renamed, ".oc-project"), "w", encoding="utf-8") as fh:
        fh.write("# 本仓库的规范 project id\nMy Canonical Proj\n")
    check("slug_from_path: .oc-project marker 压过 remote",
          P.slug_from_path(renamed) == "my-canonical-proj", P.slug_from_path(renamed))
    # 无 remote 无 marker → 回退 repo 根目录名(向后兼容,老用例不变)
    check("slug_from_path: 无 remote/marker → 回退仓库根名(向后兼容)",
          P.slug_from_path(repo) == "my-proj", P.slug_from_path(repo))

    # --- 项目=任意目录(不止 git):非 git 目录放 .oc-project 也认 ---
    nogit = os.path.join(d, "plain-project")
    os.makedirs(os.path.join(nogit, "a", "b"))
    with open(os.path.join(nogit, ".oc-project"), "w", encoding="utf-8") as fh:
        fh.write("Plain Project X\n")
    check("slug_from_path: 非 git 目录的 .oc-project 也认(项目=任意目录)",
          P.slug_from_path(nogit) == "plain-project-x", P.slug_from_path(nogit))
    check("slug_from_path: 向上找 .oc-project(子目录继承父项目身份)",
          P.slug_from_path(os.path.join(nogit, "a", "b")) == "plain-project-x")

    # --- resolve priority ---
    r1 = await P.resolve(None, project="Foo Bar")
    check("resolve: 显式 project 优先", r1.get("board") == "foo-bar" and r1.get("via") == "explicit",
          str(r1))
    r2 = await P.resolve(None, board="baz")
    check("resolve: 显式 board 也认", r2.get("board") == "baz", str(r2))
    ctx = _Ctx([_Root("file://" + repo, "My Proj")])
    r3 = await P.resolve(ctx)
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

    shutil.rmtree(d, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp project resolver: scope logic sound (offline).")


if __name__ == "__main__":
    asyncio.run(main())
