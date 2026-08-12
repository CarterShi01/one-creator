#!/usr/bin/env python3
"""Offline selftest for brain-mcp memory tools — isolated temp memory root,
no real hermes-home touched."""
import os
import sys
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ -> brain-mcp root (resolves the _paths import)
import _paths  # noqa: F401,E402  (restructure: puts subdirectories on sys.path)
import memory_tools as M  # noqa: E402  (_root() reads env per-call, so set it in main)

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    d = tempfile.mkdtemp()
    cr = tempfile.mkdtemp()
    pr = tempfile.mkdtemp()                       # project registry root, isolated from the central memory root
    os.environ["OC_MEMORY_ROOT"] = d
    os.environ["OC_CURATED_MEMORY_ROOT"] = cr
    os.environ["OC_PROJECTS_ROOT"] = pr
    os.environ.pop("HERMES_HOME", None)

    # seed global (curated) + one project namespace (project memory lives at memory/<slug>/memory.md)
    with open(os.path.join(cr, "MEMORY.md"), "w", encoding="utf-8") as f:
        f.write("# Memory\n- 用户偏好 TypeScript 严格模式\n")
    with open(os.path.join(cr, "USER.md"), "w", encoding="utf-8") as f:
        f.write("# User\nsolo founder, architect-minded\n")
    os.makedirs(os.path.join(pr, "monge-ai"))
    os.makedirs(os.path.join(d, "monge-ai"))
    with open(os.path.join(d, "monge-ai", "memory.md"), "w", encoding="utf-8") as f:
        f.write("# monge-ai\n- 蒙文整形用 FVS\n")

    # --- read ---
    r = M.read(scope="auto", slug="monge-ai")
    check("read auto 含 global(MEMORY/USER)",
          "MEMORY.md" in r["global"] and "USER.md" in r["global"])
    check("read auto 含 project monge-ai 内容", "FVS" in r["project"]["content"],
          r["project"].get("exists"))

    # --- search ---
    s1 = M.search("偏好", scope="global")
    check("search global 命中偏好",
          any("TypeScript" in h["text"] for h in s1["hits"]), str(s1["count"]))
    s2 = M.search("FVS", scope="auto", slug="monge-ai")
    check("search auto 命中 project FVS",
          any(h["source"].endswith("monge-ai/memory.md") for h in s2["hits"]))

    # --- write project (default) ---
    w = M.write("决定:dispatcher 用 60s 轮询", scope="project", slug="monge-ai")
    check("write project ok", w.get("ok") and w["file"] == "monge-ai/memory.md", str(w))
    r2 = M.read(scope="project", slug="monge-ai")
    check("write 后可读回", "60s 轮询" in r2["project"]["content"])

    # --- write global → global-notes.md, NOT the curated MEMORY.md ---
    wg = M.write("跨项目教训:别 headless claude -p", scope="global", title="cost")
    check("write global → global-notes.md",
          wg.get("ok") and wg["file"] == "_global/global-notes.md", str(wg))
    with open(os.path.join(cr, "MEMORY.md"), encoding="utf-8") as f:
        check("global write 不碰 curated MEMORY.md", "headless" not in f.read())

    # --- guards ---
    check("project write 无 slug → error", "error" in M.write("x", scope="project", slug=None))
    check("search 空 query → error", "error" in M.search(""))
    check("write 空 content → error", "error" in M.write("", scope="global"))

    # --- ADR ingest (parse a REAL docs/adr md → project memory summary) ---
    import glob
    repo = os.path.abspath(os.path.join(HERE, "..", ".."))  # restructure: tests/→brain-mcp→repo
    adr = glob.glob(os.path.join(repo, "docs", "adr", "0002-*.md"))
    if adr:
        with open(adr[0], encoding="utf-8") as f:
            md = f.read()
        ing = M.ingest_adr(md, slug="monge-ai")
        check("ingest_adr 解析真 ADR 0002", ing.get("ok") and ing.get("adr") == "0002", str(ing)[:80])
        rr = M.read(scope="project", slug="monge-ai")
        check("ingest 后项目记忆含 'ADR 0002' 摘要", "ADR 0002" in rr["project"]["content"])
        ing2 = M.ingest_adr(md, slug="monge-ai")
        check("ingest_adr 幂等(重复=deduped)", ing2.get("deduped") is True, str(ing2)[:60])
    else:
        check("(跳过 ADR ingest:未找到 docs/adr/0002)", True)
    check("ingest 无 slug → error", "error" in M.ingest_adr("---\nid: x\n---", slug=None))

    # --- list ---
    lst = M.list_(slug="monge-ai")
    gnames = {g["name"] for g in lst["global"]}
    pslugs = {p["slug"] for p in lst["projects"]}
    check("list global 含 3 文件",
          {"MEMORY.md", "USER.md", "global-notes.md"} <= gnames, str(gnames))
    check("list projects 含 monge-ai + current 标记",
          "monge-ai" in pslugs and lst["current"] == "monge-ai", str(pslugs))

    shutil.rmtree(d, ignore_errors=True)
    shutil.rmtree(cr, ignore_errors=True)
    shutil.rmtree(pr, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp memory slice: federation read/search/write/list sound (offline).")


if __name__ == "__main__":
    main()
