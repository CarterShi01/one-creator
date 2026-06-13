#!/usr/bin/env python3
"""Offline selftest for learning reflux (ADR 0021).

Two halves:
  A. DETERMINISTIC deposit + digest + request construction — pure/offline, no network.
     Uses a temp HERMES_HOME so memory/projects/reflux all resolve under it.
  B. LIVE replay (opt-in) — only runs if OC_REFLUX_LIVE=1 and an API server is reachable;
     otherwise SKIPPED. Verifies an injected digest lands a memory-enabled (skip_memory=False)
     primary turn. (The container-side end-to-end is driven separately; this is a smoke.)

Run:  python3 brain-mcp/selftest_reflux.py
"""
import os
import sys
import tempfile
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def section_a_offline():
    import importlib
    d = tempfile.mkdtemp()
    os.environ["HERMES_HOME"] = d
    # reload so module-level nothing caches; functions read env at call-time anyway
    import reflux
    importlib.reload(reflux)

    # --- deposit: durable write + queue ---
    r = reflux.deposit("CC 验证 plan_commit 与升级版 hermes_cli API 兼容", slug="one-creator",
                       title="兼容性")
    check("deposit 持久化成功(项目记忆)", r.get("persisted", {}).get("ok") is True, str(r.get("persisted"))[:60])
    mem_file = os.path.join(d, "projects", "one-creator", "memory.md")
    check("deposit 写进 hermes-home/projects/<slug>/memory.md(可移植)",
          os.path.isfile(mem_file) and "plan_commit" in open(mem_file, encoding="utf-8").read())
    check("deposit 排进每周待回放队列", r.get("queued", {}).get("ok") is True)
    pending = reflux._pending_path()
    check("pending 含本条(锚在 memories 根下,UID 一致)",
          os.path.isfile(pending) and "兼容性" in open(pending, encoding="utf-8").read())
    check("deposit 空内容→error", "error" in reflux.deposit(""))

    # --- deposit default slug (no slug → OC_REFLUX_SLUG/OC_PROJECT/one-creator) ---
    os.environ["OC_REFLUX_SLUG"] = "demo-proj"
    r2 = reflux.deposit("用默认 slug 的一条")
    check("deposit 默认 slug 生效", r2.get("persisted", {}).get("slug") == "demo-proj",
          str(r2.get("persisted", {}).get("slug")))
    os.environ.pop("OC_REFLUX_SLUG", None)

    # --- digest ---
    dig = reflux.build_digest()
    check("build_digest 含已排队内容", "plan_commit" in dig and "默认 slug" in dig)

    # --- request construction (the injection contract) ---
    body, headers = reflux.build_request("本周摘要 X", model="brain-model")
    check("request: X-Hermes-Session-Key 头(长期记忆 scoping)", "X-Hermes-Session-Key" in headers)
    check("request: X-Hermes-Session-Id 头(跨周续上下文)", "X-Hermes-Session-Id" in headers)
    check("request: system=回流框架(指示更新记忆/skill)",
          body["messages"][0]["role"] == "system" and "memory" in body["messages"][0]["content"])
    check("request: user=摘要原文", body["messages"][1]["content"] == "本周摘要 X")
    check("request: 带 model", bool(body.get("model")))

    # --- replay dry-run (no network) ---
    dry = reflux.replay(dry_run=True, api_key="testkey", base_url="http://x:8642")
    check("replay dry-run: 打 /v1/chat/completions(api_server primary turn 入口)",
          dry.get("url", "").endswith("/v1/chat/completions"))
    check("replay dry-run: 带 Authorization Bearer(API_SERVER_KEY)",
          dry.get("headers", {}).get("Authorization") == "Bearer testkey")
    # --- 回归 BUG-7:默认 base_url 走网关(HERMES_API_URL),不是 localhost(跨容器=Connection refused)---
    for k in ("OC_REFLUX_BASE_URL", "HERMES_API_URL"):
        os.environ.pop(k, None)
    os.environ["HERMES_API_URL"] = "http://hermes-agent:8642"
    d2 = reflux.replay(dry_run=True, digest="probe")   # no base_url → must use HERMES_API_URL
    check("replay 默认 base_url 用 HERMES_API_URL 网关(非 localhost)",
          d2.get("url") == "http://hermes-agent:8642/v1/chat/completions", d2.get("url"))
    os.environ["OC_REFLUX_BASE_URL"] = "http://gw:9000"
    d3 = reflux.replay(dry_run=True, digest="probe")
    check("replay OC_REFLUX_BASE_URL 优先于 HERMES_API_URL",
          d3.get("url") == "http://gw:9000/v1/chat/completions", d3.get("url"))
    os.environ.pop("OC_REFLUX_BASE_URL", None); os.environ.pop("HERMES_API_URL", None)

    # --- replay with empty pending → skipped (rotate first to empty it) ---
    reflux._rotate_pending()
    check("replay 空队列→skipped(不空发)", "skipped" in reflux.replay(api_key="k"))

    # --- rotate archives, never deletes ---
    reflux.deposit("再来一条供 rotate 测试", slug="one-creator")
    moved = reflux._rotate_pending()
    check("rotate: pending→shipped/ 且 pending 清空",
          moved and not os.path.isfile(pending)
          and os.path.isdir(os.path.join(reflux._reflux_dir(), "shipped")))

    shutil.rmtree(d, ignore_errors=True)
    os.environ.pop("HERMES_HOME", None)


def section_b_live():
    if os.environ.get("OC_REFLUX_LIVE") != "1":
        print("\n⏭  SKIP 在线段(B):设 OC_REFLUX_LIVE=1 且容器内可达 :8642 才跑(端到端另由脚本驱动)。")
        return
    import reflux
    res = reflux.replay(digest="【selftest】请把『reflux selftest 在线探针已通』记进项目记忆。",
                        session_key="oc-reflux-selftest", session_id="oc-reflux-selftest",
                        rotate=False)
    check("replay 在线: api_server 200(memory-enabled primary turn)", res.get("ok") is True,
          str(res.get("status") or res.get("error"))[:80])


def main():
    section_a_offline()
    section_b_live()
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ reflux(ADR 0021):deposit 可移植持久化 + 每周摘要 + replay 注入契约 正确。")


if __name__ == "__main__":
    main()
