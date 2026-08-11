---
doc: design
title: "workflow — 声明式确定性 DAG 卡源"
status: current
summary: "Workflow 是可复用的 Card DAG 模板:角色外键指向 roster,目标落点是 Storage work.unit 中的 Backlog;它不拥有第二套运行状态。当前默认实例化会因旧 Hermes writer 退役而响亮失败,且 WorkItem 单段 board_ref 与 Backlog 两段 slug 冲突仍阻断真正迁移。"
canon_ref: workitem-execution
adrs: ["0113", "0112", "0110", "0019", "0031", "0081"]
last_reconciled: "2026-08-12"
---

# workflow(声明式编排层)

Workflow 只拥有“可重复的确定性结构”与“触发适配”。WorkItem 拥有业务改变和整体验收,
Execution 拥有 Card/DAG/Run,Team 拥有 role,Storage 只托管字节。

## 目标管线

```text
cron / 人 / event
  → workflow instantiate(project, template, run_id)
  → WorkItem + root Card
  → Backlog Card DAG @ Storage work.unit
  → work_lease @ principal Storage work.runtime-db
  → role → hand/provider 执行
  → run_event + WorkItem 验收
```

`run_id` 是幂等键。同一个 run 重试必须复用同一 WorkItem/root graph,
不能多创建一套平行真相。

## 当前实况

Hermes Kanban 已依 ADR 0112 退役,`brain-mcp/domains/execution/kanban_tools.py`
明确删除 `instantiate_template_graph`。`workflow.py` 的默认 writer 现会抛出带 TODO 指针的
`RuntimeError`,不再泄漏成误导性 `AttributeError`。此外 WorkItem 单段 `board_ref`
与 Backlog 两段 `<project>/<unit>` 板 slug 不兼容。因此:

- schema / validate / role FK 仍可用;
- 生产 instantiate 写路当前不可用,已 fail loud;
- 正确收口是 Execution 的 Backlog graph create 端口,不是恢复 Hermes API;
- 这是 Kanban 迁移的未合缝,不是 Storage cutover 的物理迁移阻塞项。

## workflow vs skill

- skill/agent-loop:控制流在一个 agent 上下文内;
- workflow:控制流在 LLM 之外,需要跨角色、扇出、定时、人闸或可重现结构。

线性、单角色、一个上下文内可完成的流程应写成 skill,不必引入 Workflow。

## 关键不变量

- Workflow 不自建调度器、状态库或 UI。
- `tasks[].role` 必须是 Team roster 中的合法 role。
- root Card 是 WorkItem 与整个 DAG 的唯一收口锚。
- Card/DAG 只写 Backlog;lease/run event 只写 `oc.db`;不恢复 Hermes Kanban DB。
- 业务代码经 Storage `work.unit` 寻址,不知道 durable Git 的实际目录形状。
