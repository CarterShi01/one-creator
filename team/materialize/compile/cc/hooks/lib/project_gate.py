#!/usr/bin/env python3
"""project_gate.py — 会话的**项目边界**闸(PreToolUse)。

## 它回答的问题

「我这个会话在 A 目录里,怎么保证它只领 A 的卡?」

答案:**只能在手侧强制,而且只需要拦一个入口。**

### 为什么大脑侧保证不了

brain-mcp **分不清同一台机器上的两个目录** —— 它看到的是同一个 principal、
同一个 hand token、同一个 MCP 注册(`claude mcp add` 是**每机一次**,不是每项目一次)。
所以:

  · 大脑能保证的是**归属**(你只能碰你自己的卡)—— 那一层已经硬了;
  · 大脑保证不了**项目边界**,因为项目边界是一个**手侧的 cwd 事实**;
  · 而手侧唯一有强制力的东西,就是 PreToolUse hook(`squad_gate.py` 已经在这么用)。

### 为什么只拦三个入口就够

判据抄既有的那条(`work_api.scope_visible` 的注释):

  > run_id 只能从**已按 owner 过滤过的** `work_next` 拿到

同构地:**卡号只从领卡入口来。拿不到卡号就没法开始。**

    拦:  work_next / work_pending / work_changes      ← 入口
    不拦:work_context / work_signal / work_alive …    ← 它们按 board 直取,而 board 只从入口拿

**项目边界靠入口收窄保证,不靠每一步比对。** 开销也因此恒定:三个工具、一次字符串比较。

## ⚠️ 定性:这是防误伤的闸,**不是安全边界**

hook 在手侧 —— 一个坏掉的、被改过的、或者根本不是 Claude Code 的客户端,
仍然能跨项目领卡。**真正的安全边界是大脑侧的归属闸**(跨用户那条是硬的)。

这句话必须留在代码里:这个仓库已经吃过一次"两层互相以为对方在守"的亏
(ADR 0091 §6.4.1 那句"大脑侧快照本来就按 principal 裁",而两层都没裁)。
**别让下一个人以为项目边界是安全边界然后依赖它。**
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import oc_project  # noqa: E402  —— 判据只有这一份(锚),不新增第二个

# 领卡/收件箱入口。**只有这三件**,理由见模块 docstring。
GATED = ("work_next", "work_pending", "work_changes")

MCP_PREFIX = "mcp__"


def tool_of(name):
    """`mcp__brain-mcp__work_next` → `work_next`;非 MCP 工具 → None。"""
    text = str(name or "")
    if not text.startswith(MCP_PREFIX):
        return None
    rest = text[len(MCP_PREFIX):]
    return rest.split("__", 1)[1] if "__" in rest else None


def decide(tool_name, tool_input, cwd=None):
    """返回 `(action, payload)`:

        ("allow", None)          不关我事
        ("deny", 理由)           跨项目 / 无锚
        ("inject", {"project": …}) 没传 project → 补上锚

    `inject` 那条顺带修一个存量问题:不传 `project` 会走 `registry/project.py` 的
    **roots 回落**,而 MCP roots 已被官方废弃(SEP-2577),那份代码自己都标着 DEPRECATED。
    由这里注入锚之后,手侧不再走那条废弃路径。
    """
    tool = tool_of(tool_name)
    if tool not in GATED:
        return ("allow", None)

    anchor = oc_project.oc_slug(cwd)
    if not anchor:
        # 与 hooks 既有的「没锚 = 硬静默」一致:没接入 OC 的目录不该能领任何卡。
        return ("deny",
                "这个目录没有 `.oc/project` 锚 —— 它不是一个接入 OC 的项目,不能领卡。"
                "要接入先在项目根跑 `oc-init`;只是想问问题的话直接说话,不必领卡。")

    asked = str((tool_input or {}).get("project") or "").strip()
    if not asked:
        return ("inject", {"project": anchor})
    if asked != anchor:
        return ("deny",
                f"这个会话绑在项目 `{anchor}`(由 `.oc/project` 锚决定),"
                f"但这次要的是 `{asked}` 的卡。**一个会话只消费它所在项目的卡** —— "
                f"要干 `{asked}` 的活,换到那个项目的目录再开会话。\n"
                f"(这是防误伤的闸,不是安全边界;跨用户的隔离在大脑侧。)")
    return ("allow", None)


def emit(action, payload):
    """PreToolUse 的输出协议。allow 时**什么都不打印**(零噪声)。"""
    if action == "deny":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": payload,
        }}, ensure_ascii=False))
    elif action == "inject":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "allow",
            "updatedInput": payload,
        }}, ensure_ascii=False))


def main():
    try:
        event = json.loads(sys.stdin.read() or "{}")
    except Exception:  # noqa: BLE001 —— 读不懂事件就放行,门坏了不该把人锁在外面
        return 0
    tool_input = event.get("tool_input") or {}
    action, payload = decide(event.get("tool_name") or "", tool_input, event.get("cwd"))
    if action == "inject":
        payload = {**tool_input, **payload}
    emit(action, payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
