"""The messages OC Autopilot sends into an Agent session.

The first message carries everything OC returned with the claimed Task plus
the unattended rules; later messages only nudge.  The Agent reaches OC through
the MCP server named ``oc`` that the Autopilot attached to this session.
"""

from __future__ import annotations

import json

UNATTENDED_RULES = """\
你在 OC 自动驾驶的无人值守模式下运行，没有人在终端前看着你。
- 通过名为 `oc` 的 MCP 连接使用 OC：进入 `work/claim` 角色操作租约；按任务里给出的执行角色发布结论与验收证据。
- 不要在终端里等人回答。需要人决定时调用 `work/claim/ask-human`，然后每隔几分钟用 `report-progress` 查看是否已有回答。
- 每完成一个阶段，用 `report-progress` 写一句进展；它的返回里有人当前的指令（continue / pause / wait / stop），必须照做。
- 全部完成后：先发布结论与验收证据，再调用 `submit-task`。`submit-task` 返回缺少证据时，补齐后再交。
- 实在无法继续时，调用 `release-task` 并写明原因。
- 只做这一个任务，不要改动与它无关的文件。"""


def first_message(work: dict, *, machine_label: str, restart_note: str = "") -> str:
    task = work.get("task") or {}
    lease = work.get("lease") or {}
    parts = [
        f"# OC 任务 {task.get('ref') or task.get('id')}：{task.get('title') or ''}",
        "",
        UNATTENDED_RULES,
        "",
        f"本机：{machine_label}",
        f"租约令牌（每次调用 work/claim 都要带上，不要展示给任何人）：{lease.get('token')}",
        f"至少每 {lease.get('report_every_seconds') or 300} 秒调用一次 report-progress。",
    ]
    if restart_note:
        parts += ["", f"注意：{restart_note}"]
    if task.get("description"):
        parts += ["", "## 任务描述", str(task["description"])]
    if work.get("inherited"):
        parts += ["", "## 上游交接", _compact(work["inherited"])]
    if work.get("earlier_attempts"):
        parts += ["", "## 之前的尝试", _compact(work["earlier_attempts"])]
    if (work.get("control") or {}).get("note"):
        parts += ["", "## 人给出的方向", str(work["control"]["note"])]
    parts += [
        "", "## OC 给持有者的说明", str(work.get("instructions") or ""),
        "", "## 执行信息", _compact(work.get("execution") or {}),
    ]
    return "\n".join(parts)


def continue_message(round_number: int, max_rounds: int) -> str:
    return (
        f"（OC 自动驾驶：第 {round_number}/{max_rounds} 轮）这个任务还没有提交。"
        "请先调用 report-progress 查看当前指令，然后继续完成任务；"
        "完成后发布证据并 submit-task；需要人决定就 ask-human；做不下去就 release-task。"
    )


def answered_message() -> str:
    return ("（OC 自动驾驶）你提的问题已经有人回答了。调用 report-progress 读取回答，然后继续。")


def steer_message(note: str) -> str:
    return f"（OC 自动驾驶）人给出了新的方向，请照此调整后继续：\n{note}"


def _compact(value: object, limit: int = 6000) -> str:
    text = json.dumps(value, ensure_ascii=False, indent=1)
    return text if len(text) <= limit else text[:limit] + "\n…（已截断）"


__all__ = ["UNATTENDED_RULES", "answered_message", "continue_message", "first_message",
           "steer_message"]
