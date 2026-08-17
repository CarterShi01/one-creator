---
doc: design
title: "Runner — 给自动执行那条路"
status: current
canon_ref: surfaces
owns: [runner]
summary: "Runner 是不绑定具体手、装完默认关闭的执行器；四条纪律各对应一类真实故障——只有 supervisor 领租约、每张卡一个隔离工作区、工具策略按卡下发、需要人点头时挂起可冷恢复。"
last_reconciled: "2026-08-17"
---

# Runner

## 它解决什么问题

有些工作不需要人在场交互，只需要一个明确的任务和一个隔离的工作区去跑。用交互式的手
去做这类工作是浪费——它们要的是排队执行，不是对话。Runner 是给这类工作的第三条路。

## 不绑定具体手，装完默认关闭

[Runner](../glossary.md#runner)（`runner/`）是**不绑定具体手**的执行器（`runner/README.md`）。
它是 [Brain MCP](../glossary.md#brain-mcp) 的拉取式消费者，**不拥有任何业务真相**，装完默认关闭。

## 一次自动执行

```
Brain MCP（有待办）
   │  supervisor 轮询并领租约        runner/oc_runner/supervisor.py:17
   ▼
work_lease 表裁决谁拿到              brain-mcp/kernel/oc_store.py:103
   │  为这张卡开一个隔离工作区        runner/oc_runner/workspace.py:17
   ▼
按驱动跑一只手                        runner/oc_runner/driver.py:10
   │  需要人点头时挂起                runner/oc_runner/hitl.py:27
   ▼
结果经 Brain 写回
```

## 四条纪律，各对应一类真实故障

- **只有 supervisor 轮询和领取**，worker 线程不碰——否则多线程会抢同一张卡。
- **每张卡一个隔离的工作区**，默认是独立的 git 工作树——否则两件并行的活会互相污染。
- **工具策略按卡下发**（`runner/oc_runner/tool_policy.py:15`）——一张卡能用什么工具，
  由派卡时决定，不由执行时的手自己决定。
- **需要 [approval](../glossary.md#approval) 时挂起并可冷恢复**——机器重启不该让一件等确认的活消失。

## 换一只手要改什么

**加一个驱动，别的都不动。** `runner/oc_runner/drivers/` 下现有 `hermes_acp.py`、
`gateway_acp.py`、`process_json.py`；本地命令行的手另有各自的通道，
**默认关闭，直到那台机器显式打开**。

同样的可替换性纪律也适用于[命令面](hand-agent.md)：手的痕迹在上游全被挡住了，
公民不知道自己会被谁调用，接口层不许携带 endpoint 与路径。
