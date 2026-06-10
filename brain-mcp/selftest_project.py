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
