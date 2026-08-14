---
doc: design
title: "Storage Plane — 唯一实例根、中央 Object DB 与可恢复 Authority"
status: current
summary: "Storage Catalog v2 统一物理地址、backend、custody 与 recovery；中央 Object DB 是结构化业务/运行 authority，durable Git、Desk、Notebook 与 Provider Home 各按 owner 恢复，legacy principal DB 与 exports 永不成为正常读面。"
canon: storage-plane
adrs: ["0115", "0113", "0112", "0110", "0102", "0101", "0100", "0099", "0098", "0097", "0096", "0091", "0086", "0081", "0066", "0062", "0049", "0033", "0021", "0005"]
last_reconciled: "2026-08-15"
---

# Storage Plane

## 0. 一句话

> Storage 管“字节住哪、怎样原子写、如何备份恢复”，不管“字节业务上意味着什么”。

唯一实例根由显式 `OC_STORAGE_ROOT` 激活；生产调用只经 `storage.api.StorageCatalog` 解析地址，不拼绝对
路径，也没有 legacy Home fallback。

## 1. 当前 authority 布局

```text
$OC_STORAGE_ROOT/
├── state/oc.db                         # 中央 Object DB，schema v2
├── state/tenants/<principal>/oc.db     # recovery-only legacy evidence
├── durable/git/                        # Project/Work Unit/Memory/ledger Git authority
├── durable/desks/<principal>/          # Central Desk
├── providers/hermes/home/              # Provider-native Home
├── recovery/                           # 显式 recovery quarantine
├── cache/                              # ephemeral
└── derived/                            # rebuildable
```

Notebook Vault 由 `OC_NOTEBOOK_DIR` 显式配置，是外部 Notebook Authority；部署默认挂载不能变成隐式业务
fallback。

## 2. Catalog v2

每个 store 同时声明：

| 维度 | 例 |
|---|---|
| authority/scope | project、principal、workitem、global |
| backend | SQLite、filesystem、provider-native |
| format/versioning | relational、markdown-tree、Git、snapshot |
| custody | authority/recovery/cache/derived、durability、normal_read |
| recovery | sqlite-export、git-push、snapshot、provider-policy |

`normal_read=false` 的 store 只能以 `purpose=recovery/admin/provider` 显式解析；知道 store id 不能绕过闸。

## 3. 中央 Object DB

`oc.object-db → state/oc.db` 是 Goal/Area/Focus、Project/member/Intent、WorkItem、Record、Session、lease、
run event、runner execution/node 等有界结构的唯一生产 authority。所有行带 owner 语义；旧 principal DB
不再有 reader/writer。

SQLite backup 必须使用 `storage.sqlite_backup` 的一致性 backup、sidecar checksum、verify 与 absent-target
restore。数据库文件、WAL/SHM 和备份不进业务 Git。

## 4. 文件 Authority

| Store | Owner 内容 | Recovery |
|---|---|---|
| durable Git | Project documents/resources、Work Units/Backlog、Memory、ledger | commit + one-way push + exact remote HEAD restore |
| Central Desk | principal 普通文件 | content-addressed snapshot |
| Notebook Vault | 外部 Markdown knowledge | verified snapshot / Vault 自身策略 |
| Provider Home | Hermes config shape、cron、memory、scripts/skills/plugins/workflows | stopped-source snapshot + provider contract |

Provider Home 可含私有 provider state，但不是 OC WorkItem/Card/Memory/Desk authority。秘密采用独立 policy，
不能因普通 snapshot 方便而进入 Git 或 receipt。

## 5. Backup、restore 与 receipt

备份必须在 `OC_STORAGE_ROOT` 外。恢复只能写入全新 absent target，不覆盖 live authority。机器 receipt 只含
hash、count、semantic inventory、test commit 与状态，不含数据库正文、文档正文、remote URL 或凭据。

完整恢复至少对账：

- Object DB integrity、user_version、逐表 count/content digest；
- application Git 与 durable Git 的 receipt-bound exact commit、clean checkout、remote scrub；
- Project documents、Work Unit/Backlog、Memory；
- Desk、Notebook、Provider snapshots 的 payload digest 与文件数；
- explicit refs、ContextPack deterministic hash、external unavailable 行为；
- recovery store 对 normal runtime 的拒绝。

## 6. 激活、迁移与回滚

迁移顺序固定为 inventory → writer freeze → backup → empty-root restore → semantic compare → activation →
production smoke。未知对象、hash drift、活跃 writer 或恢复红灯都 fail closed。

不可逆 fresh cut 失败时只能依据绑定 receipt 恢复整环境，不能局部拼接旧新数据。P13 已完成 legacy
WorkItem/runtime fresh cut；当前回滚基线是中央 authority 与其最终备份，不是 legacy DB。

## 7. Health 与 Doctor

Storage Doctor 验证 layout、activation、authority presence、legacy recovery evidence、backup freshness 和路径
边界。Health 对外只暴露安全 receipt，不暴露生产路径、文件正文或 secret。

## 8. 不变量

- `$OC_STORAGE_ROOT/state/oc.db` 永不进入 legacy deletion target；
- normal runtime 不能解析 recovery store；
- backup/snapshot 位于 authority 根外；
- restore target 必须 absent；
- durable Git 只做 one-way backup，不 pull/rebase live authority；
- remote 凭据不留在恢复 checkout；
- Storage 不吞并业务 owner；
- cache/derived 不当备份或 authority；
- receipt 不进入业务 Git，只提交无生产数据的测试/runbook/摘要。

## 9. 代码锚点

```text
storage/core/layout.yaml
storage/api.py
storage/sqlite_backup.py
storage/snapshot.py
storage/storage-ops/backup_git.py
storage/storage-ops/backup_snapshot.py
storage/storage-ops/doctor.py
tools/context_recovery_acceptance.py
```

---

*维护：物理 custody 或恢复合同变化时更新本章与 layout/selftests。*
