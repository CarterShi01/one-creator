---
doc: design
title: "回流与用量 — 显式沉淀与中性事件"
status: current
canon_ref: selfcheck
summary: "学习回流由 /learn 程序引导到 Memory、Work Unit、Notebook 或 Team Draft；周回流和用量采集是显式 Worker，用量 ledger 保留原始事件并在读取时聚合。"
last_reconciled: "2026-08-25"
---

# 回流与用量

术语：[Application](../glossary.md#application) · [Capability](../glossary.md#capability) ·
[Host](../glossary.md#host) · [Module](../glossary.md#module) ·
[Module API](../glossary.md#module-api) · [Storage](../glossary.md#storage) ·
[Team](../glossary.md#team) · [WorkItem](../glossary.md#workitem)

## 它解决什么问题

会话中的稳定结论若不显式保存会消失；把整段过程自动写进长期记忆又会放大噪音。回流因此是一个
显式分流动作：调用者选择事实 owner 和影响范围，再走对应 Module 的正常写边界。

## 回流落点

`/learn` 是 `oc_app/capabilities/commands/bodies/learn.md` 中的程序性 Skill，不是绕过 Module API 的
万能写接口。它引导 Agent 选择：

| 收获 | 写入 |
|---|---|
| 项目/全局稳定事实 | Memory API `append` |
| 本期证据或材料 | Workspace API `write_work_document` |
| 个人知识条目 | Notebook API `capture` |
| 值得成为团队能力的做法 | Team API `create_draft`，由 founder 决定 |

Context 编译只读，不自动沉淀。Team draft 的批准也只记录治理决定，不直接修改代码声明；真正晋级
仍要代码 diff、校验和发布。

周回流由 `oc_app/hosts/workers/reflux_reflect.py:17` 调用固定的
`workitem/start-weekly-reflux` Capability；run id 按 ISO week 稳定生成，失败返回非零。具体生产者由
WorkItem Application 注入，结果与 ledger 走 Storage 声明的位置。

## 用量

Team usage adapter 将调用记录写入 `ledger.usage` 的只增事件流；事件保留 role/resource/hand、结果、
时间与次数等中性事实。聚合在读取/报告时计算，因为统计口径会变，原始事件不应随口径重写。

CLI/Worker Host 只处理进程交互；Team operations 的业务边界在
`oc_app/modules/team/application/operations.py:14`，具体采集/报告 adapter 由
`oc_app/bootstrap/operations.py:47` 组装。

实现锚点：`oc_app/capabilities/commands/bodies/learn.md:1`、
`oc_app/hosts/workers/reflux_reflect.py:17`、
`oc_app/modules/team/application/operations.py:14`、
`oc_app/modules/team/adapters/usage.py:1`。
