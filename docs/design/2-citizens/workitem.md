---
doc: design
title: "WorkItem — 一次完整业务改变，从建卡到验收"
status: current
domains: [workitem]
canon_ref: citizens
owns: [workitem]
summary: "WorkItem 是「这件事做完了没有」的唯一答案所在：它持目标与验收，用只增不改的台账记过程，用卡片图拆执行，由不绑定具体手的 Runner 领租约执行。"
last_reconciled: "2026-08-17"
---

# WorkItem

## 它解决什么问题

让 agent 干活，最难的不是让它开始，是**知道它有没有干完、干成了没有**。只有"任务"概念的
系统会退化成一堆永远 in-progress 的条目：没人写下当初要什么，于是没人能判断现在够不够。

[WorkItem](../glossary.md#workitem) 把"要什么"在开工前固定下来（目标 + 验收标准 + 明确排除项），
过程只往一本**只增不改**的台账里记，结束时拿台账对验收标准——判断变成一次比对，不是一场讨论。

## 住哪

结构化字段住中央 SQLite（`brain-mcp/kernel/oc_store.py:54` 的 `workitem` 表）。
这一期产生的正文——上下文、产出、卡片——住 [Storage](../glossary.md#storage) 里对应的
[Work Unit](../glossary.md#work-unit) 目录。两者的分界是**有没有界**：字段有界所以进库，
正文无界所以进文件树。

## 事实模型

它住 `project/workitem/`：主键就是 `workitem://<project>/<id>`，**没有哪个 WorkItem 在项目之外**。
目录说的是它归属哪条线，不是谁拥有它——[Project](../glossary.md#project)（见 [`project.md`](project.md)）没有完成态，
「做完了没有」的答案只在这里，租约、卡片图与 Runner 也全挂在这里。

对象定义在 `project/workitem/model.py`，23 个字段。核心的几组：

- **要什么**：`objective` · `ask`（含 `success_criteria` 与 `not_this`）。
  类上有一条不变量强制 `not_this` 不许复述 `success_criteria`（`project/workitem/model.py:293`）——
  把"不要什么"写成"要什么"的同义反复，等于没有排除项。
- **归属**：`project_ref` · `goal_refs`。
- **状态**：`status`，只有三个值 `active` / `accepted` / `canceled`，且只能经状态迁移操作
  改（`project/workitem/model.py:193`）。没有 in-progress——**开了就是在做，没有第四种情况**。
- **执行绑定**：`binding_state`（`pending` / `bound` / `failed`）· `board_ref` · `root_card_ref`
  （`project/workitem/model.py:187`）。类上有一条三方一致性不变量（`project/workitem/model.py:356`）：
  绑定状态、卡片根引用与错误信息三者不许互相矛盾。
- **台账**：`ledger`，只增不改。

## 能做什么

八个操作，定义在 `project/workitem/manager.py`：

| 操作 | 形式 | [approval](../glossary.md#approval) |
|---|---|---|
| `create` | `@write(mode="create")` + 请求幂等 | 人确认 |
| `update` | `@write` + CAS | 人确认 |
| `accept` | `@transition` + 同次落验收证据 | 人确认 |
| `cancel` | `@transition` | 人确认 |
| `ledger-append` | `@append`，按 identity 去重 | WorkItem 作用域 |
| `ledger-ack` | `@amend`，只改已有条目的 `acked` | WorkItem 作用域 |
| `record-planner` | `@write`，内部字段 | WorkItem 作用域 |
| `bind-runtime` | `@write`，内部字段 | WorkItem 作用域 |

**注意 `create` 的形式是 `mode="create"` 而不是 upsert**（`project/workitem/manager.py:267`）：
建 WorkItem 只能建、不能顺手改一个已存在的。台账只能经 `@append` 长——
显式把 `changes` 塞进 `update` 会被拒，这是有意的。

## 读面

五个稳定地址：`workitem://{project}/{workitem}` · `workitem://{project}/{workitem}/context` ·
`board://{project}/mine`（我的看板，`project/workitem/manager.py:231`）·
`work://{project}/{path}`（Work Unit 里的文件）· `artifact://{workitem}/{artifact}`。

## 这一期的文档

一个 Work Unit 里该有哪些文档，由 `project/workitem/core/documents.yaml` 声明，不是约定俗成：
Work Unit 的 `context/` 下 `spec.md`、`plan.md` 与 `acceptance.md` 必备，
`reports/` 下按需产出报告（kind 限于 `qa` / `review` / `handoff`）。收尾时这些内容往哪沉淀，也在同一份声明里
（`harvest_destinations`）。

## 怎么真的跑起来

WorkItem 自己**不执行任何东西**。它只持业务事实；跑起来这件事分给三方，各自拥有不同的东西：

```
WorkItem（业务事实）
   │ 拆
   ▼
[Backlog](../glossary.md#backlog)（卡片与依赖图，住 Work Unit）    ← brain-mcp/domains/execution/backlog_backend.py:1
   │ 排序与定序
   ▼
oc.db（work_lease 租约表）                  ← brain-mcp/kernel/oc_store.py:103
   │ 领
   ▼
[Runner](../glossary.md#runner)（不绑定具体[手](../glossary.md#hand)）                       ← runner/oc_runner/supervisor.py
   │ 驱动
   ▼
Hand（Claude Code / Codex / Hermes，可换）   ← runner/oc_runner/drivers/
```

**卡片用 markdown 而不是数据库**，因为它需要被人直接看、直接改，也需要跟着 Work Unit
一起被备份和恢复。`backlog_backend.py` 是一层薄封装，不 fork 上游。

**定序权在 `oc.db`**，因为并发领取需要一个单点来裁决谁拿到。租约表带过期索引
（`oc_store.py:113`），拿了不干活的会自然释放。

**Runner 只有一个 supervisor 在轮询和领取**（`runner/oc_runner/supervisor.py:3`），
worker 线程不碰这件事——避免多个线程同时去抢同一张卡。租约续期由 supervisor 统一做
（`supervisor.py:89`），默认最短 5 秒一轮。

**手是可插拔的驱动**：`runner/oc_runner/drivers/` 下 `hermes_acp.py`、`gateway_acp.py`、
`process_json.py` 三个。换一只手 = 加一个驱动，WorkItem 这一层一个字不改。

## 边界

WorkItem **不拥有**：卡片正文（归 Backlog）、租约与运行事件（归 `oc.db`）、
上下文正文（归 [`memory.md`](memory.md)）、谁来做（归 [`team.md`](team.md)）。
它拥有的只有"要什么、做完没有、过程里发生过什么"。
