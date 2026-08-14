---
doc: design
title: "运行期存储面 — 中央 Object DB、Backlog 文件与 Recovery 隔离"
status: current
summary: "所有生产 WorkItem/Record/Session/lease/event/execution/node 状态统一位于中央 Object DB；Card/DAG 正文位于 durable Work Unit Backlog。旧 principal DB/export 只作 recovery evidence，normal runtime 不能解析。"
canon: runtime-storage-plane
adrs: ["0115", "0113", "0112", "0110", "0098", "0097", "0081", "0091", "0033", "0087"]
last_reconciled: "2026-08-15"
---

# 运行期存储面

## 0. 当前形状

```text
中央 Object DB：$OC_STORAGE_ROOT/state/oc.db
  area · goal · focus · project/member/intent
  workitem · record · session
  work_lease · run_event · runner_execution · runner_node · runner_kick
                     │ stable refs
                     ▼
durable Git：projects/<project>/work/<unit>/
  context · reports · outputs · artifact-index.yaml
  backlog/config.yml + markdown Card DAG

recovery-only：state/tenants/<principal>/oc.db
               exports/tenants/<principal>/{workitems,records}
```

中央 DB 是唯一生产结构化 authority；旧 principal DB 不参与 reader、writer、fallback 或 tenant 路由。

## 1. Owner 与分区

所有中央行携带规范化 `owner_ref`。业务 API 从认证上下文注入 owner，调用方不能自报。需要并发隔离的
键把 owner 纳入主键或查询条件，例如 lease 使用 `(owner_ref, board, card_id)`。

Project visibility 与 owner 是不同轴；共享读取仍由领域 membership/exposure 规则判断，不能仅凭同库就
越权。

## 2. SQLite contract

- 生产连接由 `brain-mcp/kernel/object_store.py` 与 `oc_store.py` 委托 Catalog `oc.object-db`；
- schema migration 由单一 initializer 管理，当前 `user_version=2`；
- mutation 使用有界事务、CAS/lease 条件和 append-only event；
- busy timeout/WAL 等是介质策略，不改变业务状态机；
- explicit test path 只用于隔离 fixture，不能成为 production fallback。

## 3. WorkItem 与 runtime

WorkItem row 保存业务状态、ContextConfig、Work Unit/Artifact/Board binding。Record 是 append-only metadata
证据索引。lease、run event、runner execution/node 是执行运行态；Card body 和 DAG 不复制进 SQLite。

WorkItem accept 必须先验证 Card/DAG、Artifact Index 与 required evidence，再写终态/Record，最后归档
Work Unit。局部失败通过 saga/receipt 明确呈现，不伪造成功。

## 4. Backlog boundary

Backlog markdown 是 Card/DAG authority：

```text
work/<unit>/backlog/config.yml
work/<unit>/backlog/tasks/*.md
```

Runner 通过 Backlog facade claim ready Card，再在中央 DB 取得 lease、写 execution checkpoint/event。Hermes
Kanban 不存在于 authority 或回滚链。

## 5. Recovery boundary

`recovery.legacy-runtime-db`、`recovery.workitem-export`、`recovery.record-export`、
`recovery.legacy-provider` 均设置 `normal_read=false`。Catalog runtime purpose 必须抛错；只有显式 recovery
operator 可读取。

Recovery export 是审计/灾备材料，不得被普通 WorkItem/Record API 回读来“补齐”缺失行。

## 6. Backup 与恢复

中央 DB 用一致性 SQLite backup + checksum sidecar；durable Git commit/push 后验证远端 ref。Empty-root
restore 对账 integrity、schema、table counts/content hashes，以及每个 WorkItem 指向的 Work Unit、Board、
Artifact refs。

P13 已完成 legacy fresh cut；最终中央库保留 accepted canary 与 terminal runtime evidence，旧库只保留为
recovery evidence。

## 7. 不变量

- production 只有一个 Object DB reader/writer authority；
- owner 由认证上下文注入，所有运行表查询带 owner；
- Card/DAG 不复制进 DB；
- recovery export/DB 不能 normal-read；
- historical Record ref 可保留，但 validator 不把它当 live orphan；
- backup/restore 不覆盖 live target；
- 无 dual read/write、无 legacy namespace fallback。

---

*维护：runtime schema、owner key 或 recovery policy 改变时同步更新本章与 Storage selftests。*
