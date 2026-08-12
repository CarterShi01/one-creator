#!/usr/bin/env python3
"""Offline selftest for ContextRefResolver attribution: verifies each context-ref scheme resolves to the correct subject (workitem/project/principal) and root/branch position."""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402
from context_ref_resolver import ContextRefResolver, parse_any  # noqa: E402


class Api:
    def parse_ref(self, raw):
        if raw == "boom://x":
            raise RuntimeError("registry transient")
        return {"scheme": raw.split("://", 1)[0], "template": "sample", "params": {}}


_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


def main():
    resolver = ContextRefResolver(
        {"work", "memory", "repo", "runlog", "artifact", "boom"},
        declaration_api=Api(),
    )

    root = resolver.resolve(" work://one-creator/wi_abc123-title ")
    check("work:// unit 是 C1 root", root.subject == "workitem" and root.position == "root",
          root)
    check("work:// root_ref 归一到 unit", root.root_ref == "work://one-creator/wi_abc123-title",
          root.root_ref)
    branch = resolver.resolve("work://one-creator/wi_abc123-title/context/spec.md")
    check("work:// unit 内文件是 branch",
          branch.subject == "workitem" and branch.position == "branch", branch)
    check("branch 指回同一 root",
          branch.root_ref == "work://one-creator/wi_abc123-title", branch.root_ref)

    repo = resolver.resolve("repo://one-creator/docs/design/context-layers.md")
    check("repo:// 归 project subject", repo.subject == "project", repo)
    project_memory = resolver.resolve("memory://project/one-creator")
    check("project memory 归 project subject",
          project_memory.subject == "project"
          and project_memory.root_ref == "memory://global/MEMORY.md",
          project_memory)
    global_memory = resolver.resolve("memory://global/USER.md")
    check("global memory 根归 principal",
          global_memory.subject == "principal" and global_memory.position == "root",
          global_memory)
    runlog = resolver.resolve("runlog://one-creator/2026-08-08")
    check("runlog 归 principal subject", runlog.subject == "principal", runlog)
    artifact = resolver.resolve("artifact://wi_abc123/report")
    check("artifact 归 workitem subject", artifact.subject == "workitem", artifact)

    check("未注册 scheme 返回 None", resolver.resolve("nope://x") is None)
    boom = resolver.resolve("boom://x")
    check("声明侧临时失败不改变解析边界",
          boom is not None and boom.declaration is None and boom.scheme == "boom", boom)
    parsed = parse_any("https://example.invalid/a")
    check("parse_any 可用于外部引用,不强加 subject", parsed.scheme == "https" and parsed.subject is None,
          parsed)

    print(f"\ncontext ref resolver selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
    sys.exit(0 if all(_ok) else 1)


if __name__ == "__main__":
    main()
