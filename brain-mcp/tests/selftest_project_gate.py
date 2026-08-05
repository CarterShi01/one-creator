#!/usr/bin/env python3
"""项目边界门 —— `hooks/lib/project_gate.py`(手侧 PreToolUse)。

它回答的问题:「我这个会话在 A 目录里,怎么保证它只领 A 的卡?」

**大脑侧保证不了**(它分不清同一台机器上的两个目录 —— 同一个 principal、
同一个 hand token、同一个 MCP 注册),所以只能在手侧强制;而手侧唯一有强制力的
就是 PreToolUse。本测试钉四件事:

  ① **只拦入口三件**(work_next/pending/changes)。多拦一件都是白付开销 ——
     判据是"卡号只从入口来",下游按 board 直取,拦不住也不必拦。
  ② 跨项目 → deny(这是它存在的理由)。
  ③ 没传 project → **注入锚**,而不是放行让它走已废弃的 MCP roots 回落(SEP-2577)。
  ④ 没锚 → deny(与 hooks 既有的「没锚 = 硬静默」一致)。

纯离线。Run:  PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_project_gate.py
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
_HOOK_LIB = os.path.join(os.path.dirname(HERE), "..", "team", "materialize",
                         "compile", "cc", "hooks", "lib")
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
        # ── ① 只拦入口三件 ──────────────────────────────────────────────────
        check("拦 work_next", G.tool_of("mcp__brain-mcp__work_next") == "work_next")
        for t in ("work_next", "work_pending", "work_changes"):
            act, _ = G.decide(f"mcp__brain-mcp__{t}", {"project": "proj-b"}, anchored)
            check(f"{t} 被拦", act == "deny")
        for t in ("work_context", "work_signal", "work_alive", "work_report",
                  "work_respond", "team_commit"):
            act, _ = G.decide(f"mcp__brain-mcp__{t}", {"project": "proj-b"}, anchored)
            check(f"★ {t} **不拦**(按 board 直取,而 board 只从入口拿)", act == "allow")
        act, _ = G.decide("Bash", {"command": "ls"}, anchored)
        check("非 MCP 工具一律放行(零噪声)", act == "allow")

        # ── ② 跨项目 → deny ────────────────────────────────────────────────
        act, why = G.decide("mcp__brain-mcp__work_next", {"project": "proj-b"}, anchored)
        check("★ 跨项目领卡被拒", act == "deny")
        check("理由说得出**当前绑的是谁、要的是谁、怎么办**",
              "proj-a" in why and "proj-b" in why and "目录" in why, why)
        check("理由里写明它不是安全边界(免得下一个人依赖它)",
              "不是安全边界" in why, why)

        # ── ③ 没传 project → 注入锚 ────────────────────────────────────────
        act, payload = G.decide("mcp__brain-mcp__work_next", {}, anchored)
        check("★ 没传 project → 注入锚(不走已废弃的 roots 回落)",
              act == "inject" and payload == {"project": "proj-a"}, (act, payload))
        act, _ = G.decide("mcp__brain-mcp__work_next", {"project": "proj-a"}, anchored)
        check("传对了 → 放行", act == "allow")

        # ── ④ 没锚 → deny ──────────────────────────────────────────────────
        act, why = G.decide("mcp__brain-mcp__work_next", {"project": "proj-a"}, bare)
        check("★ 没锚的目录不能领任何卡(与「没锚 = 硬静默」一致)", act == "deny")
        check("并告诉人怎么接入", "oc-init" in why, why)

        # ── 门坏了不该把人锁在外面 ──────────────────────────────────────────
        act, _ = G.decide("", {}, anchored)
        check("工具名为空 → 放行(fail-open)", act == "allow")
        act, _ = G.decide("mcp__brain-mcp__work_next", None, anchored)
        check("tool_input 为 None → 当成没传,注入锚而不是崩", act == "inject")

        # OC_PROJECT env 覆盖(与 oc_project.oc_slug 同一条优先级)
        os.environ["OC_PROJECT"] = "proj-env"
        act, _ = G.decide("mcp__brain-mcp__work_next", {"project": "proj-env"}, anchored)
        check("OC_PROJECT env 优先于锚(判据只有 oc_slug 一份)", act == "allow")
    finally:
        os.environ.pop("OC_PROJECT", None)
        shutil.rmtree(tmp, ignore_errors=True)

    bad = results.count(False)
    print(f"\nselftest_project_gate: {results.count(True)} 过 · {bad} 败")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
