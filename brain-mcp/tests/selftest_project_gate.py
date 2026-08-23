#!/usr/bin/env python3
"""The project boundary gate -- `hooks/lib/project_gate.py` (hand-side PreToolUse).

The question it answers: "my session is sitting in directory A, so how do I guarantee it only ever
picks up cards from A?"

The brain side can't guarantee this on its own -- it has no way to distinguish two directories on the
same machine, since they share the same principal, the same hand token, and the same MCP
registration -- so enforcement has to happen on the hand side, and PreToolUse is the only place on the
hand side with actual enforcement power. This test pins down four things:

  1. Only the three entry-point tools are intercepted (work_next/pending/changes). Intercepting
     anything beyond that is pure wasted overhead -- the rule is that a card id only ever originates
     from an entry point, and downstream calls fetch directly by board, so there's nothing further
     downstream that needs (or benefits from) interception.
  2. A cross-project attempt is denied -- this is the whole reason the gate exists.
  3. No project passed means the anchor gets injected, rather than letting the call fall through to
     the now-deprecated MCP roots fallback.
  4. No anchor at all means denied, consistent with the existing hooks rule that "no anchor" fails
     hard and silent.

Purely offline. Run: PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_project_gate.py
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
_HOOK_LIB = os.path.join(os.path.dirname(HERE), "..", "distribution", "lifecycle",
                         "claude_code", "lib")
sys.path.insert(0, os.path.abspath(_HOOK_LIB))

import project_gate as G  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    tmp = tempfile.mkdtemp()
    anchored = os.path.join(tmp, "proj-a")
    bare = os.path.join(tmp, "no-anchor")
    os.makedirs(os.path.join(anchored, ".oc"))
    os.makedirs(bare)
    with open(os.path.join(anchored, ".oc", "project"), "w", encoding="utf-8") as f:
        f.write("proj-a\n")
    os.environ.pop("OC_PROJECT", None)

    try:
        # -- 1. only the three entry-point tools are intercepted -------------------------
        check("拦 WorkExecution next-work", G.tool_of("mcp__oc-app__work-execution__next-work") == "work-execution/next-work")
        for t in ("next-work", "pending-work", "work-changes"):
            act, _ = G.decide(f"mcp__oc-app__work-execution__{t}", {"project": "proj-b"}, anchored)
            check(f"{t} 被拦", act == "deny")
        for t in ("work_context", "work_signal", "work_alive", "work_report",
                  "work_respond", "team_commit"):
            act, _ = G.decide(f"mcp__oc-app__{t}", {"project": "proj-b"}, anchored)
            check(f"★ {t} **不拦**(按 board 直取,而 board 只从入口拿)", act == "allow")
        act, _ = G.decide("Bash", {"command": "ls"}, anchored)
        check("非 MCP 工具一律放行(零噪声)", act == "allow")

        # -- 2. cross-project -> deny ----------------------------------------------------
        act, why = G.decide("mcp__oc-app__work-execution__next-work", {"project": "proj-b"}, anchored)
        check("★ 跨项目领卡被拒", act == "deny")
        check("理由说得出**当前绑的是谁、要的是谁、怎么办**",
              "proj-a" in why and "proj-b" in why and "目录" in why, why)
        check("理由里写明它不是安全边界(免得下一个人依赖它)",
              "不是安全边界" in why, why)

        # -- 3. no project passed -> inject the anchor -------------------------------------
        act, payload = G.decide("mcp__oc-app__work-execution__next-work", {}, anchored)
        check("★ 没传 project → 注入锚(不走已废弃的 roots 回落)",
              act == "inject" and payload == {"project": "proj-a"}, (act, payload))
        act, _ = G.decide("mcp__oc-app__work-execution__next-work", {"project": "proj-a"}, anchored)
        check("传对了 → 放行", act == "allow")

        # -- 4. no anchor -> deny -----------------------------------------------------------
        act, why = G.decide("mcp__oc-app__work-execution__next-work", {"project": "proj-a"}, bare)
        check("★ 没锚的目录不能领任何卡(与「没锚 = 硬静默」一致)", act == "deny")
        check("并告诉人怎么接入", "oc-init" in why, why)

        # -- a broken gate must never lock someone out entirely ---------------------------
        act, _ = G.decide("", {}, anchored)
        check("工具名为空 → 放行(fail-open)", act == "allow")
        act, _ = G.decide("mcp__oc-app__work-execution__next-work", None, anchored)
        check("tool_input 为 None → 当成没传,注入锚而不是崩", act == "inject")

        # OC_PROJECT env override (same priority order as oc_project.oc_slug)
        os.environ["OC_PROJECT"] = "proj-env"
        act, _ = G.decide("mcp__oc-app__work-execution__next-work", {"project": "proj-env"}, anchored)
        check("OC_PROJECT env 优先于锚(判据只有 oc_slug 一份)", act == "allow")
    finally:
        os.environ.pop("OC_PROJECT", None)
        shutil.rmtree(tmp, ignore_errors=True)

    bad = results.count(False)
    print(f"\nselftest_project_gate: {results.count(True)} 过 · {bad} 败")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
