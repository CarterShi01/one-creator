---
name: project-intent-governance
description: "Project Intent 图治理协议：维护 Project 内部 intent/constraint/assumption/decision/evidence 与 typed links；Ask 只读，Dream 只提案。Trigger: project intent / larger picture / 意图树 / 目标图 / 夜间做梦 / 纠正局部跑偏。"
version: 1.0.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [project-intent, graph, governance, ask, dream]
    related_skills: [workitem-governance, project-governance]
---

# project-intent-governance

Project Intent 是 **Project 内部规范图**；业务 Goal 是上游，WorkItem 是执行下游。先读
`project-intent/domain.yaml`、`project-intent/core/protocol.yaml` 和
`docs/design/1-citizens/project-goal-intent.md`，不要把三个层级混成一套“目标”。

## 节点与边

- 节点：`intent / constraint / assumption / decision / evidence`。
- 边：`refined_by / constrained_by / supported_by / conflicts_with / supersedes`。
- Assumption 才有 `truth`；Intent 才有 `refinement_mode`。
- 正文 wikilink 是叙事，不是边；推理只认协议字段里的 typed links。

## Ask

先取 `project_intent_ask_context(project)`，再查业务 Goal、WorkItem、Memory、repo 与用户原话。
只把会改变本次决策的内容编入 prompt。存储未接或图为空时明确说缺失，不能把缺失解释为赞成。
Ask 零存储，不在分析途中创建或修改节点。

## Night Dream（propose-only）

1. 取 `project_intent_dream(project)` 的 DreamPacket，记录 `input_fingerprint`。
2. 结合 repo 变化、Memory、活跃 WorkItem 与设计 canon 审视 findings。
3. 每条 proposal 必须含 `action / reason / source_refs / confidence`；没有证据就降置信度。
4. 区分“结构错误”和“语义建议”；后者不得写成已知事实。
5. 输出 proposal review，不调用 create/patch/link/transition，不改 Markdown/DB。
6. 人复核时若 fingerprint 已变化，整批 proposal 先重算。

## Canonical mutation 红线

- 只经 Brain MCP 的 `project_intent_*` mutation，并携 CAS revision 与人工确认回执。
- accepted 节点的语义用 replacement + `supersedes` 演进，不就地重写，不 hard delete。
- 不直接操作未来的 Markdown、Backlog 或数据库适配器。
- 不把 Dream 的建议自动接受；提出建议和批准建议必须是两步。
