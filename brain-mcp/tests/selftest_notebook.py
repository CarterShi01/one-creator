#!/usr/bin/env python3
"""Offline selftest for brain-mcp notebook tools — isolated temp notebook dir."""
import os
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)
import notebook_tools as NB  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    d = tempfile.mkdtemp()
    os.environ["OC_NOTEBOOK_DIR"] = d
    os.makedirs(os.path.join(d, "knowledge"))
    with open(os.path.join(d, "knowledge", "mcp.md"), "w", encoding="utf-8") as f:
        f.write("# MCP\nMCP 用 OAuth 2.1 做鉴权\n")
    with open(os.path.join(d, "daily.md"), "w", encoding="utf-8") as f:
        f.write("# Daily\n今天学了 tailscale 传输\n")

    s = NB.search("oauth")
    check("notebook search 命中 knowledge/mcp.md",
          any(h["file"].endswith("mcp.md") for h in s["hits"]), str(s["count"]))
    r = NB.read("knowledge/mcp.md")
    check("notebook read 返回内容", "OAuth" in r.get("content", ""), r.get("file"))
    esc = NB.read("../../../etc/passwd")
    check("notebook read 防越界", "error" in esc, str(esc)[:40])
    lst = NB.list_()
    check("notebook list 含 2 md", lst.get("count") == 2, str(lst.get("count")))
    check("notebook search 空 query → error", "error" in NB.search(""))

    shutil.rmtree(d, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp notebook tools: search/read/contain sound (offline).")


if __name__ == "__main__":
    main()
