---
ticket: 2026-08-14-context-refactor-closeout
seq: 004
side: core
status: completed
---

# Context 重构 P13 fresh cut 完成 — 004 · core

> 本文件推送后不再修改。P13 已完成；P14/P15 结果写后续报告。

## 结论

创始人对 manifest `00275c12...659` 及四份绑定 receipt 的精确确认已执行。旧测试 WorkItem、
Work Unit、Backlog、recovery export 与对应运行态均已清理；中央 Object DB 始终处于 protected
inventory，从未进入删除目标。执行 receipt 为 green，376 个目标全部消失，中央库完整性保持 green。

验收期间发现并修复了一个不能带入 P14 的真实生产缺陷：WorkItem writer 已指向中央库，但
Record/Session/lease/outbox/Runner checkpoint/node 仍由 `oc_store` 解析到旧 principal DB。修复后，生产
无显式测试 pin 的连接只委托 `object_store` 打开 `oc.object-db`；所有运行表读写都带规范化
`owner_ref`，lease 主键改为 `(owner_ref, board, card_id)`，旧 principal DB Catalog 项已降级为
`recovery.legacy-runtime-db`，`normal_read=false`，普通运行逻辑无法解析。

## 不可逆清理证据

```text
confirmed manifest       00275c12fbd473971767bf607dee2384e3d8ba0c50fe10283206143464fad659
human confirmation       7513efa60b6b73c7e73c97239a0b8ce62a49c25c9492eebc40abed72b8496fb0
execution receipt        20f6ecfc56b646702a17ab8e27af61113b652acda3f353ac3da692ab9aad21ff
backup receipt           26173a02987d25ec2bd5ac60a608836b8cd55feca52d70e6dfe16da0c260892c
restore receipt          64385e605befac2766f2b812371c4d6d08bd284498bd5ae722687de47cb88dae
dry-run receipt          b28817066127133d3bb02a2d5f6055d1c6b9a98fbfd199b138e4abb299856306
writer-freeze receipt    6f430b0d64732c18e90538a596d51ea19b26a9cce8fb777e9119d3d00db66666
deleted paths            376 / 376 absent
quarantine payload       0 files / 0 symlinks（仅空目录骨架）
```

最终 post-cut manifest：

```text
sha256                   07fa062a38de0e430f801017328d8062291e068ceed49cd1537df27592e8c8cf
legacy DB                3（recovery-only）
legacy WorkItem          0
legacy lease/event/exec  0 / 0 / 0
legacy deletion paths    0
unknown / unresolved     0 / 0
central WorkItem         2（均 accepted）
central Record           2
central run event        4
central Runner exec      2（均 terminal）
central Runner node      3
central work lease       0
```

## 中央 schema 与恢复

中央库在 writer 冻结期间由 schema v1 升为 v2。升级前 SQLite 一致性备份：

```text
backup path              context-workitem-central-runtime-cutover/20260814T141100Z/oc.db.before-v2.sqlite
backup sha256            3d6b78e0abcd1c9d36344bbe277d1d95650b2462203ce2f62c2b81bee1b5ccfc
pre-upgrade quick_check  ok
post-upgrade quick_check ok
```

P13 最终态另做 SQLite backup → 全新空根 restore drill；backup 与 restore 文件摘要同为
`b6d09cc84780358c823004c1c336a916b107cd6c3300908c1139a29ce62775df`，两端
`user_version=2 / quick_check=ok`，WorkItem/Record/event/execution/node/lease 数量逐表一致。

旧 founder DB 在清除第一次金丝雀误写前另存一致性备份：
`a9195433c5355409911fa53e9f6ef8507bf22e13b31d9fa0c47b37df5ded1f3d`。只删除了该金丝雀精确
Record、4 条 event、2 条 checkpoint；接受回执先重放到中央库，再删除旧行。

## 真实生产链验收

最终金丝雀：

```text
WorkItem                 workitem://one-creator/wi_b3ee47aedfb95d809e325e182c328ff7
WorkItem revision/status 4 / accepted
Runner                   hermes-core-01 · hand://hermes-core
Driver                   hermes-acp
child execution          exec_8b19d47f6c5151f34cfcf90b · terminal
root execution           exec_4035ea5f779f0a4eabf59a3b · terminal
Gateway handle-set       sha256:53dcb5f83a7970016fe42fd8520d66c8ffbb032d2142dba0d1c576e35cfe98fd
central board rows       event=4 / execution=2 / lease=0
legacy board rows        WorkItem=0 / event=0 / execution=0 / lease=0
repository source delta  none
```

Work Unit 已随 accept 归档，Artifact Index 与报告随 durable Git 提交并推送；远端验证 HEAD：
`1a14d4fea7745093e3694c7f0005aa19c1f748c6`，工作树 clean。

## 部署与验证

- Brain 两实例均从任务 worktree bind mount 启动，容器内 `/cockpit/health` 均 HTTP 200，restart=0。
- 三个 Runner 节点均向中央库 heartbeat；金丝雀完成后再次冻结，生成最终 manifest/backup。
- 动态 Memory/Desk domain mount 缺失问题一并修复；mount contract 46/46。
- 根盘曾因 Docker build cache 达 100%；仅清理 5.55 GB 可重建 build cache，未删除镜像、卷或业务数据。
- Storage strict Doctor：`ok=true / errors=[] / warnings=[]`；中央库 v2 integrity green，旧 DB 只作为
  recovery evidence 检查。
- Brain 全量 selftests、Domain Manifest、Capability Catalog、Storage layout/Doctor selftests 与
  fresh-cut selftest 均为 P13 release gate；精确结果以本提交 CI/本机日志为准。

P13 完成后才能开始 P14；后续不再允许任何运行代码读取或写入
`state/tenants/<principal>/oc.db`。
