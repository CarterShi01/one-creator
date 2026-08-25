---
doc: design
title: "Storage — 真相住在哪、由谁保管、怎样恢复"
status: current
canon: storage
owns: [storage]
summary: "Storage Catalog 把每个逻辑 store 映射到 OC_STORAGE_ROOT 下的介质、scope、custody 与 recovery；业务 Module 只使用逻辑地址，不能自己拼物理路径。"
acceptance_questions:
  - "某份数据怎样从逻辑地址找到物理位置？"
  - "怎样区分 authority、recovery evidence、cache 与 derived data？"
  - "结构化状态、Markdown、Desk 与 Provider Home 为什么采用不同恢复方式？"
  - "Storage 与业务 Module 的边界是什么？"
  - "一次空根恢复怎样证明备份链真正可用？"
last_reconciled: "2026-08-25"
---

# Storage

术语：[Storage](../glossary.md#storage) · [Storage Catalog](../glossary.md#storage-catalog) ·
[Module](../glossary.md#module) · [Work Unit](../glossary.md#work-unit) ·
[principal](../glossary.md#principal) · [Provider](../glossary.md#provider) ·
[Goal](../glossary.md#goal) · [Project](../glossary.md#project)

## 这一枝解决什么问题

业务代码若在各自目录旁随手存数据，备份、迁机和权限都会漏掉；恢复导出若被正常业务读取，又会把
陈旧副本悄悄变成第二份真相。Storage 用一份物理 custody catalog 统一回答数据在哪、是什么介质、
谁保管、正常能否读取以及怎样恢复。[WorkItem](../glossary.md#workitem) 等 owner 只通过 catalog 取得
自己的物理位置。

## Catalog 与唯一根

声明源是 `storage/core/layout.yaml:1`。生产只选择一个绝对 `OC_STORAGE_ROOT`；
`storage/api.py:24` 将逻辑 id 和 scope 参数解析成类型化 Location。业务 Module 只能请求
`oc.object-db`、`project.memory`、`work.unit`、`desk.files`、`provider.hermes.home` 等逻辑 store，
不得读取根变量后自行拼路径。

```text
OC_STORAGE_ROOT/
├── durable/git/             Git 托管声明、记忆、Work Unit、ledger
├── durable/desks/           principal Desk，普通文件 + snapshot
├── state/oc.db              有界结构化运行态
├── providers/hermes/home/   Provider 原生家目录
├── recovery/                正常业务禁读的恢复证据
├── cache/                   可丢缓存
└── derived/                 可重建索引
```

## Custody 不是业务所有权

每个 store 同时声明：

- `authority`：哪个业务 owner 解释内容；
- `scope`：global、platform、project、workitem、principal 或 provider；
- `backend`：介质、格式和版本化方式；
- `custody.role`：authority、recovery、cache 或 derived；
- `normal_read`：正常运行能否读取；
- `secret_policy` 与 `recovery.strategy`。

Storage 只解释字节位置和恢复边界。例如 `work.unit` 的业务语义属于 Workspace/WorkItem/Execution，
Storage 只知道它在什么路径、怎样备份。相反，Module 不能自行决定该路径。

`recovery.*` store 和 Provider Home 的特定位置设置 `normal_read: false`。Recovery evidence 只能用于明确
恢复流程，不能成为应用 fallback；cache/derived 可以从 authority 重建，也不参与业务裁决。

## 介质按写入模型选择

| 数据形状 | 介质 | 当前例子 | 恢复 |
|---|---|---|---|
| 有界、并发、需 CAS/定序 | SQLite | Goal、Project、WorkItem、lease、run event、Activity、Audit | 一致性 backup/export |
| 人可读、需历史 | Git-backed files | project data、Memory、Work Unit、ledger | verified remote push/clone |
| principal 普通文件 | filesystem | Desk | 停写后的校验 snapshot |
| Provider-native | provider filesystem | Hermes Home | provider policy；secret 独立 |
| 可重算 | cache/derived | 本地 cache、indexes | 不恢复，重建 |

OC Object DB 的连接、schema 与 transaction 位于
`oc_app/platform/persistence/object_db.py:23`；每张表仍由对应业务 Module adapter 独占读写，
共享一个 SQLite 文件不等于共享业务 owner。

## 备份与恢复完成判据

Git push、SQLite backup、Desk snapshot 与 Provider snapshot 是不同故障域的通道。Snapshot root 必须在
Storage root 外；本机另一个子目录不是离机备份。恢复完成不是脚本退出 0，而是在空根完成 restore drill，
再通过 Catalog、校验和、权限与应用读取验证。

```bash
python3 storage/storage-ops/validate_layout.py
python3 storage/storage-ops/check_path_boundary.py
python3 storage/storage-ops/doctor.py
bash storage/storage-ops/run-selftests.sh
```

实现锚点：`storage/core/layout.yaml:1`、`storage/api.py:24`、
`storage/storage-ops/check_path_boundary.py:90`、`storage/sqlite_backup.py:22`、
`storage/snapshot.py:33`。
