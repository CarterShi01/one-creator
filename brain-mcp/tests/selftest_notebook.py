#!/usr/bin/env python3
"""Offline selftest for brain-mcp notebook tools — isolated temp notebook dir."""
import os
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ -> brain-mcp root (resolves import _paths)
import _paths  # noqa: F401,E402  (restructure: subdirectory added to sys.path)
import notebook_tools as NB  # noqa: E402
import oc_app_bridge  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    d = tempfile.mkdtemp()
    os.environ["OC_NOTEBOOK_DIR"] = d
    NB.configure(oc_app_bridge)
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

    # -- capture: cockpit -> inbox (action plane sec 4.1) -----------------
    # This whole group is *security* assertions, not functional ones. The
    # write surface is a newly opened attack surface, and each assertion
    # maps to a real lesson learned: an un-sanitized slug flowing into
    # os.path.join (bit us once in intent), automation overwriting a
    # human's notes, and an unsourced "conclusion" being untraceable
    # three weeks later.
    cap = NB.capture(body="root cause was X", context_view="workitem", context_selection="wi-0142")
    check("capture 落 inbox/ 且返回 relpath",
          cap.get("ok") and cap["relpath"].startswith("inbox/"), str(cap.get("relpath")))
    body = open(os.path.join(d, cap["relpath"]), encoding="utf-8").read()
    check("capture 写入 frontmatter + provenance",
          "kind: fleeting" in body and "wi-0142" in body and "status: inbox" in body)
    check("capture 正文原样落盘", body.rstrip().endswith("root cause was X"))

    check("capture 拒绝路径穿越(inbox_scope)",
          "error" in NB.capture(body="x", inbox_scope="../../etc"),
          str(NB.capture(body="x", inbox_scope="../../etc")))
    check("capture 拒绝过深 inbox_scope", "error" in NB.capture(body="x", inbox_scope="a/b/c/d"))
    check("capture 拒绝空正文", "error" in NB.capture(body="   "))
    check("capture 拒绝未知 note_kind", "error" in NB.capture(note_kind="whatever", body="x"))
    check("deposit 必须带 source_ref", "error" in NB.capture(note_kind="deposit", body="x"))
    check("deposit 带 source_ref 则放行",
          NB.capture(note_kind="deposit", body="x", source_ref="records://r1").get("ok"))

    # append-only: even two writes within the same second must land as two
    # separate files -- never overwrite
    a = NB.capture(body="one")
    b = NB.capture(body="two")
    check("capture 撞名不覆写(append-only)",
          a.get("ok") and b.get("ok") and a["relpath"] != b["relpath"],
          f'{a.get("relpath")} vs {b.get("relpath")}')

    p = NB.capture(body="partner note", inbox_scope="partner/alice", author="alice")
    check("partner 落隔离目录并署名",
          p.get("ok") and p["relpath"].startswith("inbox/partner/alice/")
          and "alice" in open(os.path.join(d, p["relpath"]), encoding="utf-8").read(),
          str(p.get("relpath")))

    shutil.rmtree(d, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp notebook tools: search/read/contain + capture(append-only/containment) sound.")


if __name__ == "__main__":
    main()
