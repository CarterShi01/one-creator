---
doc: audit
title: "OC Runtime Role 深层路由审计"
status: in-progress
owner: agent-interface
created: "2026-09-17"
evidence: "contexture inspect --all --json, Runtime snapshot"
---

# OC Runtime Role 深层路由审计

## 审计边界与判据

本轮审计覆盖 Runtime 对模型可见、且不属于 `team/**` 的 24 个 Role（不含 person-only `oc`）。
`team` 与其全部子 Role 按范围裁决排除。逐个核对实际下发的
`description`、`instructions`、直接 child Role/Skill/Tool；不依赖源码名称猜测。每个 Role 按以下
四项判定：入口对象/动作是否明确、与最近邻是否有边界、是否把下一层入口说清、是否错误复述 Tool
参数或业务契约。只有前三项有明确缺口才改路由语言；第四项一律不改。

审计不改变 Contexture、成员树、Skill/Tool、权限、业务对象或 Tool 合约。

## 已初审：核心事务链（11 / 24）

| Role | 结论 | 依据与处理 |
| --- | --- | --- |
| `goal` | 通过 | 顶层卡已固定“Area/有限结果/Focus”，指令区分 Area 与 Goal，并明确交给 `context`。 |
| `goal/context` | 通过 | 以 Goal 跨项目长期知识为对象，排除结构化 Goal 字段和项目实现细节。 |
| `project` | 通过 | 顶层卡区分 Project identity 与 Goal/Task；指令把 curated knowledge 和 workspace lifecycle 指向正确下一层。 |
| `project/knowledge` | 通过 | 区分长期 curated knowledge 与 Task context、Desk、native Git；边界充分。 |
| `project-intent` | 通过 | 顶层卡将规范决策/约束/链接/review state 与 Project identity、Task 分离。 |
| `project-adoption` | 通过 | 历史本地 Agent 证据到可审计划，入口和产物唯一。 |
| `work` | 通过 | 顶层卡固定 Task/DAG/attempt，与结果/Project identity 分离；指令准确分流 `planning` 与执行。 |
| `work/planning` | 通过 | 明确 preview/commit 与 Kanboard authority，且引向程序 Skill。 |
| `work/task-execution` | 通过 | Session、Task、workspace 三个约束明确；生命周期编辑留在父 Role。 |
| `work/root-task-execution` | 待逐段复核 | 与普通 Task execution 的“Root affair consolidation”邻接边界已存在；下一批审其结果子树。 |
| `hands` | 待逐段复核 | 与 `work`、`infrastructure` 的 Session/Host 边界需结合 14 个 Tool 卡片复核。 |

## 已初审：顶层相邻对象（6 / 24）

| Role | 结论 | 依据与处理 |
| --- | --- | --- |
| `information` | 通过 | ingestion/enrichment/triage/delivery 与 document storage 明确分离。 |
| `desk` | 通过 | principal Central Desk 与 Obsidian Vault 明确分离。 |
| `notebook` | 已改 | 卡片补充“非 Central Desk、非 OC Memory”，与 Desk/Memory 消歧。 |
| `memory` | 已改 | 卡片补充“非 Goal Context、非 curated Project knowledge”，与两条长期知识链消歧。 |
| `infrastructure` | 通过 | machine identity/platform/trust/recovery 与 live Host (`hands`) 明确分离。 |
| `infrastructure/machines` | 通过 | 是 infrastructure 的稳定 identity 子树，无重复顶层入口。 |

## 已完成：其余非 Team 分支（7 / 24）

| 分组 | Role | 结论 |
| --- | --- | --- |
| 账户与运行面 | `account`、`schedule`、`audit`、`hands` | 通过；各自有唯一受管对象，且 instructions 明确与认证、Hermes、业务内容的边界。 |
| Work 结果链 | `work/task-execution/task-result`、`work/root-task-execution`、
   `work/root-task-execution/root-task-result`、
   `work/root-task-execution/root-task-result/task-result`、
   `work/root-task-execution/root-task-result/project-knowledge` | 通过；普通 Task、Root affair、接受证据、长期知识候选的次序及边界均明确。 |

## 初步风险（尚未改动）

`team/**` 已按本轮范围裁决排除，未修改其 Profile 描述或 instructions。其 4,891 字符的
`project-learner` instructions 是打开后才下发，不是 sibling-card 预算问题；如未来单列 Team
路由优化，应以对象、交付物、“不做什么”的逐卡审计为前提。
