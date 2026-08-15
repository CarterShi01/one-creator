#!/usr/bin/env python3
"""Offline selftest for learning reflux v2.

Pure/offline -- no network, no AIAgent. Uses explicit test roots; production resolves
Storage. Covers the brain-mcp-side surface (deposit + digest + by-role grouping +
rotate). The agent-side reflect (AIAgent skip_memory=False per role) is verified
separately (reflux-v2-design.md sec 6 / live).

Run:  python3 brain-mcp/selftest_reflux.py
"""
import os
import sys
import tempfile
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ -> brain-mcp root (resolves import _paths)
import _paths  # noqa: F401,E402  (restructure: subdirectory added to sys.path)

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    import importlib
    d = tempfile.mkdtemp()
    os.environ["OC_MEMORY_ROOT"] = os.path.join(d, "memory")
    os.environ["OC_CURATED_MEMORY_ROOT"] = os.path.join(d, "curated")
    os.environ["OC_PROJECTS_ROOT"] = os.path.join(d, "projects")
    os.environ["OC_REFLUX_DIR"] = os.path.join(d, "reflux")
    usage_ledger = os.path.join(d, "usage.jsonl")
    os.environ["OC_USAGE_LEDGER"] = usage_ledger   # isolate funnel instrumentation to a temp ledger so it's assertable
    import reflux
    import principal_ctx as PC
    importlib.reload(reflux)

    check("deposit 无 principal → not_authorized",
          reflux.deposit("无身份不得写", slug="one-creator").get("error") == "not_authorized")
    explicit = reflux.deposit("已授权身份跨 IO 边界", slug="one-creator", role="dev",
                              principal="alice", queue=False)
    check("显式授权 principal 可跨 worker 边界",
          explicit.get("persisted", {}).get("ok") is True, str(explicit))
    token = PC.set_current("alice")

    # --- deposit with role: durable project write + queue tagged [slug][role] ---
    try:
        r = reflux.deposit("CC 以 dev 身份验证 plan_commit 与升级版 hermes_cli 兼容",
                           slug="one-creator", role="dev", title="兼容性")
    finally:
        PC.reset(token)
    check("deposit 持久化成功(项目记忆,scope=project)", r.get("persisted", {}).get("ok") is True,
          str(r.get("persisted"))[:60])
    mem_file = os.path.join(d, "memory", "one-creator", "memory.md")
    check("deposit 写进显式测试 Memory 根(生产 truth 由 Storage Catalog 解析)",
          os.path.isfile(mem_file) and "plan_commit" in open(mem_file, encoding="utf-8").read())
    check("deposit 排进每周待回放队列", r.get("queued", {}).get("ok") is True)
    pending = reflux._pending_path()
    ptext = open(pending, encoding="utf-8").read() if os.path.isfile(pending) else ""
    check("pending 行带 [slug][role] 标签(供 reflect 按职责分组)", "[one-creator][dev]" in ptext, ptext[:80])
    utext = open(usage_ledger, encoding="utf-8").read() if os.path.isfile(usage_ledger) else ""
    check("deposit 漏斗事件入账(ADR 0056:kind=learn_deposit,name=slug,hand=role)",
          '"kind": "learn_deposit"' in utext and '"name": "one-creator"' in utext and '"hand": "dev"' in utext,
          utext[:100])
    check("deposit 空内容→error", "error" in reflux.deposit(""))

    # --- deposit without role -> 'general' (not tied to any specific role) ---
    token = PC.set_current("alice")
    try:
        reflux.deposit("一条没指定 role 的学习", slug="one-creator")
    finally:
        PC.reset(token)
    ptext = open(pending, encoding="utf-8").read()
    check("deposit 无 role → [general]", "[one-creator][general]" in ptext)

    # New learn destinations are deliberately outside reflux. Reflux stays the
    # project-memory + weekly-reflect path so existing hooks do not change shape.
    check("reflux deposit 仍只负责 project-memory + reflect 队列",
          r.get("persisted", {}).get("file") == "one-creator/memory.md"
          and r.get("queued", {}).get("ok") is True)

    # --- default slug ---
    os.environ["OC_REFLUX_SLUG"] = "demo-proj"
    token = PC.set_current("alice")
    try:
        r2 = reflux.deposit("用默认 slug 的一条", role="qa")
    finally:
        PC.reset(token)
    check("deposit 默认 slug 生效", r2.get("persisted", {}).get("slug") == "demo-proj",
          str(r2.get("persisted", {}).get("slug")))
    os.environ.pop("OC_REFLUX_SLUG", None)

    # --- build_digest: full text still works ---
    dig = reflux.build_digest()
    check("build_digest 含已排队内容", "plan_commit" in dig and "默认 slug" in dig)

    # --- build_digest_by_role: grouped by role (input to reflect) ---
    groups = reflux.build_digest_by_role()
    check("by-role: dev 组含 dev 那条", "dev" in groups and "plan_commit" in groups["dev"])
    check("by-role: qa 组含 qa 那条", "qa" in groups and "默认 slug" in groups["qa"])
    check("by-role: general 组含无 role 那条", "general" in groups and "没指定 role" in groups["general"])
    check("by-role: dev 组不含 qa 的(职责隔离)", "默认 slug" not in groups.get("dev", ""))

    # --- _parse_role: backward-compat with v1 ([slug] only, no role) -> general ---
    check("_parse_role v2 [slug][dev] → dev", reflux._parse_role("- (t) [one-creator][dev] x") == "dev")
    check("_parse_role v1 [slug] only → general", reflux._parse_role("- (t) [one-creator] x") == "general")

    # --- :8642 replay fully removed ---
    check("replay/build_request 已从模块删除",
          not hasattr(reflux, "replay") and not hasattr(reflux, "build_request"))

    # --- rotate archives, never deletes ---
    moved = reflux._rotate_pending()
    check("rotate: pending→shipped/ 且 pending 清空",
          moved and not os.path.isfile(pending)
          and os.path.isdir(os.path.join(reflux._reflux_dir(), "shipped")))
    check("rotate 后 by-role 空", reflux.build_digest_by_role() == {})

    shutil.rmtree(d, ignore_errors=True)
    for key in ("OC_MEMORY_ROOT", "OC_CURATED_MEMORY_ROOT", "OC_PROJECTS_ROOT",
                "OC_REFLUX_DIR", "OC_USAGE_LEDGER"):
        os.environ.pop(key, None)

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ reflux v2(ADR 0021):deposit 可移植 + [slug][role] 标签 + by-role 分组 + rotate;:8642 已删。")


if __name__ == "__main__":
    main()
