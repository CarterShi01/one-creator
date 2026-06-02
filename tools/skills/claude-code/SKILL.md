---
name: claude-code
description: "把编码任务下派给 Claude Code(第一只手)。改 bug / 加功能 / 重构 / 读代码时用。"
version: 0.1.0
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [coding, delegation, claude-code, hand]
    requires_tools: [terminal]
---

# Claude Code — 编码手(dispatch skill)

当用户要**改代码 / 改 bug / 加功能 / 重构 / 读一段代码**时,**不要自己手写大段代码**——
把任务下派给 Claude Code,通过内置 `terminal` 工具调它。CC 用**自己的订阅登录**直连
Anthropic(凭证在 `CLAUDE_CONFIG_DIR`,已持久化),**不经 router**。

## 工作区

- 代码只在 `/workspace`(手的物料区,= 宿主 `oc-hands-workspace`)下操作,**绝不**碰 notebook。
- 先确认目标仓库路径,例:`/workspace/demo`。

## 怎么调

最小可用形式(非交互、沙箱内跳过 CC 自己的逐项确认,由 **Hermes 的 manual 审批**做唯一人审点):

```
terminal(
  command="claude -p '把任务讲清楚,例如:修复 app.py 里 add() 的相加写成相减的 bug' \
           --dangerously-skip-permissions --output-format stream-json --verbose",
  workdir="/workspace/demo",
  timeout=300
)
```

要点:
- `-p` = 非交互(headless),一次跑完返回。
- `--dangerously-skip-permissions`:CC 在容器沙箱内放手干;**人审在 Hermes 这一层**
  (`approvals.mode: manual`,危险命令会在 webui 弹审批卡,你批了才真正执行)。
- `--output-format stream-json --verbose`:结构化输出,便于你读 CC 做了什么。
- `workdir` 指向目标仓库;CC 会在那里读写文件。

## 纪律

- 上游(Hermes)已经把任务框定了,**直接实现,别再头脑风暴/反问**。
- 任务描述要具体:文件、症状、期望。含糊就先让用户澄清,再下派。
- 跑完把 CC 的结果摘要回报给用户(改了哪些文件、是否通过)。

## 不在本步范围

- CC 自己的 `canUseTool` 闸门冒泡到 Hermes、`--resume <session>` 续接(state registry)——以后再做。
- 详细 workmode 见 `notebook/workmodes/claude-code/default.yaml`。
