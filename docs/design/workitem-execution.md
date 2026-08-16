---
doc: design
title: "WorkItem 与执行模型 — 中央业务对象、Work Unit、Backlog DAG 与 Runner"
status: current
summary: "WorkItem 管完整业务改变和整体验收；中央 Object DB 持 WorkItem/Record/lease/event/execution，Storage Work Unit 持 Context/Artifact/Backlog Card DAG。Runner/Provider 只执行，不拥有业务状态。"
canon: workitem-execution
domains: [workitem]
adrs: ["0115", "0113", "0112", "0110", "0108", "0081", "0010", "0019", "0044", "0061", "0080", "0084", "0089", "0095", "0096", "0097", "0098", "0099", "0100"]
last_reconciled: "2026-08-15"
---

# WorkItem 与执行模型

## 0. 一句话

> WorkItem 回答“这次完整改变为何做、怎样整体接受”；Card/DAG 回答“可独立交接的执行步骤”；Runner
> 只执行 ready Card。

## 1. 对象层次

```text
Project
└─ WorkItem                              中央 Object DB 业务对象
   ├─ ContextConfig                      required member
   └─ Work Unit                          Storage 文件 authority
      ├─ context / reports / outputs
      ├─ artifact-index.yaml
      └─ backlog root Card + Card DAG    markdown
           └─ lease / run event / execution checkpoint   中央 Object DB
                └─ Runner / Gateway / Provider session
```

## 2. 稳定身份

```text
workitem://<project>/<wi_id>                 # 结构化业务对象
work://<project>/<unit>                      # Work Unit
kanban://<project>/<unit>/<card>             # Card
artifact://<wi_id>/<artifact_id>             # accepted Artifact metadata
```

WorkItem ContextConfig 的唯一 required Work Unit source 绑定 `<unit>`。Board 与 Work Unit 共享 unit slug，
但物理定位和状态仍由各自 owner service 完成。没有 root field compatibility fallback。

## 3. WorkItem authority

`workitem/model.py` 定义 objective、success criteria、constraints、labels、execution policy、runtime binding、
Artifact Index ref、ContextConfig、owner/status/revision。生产 repository 只连接中央 `oc.object-db`。

WorkItem mutation 使用 CAS；create/bind/plan/accept/abandon 是业务动词，不是 CRUD。Record 保存终态 metadata
与 evidence refs，不复制产物正文。

## 4. Work Unit 与文档

Work Unit 是本单所有长期文件的边界。Project/WorkItem document templates、schemas、materializer 与 validator
归 `project/documents/` 和 `workitem/` owner，旧顶层 Context 文档组件已删除。

Active unit 位于 `projects/<project>/work/<unit>`；接受后进入 `_archive/<unit>`，owner resolver 必须能按稳定
`work://` ref 解析 archive，不要求 DB 改写历史 ref。

## 5. Card/DAG

Backlog markdown 是 Card body、status、assignee、dependencies 与 root graph authority。Root/child Card 只带
自足 brief、当前 scope、上游 summary 与 refs，不复制 WorkItem 全文。

ready 由 DAG 派生；Card 控制态只经 Backlog facade/CLI 写，Runner 与 Agent 不直接手改。

## 6. Lease、Run 与 Runner

中央 DB 使用 owner-scoped lease 防止重复领取，并持久化 run event、runner execution checkpoint、external
handle/cursor、runner node heartbeat。异常放弃必须先按精确 persisted handle 取消外部 run，再释放 lease。

Runner lane 可为 Hermes、Claude Code、Codex 或 remote；选择由 execution policy、Role/Hand capability 和
health 决定。Hand/Provider 不拥有 Card 或 WorkItem 状态。

## 7. Context 与 Session

Runner 从 Card → WorkItem 编译 SessionEnvelope：

```text
Subject：WorkItem + 当前 Card 最小投影
ContextPack：WorkItem/Work Unit required Sources + Project/Goal/Card refs
runtime_policy：Card tool policy（只能收窄）
```

Resource 不可用必须显式失败；不能通过 legacy DB/export 或旧 Context reader 兜底。

## 8. Artifact 与 accept

Artifact Index 是 Work Unit 内的逻辑交付物索引，只含 artifact id、producer、summary、refs、verification refs。
accept 前必须验证 required artifacts、Card DAG 终态和 ref 可解析；接受后写 Record、归档 unit，并保持所有
历史 evidence refs 可读。

## 9. Fresh cut 终态

P13 已按绑定 manifest/backup/restore/dry-run/human receipt 删除旧测试 WorkItem、Work Unit、Backlog、export
与旧 runtime。中央 Object DB 始终受保护。当前没有 dual reader/writer；legacy principal DB 仅 recovery。

## 10. 不变量

- WorkItem 不等于 Card；Work Unit 不等于 Project repo；
- WorkItem/runtime 只有中央 Object DB 一个生产 authority；
- Card/DAG 只有 Backlog markdown 一个 authority；
- Runner/Provider 不直接改业务控制态；
- ContextConfig required 且 Work Unit ref 唯一；
- accept 需要完整 evidence，并保留可解析历史 ref；
- archive 不破坏稳定 `work://` 地址；
- recovery/legacy path 不参与正常读写；
- 外部取消先于 lease release。

## 11. 验证锚点

```text
workitem/workitem-ops/selftest_manager.py
workitem/workitem-ops/selftest_workitem_docs.py
brain-mcp/tests/selftest_workitem_root.py
brain-mcp/tests/selftest_work_dispatch.py
brain-mcp/tests/selftest_owner_body_resources.py
runner/selftest.py
```

---

*维护：WorkItem lifecycle、Card authority 或 Runner seam 变化时更新本章。*
