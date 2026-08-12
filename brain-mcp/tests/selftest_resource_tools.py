#!/usr/bin/env python3
"""Offline selftest for learn resource destinations."""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import resource_tools as R  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    tmp = tempfile.mkdtemp()
    os.environ["OC_RESOURCE_ROOT"] = os.path.join(tmp, "resources")
    os.environ["OC_PROJECTS_ROOT"] = os.path.join(tmp, "projects")
    try:
        p = R.write_project("one-creator", "项目学习正文", kind="docs",
                            path="memory-resource-learn.md", title="Memory Resource Learn")
        check("project docs 写入成功", p.get("ok") and p["file"] == "projects/one-creator/docs/memory-resource-learn.md", str(p))
        pfile = os.path.join(tmp, "projects", "one-creator", "docs", "memory-resource-learn.md")
        check("project docs 正文落在显式隔离测试根",
              os.path.isfile(pfile) and "项目学习正文" in open(pfile, encoding="utf-8").read())

        pr = R.write_project("one-creator", "项目资源正文", kind="resources",
                             path="deploy/runbook", title="Deploy Runbook")
        check("project resources 自动补 .md",
              pr.get("file") == "projects/one-creator/resources/deploy/runbook.md"
              and pr.get("ref") == "resource://project/one-creator/resources/deploy/runbook.md", str(pr))

        c = R.write_common("通用工具正文", domain="tools", path="playwright/trace.md",
                           title="Playwright Trace")
        check("common resource 写入成功",
              c.get("ok") and c["file"] == "resources/tools/playwright/trace.md", str(c))
        cfile = os.path.join(tmp, "resources", "tools", "playwright", "trace.md")
        check("common resource 正文落在显式隔离测试根",
              os.path.isfile(cfile) and "通用工具正文" in open(cfile, encoding="utf-8").read())

        bad = False
        try:
            R.write_common("x", domain="../secret", path="x.md")
        except ValueError:
            bad = True
        check("domain 路径穿越被拒", bad)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        os.environ.pop("OC_RESOURCE_ROOT", None)
        os.environ.pop("OC_PROJECTS_ROOT", None)

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ resource tools: project/common learn destinations are contained and metadata-addressable.")


if __name__ == "__main__":
    main()
