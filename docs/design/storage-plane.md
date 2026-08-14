---
doc: design
title: "存储面 — 统一 Storage Custody · Central Desk · 受管 Provider Home"
status: current
summary: "OC 以顶层 storage/ 和唯一 OC_STORAGE_ROOT 统一托管位置、介质、原子性、备份与恢复；Catalog v2 显式拆开 backend/format/versioning、custody role 与 recovery strategy，业务语义归领域 Authority。Memory/Desk/Notebook 一级 Authority 与 safe Storage Health receipt 已接入；离机备份仍是显式 TODO。"
canon: storage-plane
adrs: ["0113", "0112", "0110", "0102", "0101", "0100", "0099", "0098", "0097", "0091", "0086", "0081", "0066", "0062", "0049", "0033", "0021", "0005"]
last_reconciled: "2026-08-14"
---

# 存储面（Storage Custody）

> **本章是“OC 的字节住哪、怎样安全活过故障”的单一真相源。** 精确 store 清单以
> [`storage/core/layout.yaml`](../../storage/core/layout.yaml) 为准；实现与操作入口见
> [`storage/README.md`](../../storage/README.md)；生产迁移证据和剩余门见
> [`storage-custody-convergence-spec-and-plan.md`](../briefs/storage-custody-convergence-spec-and-plan.md)。
>
> **生产状态基线（2026-08-12）：** 生产 fresh cutover 已完成。旧 OC 业务数据未迁移；`memory-work`、
> `oc-core`、`provider-hermes` 三个 scope 均有 verified activation，Hermes 原生 Home 已以同盘 rename
> 零复制接管到 `providers/hermes/home`，Brain、WebUI、遥测和真实 Workflow→WorkItem→Backlog 写链均在
> 新根通过在线 smoke。异机 durable Git 与 Desk/provider snapshot 仍按创始人决定延期；因此非 backup
> Doctor 绿不等于灾备完成，严格 `--require-backups` 仍应保持红色。
>
> **代码状态（2026-08-14）：** Catalog schema/layout 已升级到 v2，但 store id 与物理路径逐字保持不变。
> 已有 layout-v1 activation 不会被静默接受，管理员必须通过 `upgrade_activation.py` 提供被复核的 v1
> layout digest，留下 classification-only upgrade evidence。此文档不把代码升级冒充生产 activation 已执行。

## 0. 一句话

**Storage 统一托管“位置、介质、安全读写、备份、恢复”，不统一业务语义，也不把所有数据压成一种
介质。**

## 1. 四层依赖方向

```text
接入与体验层
CLI · Cockpit · Hermes · Claude Code · Codex · Runner
                         │
                         ▼
控制与编排层
Brain MCP：认证 · 策略 · 定序 · 跨域用例 · 补偿
                         │
                         ▼
领域能力层
Project · Goal · WorkItem · Context · Team · Memory · Backlog · …
                         │
                         ▼
数据托管层
Storage：address · medium · atomicity · isolation · backup · restore
```

这四层描述**依赖方向**，不替换声明、上下文、控制、命令、存储、治理六个关注点轴。

- Hermes 是常驻 provider/Hand：负责外部交互和定时触发；它不是 Brain，也不再拥有 OC Card/Kanban。
- Brain MCP 拥有认证后的用例编排与跨域次序；它不靠绝对路径表达业务对象。
- 业务一级公民拥有字段、状态机、可见性和业务校验。
- `storage/` 是一级基础模块，不是业务公民；它不出现 `domain.yaml`，也不吞并领域 mutation。

## 2. 唯一实例根与有意不同的介质

生产只选择一个绝对根：`$OC_STORAGE_ROOT`。当前 layout version 1 的主干形状是：

```text
$OC_STORAGE_ROOT/
├── durable/
│   ├── git/                         # OC 文件 authority + activation + recovery exports
│   └── desks/<principal>/           # Central Desk 普通文件 authority
├── state/tenants/<principal>/oc.db  # principal 运行态 SQLite
├── providers/hermes/home/           # Hermes 原生 HERMES_HOME
├── recovery/legacy/providers/hermes/# adoption 排除项与观察期回滚隔离
├── cache/                           # 可丢弃
└── derived/indexes/                 # 可重建
```

统一根只统一**托管与运维边界**，不等于一个数据库、一个 owner 或一种备份：

| 介质 | 适用判据 | 典型内容 | 备份 |
|---|---|---|---|
| 主仓 Git 声明 | 人写、有界、要 review、随产品代码分发 | `goal/core`、`project/core`、`team/core`、协议与设计 | 主仓远端 |
| Storage durable Git | 中心 authority，需 diff/恢复但不随源码 clone | Project 运行注册、Memory、Work Unit/Backlog、ledger、DB recovery export | 单向远端 Git |
| principal SQLite | 机器写、要事务/索引/`WHERE`，结构有界 | WorkItem/Record/Lease/Session 等运行态 | 写时 recovery export；恢复不读作在线 authority |
| Central Desk filesystem | principal 拥有、Project 外、任意文件 | 收件、跨项目材料、通用交付文件 | 可校验 snapshot |
| provider-native Home | 上游格式与生命周期 | Hermes config/cron/private memory/session/profile | 白名单 snapshot；secret 独立恢复 |
| cache / derived | 可丢弃或可完全重建 | 临时文件、索引 | 不备份 |

Notebook 仍是独立联邦 authority；项目代码仓仍由各项目拥有。它们不会因为“统一根”被吞进 Storage。

## 3. Catalog 是唯一物理地址入口

[`storage/core/layout.yaml`](../../storage/core/layout.yaml) 当前登记 28 个 store，按职责分成：

| 组 | Store |
|---|---|
| Storage 自身 | `storage.repository` · `storage.activation` |
| 平台与运行态 | `platform.users` · `platform.ownership` · `work.runtime-db` |
| Project / Memory / Work | `project.*` · `memory.global` · `resource.common` · `work.unit` |
| Ledger / Team | `ledger.audit` · `ledger.usage` · `ledger.reflux` · `team.operations` |
| 恢复 | `recovery.workitem-export` · `recovery.record-export` · `recovery.legacy-provider` |
| Project 外文件 | `desk.files` |
| Provider | `provider.hermes.home` |
| 非 authority | `cache.local` · `derived.indexes` |

每条 StoreSpec 同时声明 `authority / medium / scope / path / durability / backup / normal_read /
secret_policy`。调用规则只有一套：

- 单个地址用 `storage.location()`；枚举 scope 用 `storage.collection_path()`；Provider 用
  `storage.provider_home()`。
- 业务代码不得读取 `OC_STORAGE_ROOT` 后自行 `join`，不得从某个地址猜 `.parent`。
- `Location` 只在一次调用内存在；领域 ref 保存 `project://`、`work://`、`desk://` 等稳定身份，
  不保存宿主绝对路径。
- recovery store 的 `normal_read=forbidden`；正常逻辑读 recovery export 是错误。
- 解析地址不创建目录；选中一个根也不证明数据已迁入。

Scope 当前包括 `global / platform / principal / project / workitem / provider`。隔离必须由 Catalog、
principal-scoped handle 和领域可见性共同结构化落实，不能依赖调用方“记得再过滤”。

## 4. Central Desk：Project 外的中心工作目录

Central Desk 是把个人电脑 Desktop 的体验搬到远程中心，而不是再造一个 Project 或 Memory：

```text
desk://<principal>/<relative-path>
        │
        └── $OC_STORAGE_ROOT/durable/desks/<principal>/<relative-path>
```

- owner 由 Brain 认证 principal 注入，请求不得自报 owner；不同 principal 的根结构性分开。
- 支持 list/stat/read/write/mkdir/move/trash/restore；写入带 CAS、quota、原子替换、路径穿越与
  symlink 防护，删除默认进回收站。
- 外部 Hand 通过 Brain 工具或 Desk Authority 自持的 MCP Resource 访问，不获得 Storage 全根挂载；
  Context 兼容 provider 不再重复拥有 `desk://` template。
- Desk 适合暂未归 Project 的材料、收件与通用文件；不适合 secret、数据库、运行日志、项目状态机
  或可重建 cache。
- Desk 使用独立 snapshot，不强迫任意二进制进入 Git。若内容需要代码 review，应主动归入相应项目仓。

## 5. Hermes Home：物理纳管，语义不吞并

Hermes 因常驻、外部入口与 cron 比普通按需 Hand 多一条运维责任，所以其原生 Home 纳入实例根：

```text
HERMES_HOME=$OC_STORAGE_ROOT/providers/hermes/home
```

边界是：

- OC 管位置、最小挂载、停写迁移、contract、备份 policy、Doctor 与恢复。
- Hermes 管 `config.yaml`、`cron/`、`sessions/`、`memories/`、`profiles/` 等原生格式与行为。
- Hermes Agent/WebUI 只挂 provider 子树；Brain/Cockpit 才按职责挂 Storage 根。不能为方便把 OC 根重新
  暴露给 Agent。
- 已退役的 Hermes Kanban 不是 provider contract，也不迁入；OC Backlog/Work Unit 位于 durable Git。
- Provider 原生 `memories/MEMORY.md`、`USER.md` 保留在 provider Home 供 Hermes continuity。
  Fresh cutover 不将旧内容播种为 OC authority；OC `memory.global` 从新链路开始。两者不双写、不自动同步。
- `.env`、token 与凭证不进入普通 Git/snapshot；必须由独立 secret 恢复步骤重建。

大体积 legacy Home 可在同一文件系统停写后用 rename 零复制 adoption。OC-owned/retired/cache 排除项
进入 `recovery.legacy-provider` quarantine；观察期 rollback 也走 journal 驱动的反向 rename。quarantine
是短期回滚证据，不是常规读取面，更不是离机备份。

## 6. Authority、派生物、备份通道必须分开

三个概念不能再都叫“存储”：

1. **Authority**：丢了就丢失事实；必须有恢复路径。
2. **Derived/cache**：可由 authority 完全重建；应有 `--check`，不进备份。
3. **Backup/recovery**：authority 的只出副本；正常业务不从这里读。

当前恢复通道彼此独立：

| 通道 | 覆盖 | 成功证据 |
|---|---|---|
| Durable Git push | `durable/git` | secret scan 通过，push 后 `ls-remote` 等于本地 HEAD，并写不可伪装成 tracking ref 的回执 |
| Desk snapshot | principal Desk（含 trash metadata，不含运行锁） | `snapshot.json + payload/` 逐项 type/mode/hash/link 校验，可恢复到空根 |
| Provider snapshot | Hermes 白名单 config/SOUL/cron/jobs/MEMORY/USER/scripts/skills/plugins/workflows 与必要空结构 | 停写、provider contract、secret gate、manifest 校验、空根恢复 |
| SQLite recovery export | `oc.db` 的 WorkItem/Record 可恢复文本 | 导出一致性闸；在线逻辑禁止回读 export |
| Secret recovery | `.env`、token、登录凭证 | 独立加密/人工 runbook；不混入普通备份 |

Snapshot 根必须在 `$OC_STORAGE_ROOT` 之外。Git remote 与 snapshot 目标是两种故障域，不能拿“本机有
第二个目录”冒充离机恢复。

### 6.1 Storage Health 是异步安全收据

Cockpit 快照读取 `$OC_STORAGE_ROOT/derived/indexes/storage-health.json` 的 content-free safe receipt，
绝不在请求路径同步运行 Doctor、Git subprocess、SQLite probe 或递归 Desk hash。收据只能由管理员/cron
显式运行 `storage/storage-ops/refresh_health.py` 刷新，并标注 generated-at/age/stale。

允许出境的项目只有 Object/runtime DB、activation、Git backup、Desk/provider snapshot、restore drill、
derived index 与 Notebook federation 的有限布尔/数字指标。没有可靠信号时必须 `available: false`，不得
猜测；physical path、principal、table name、Git id 与 error body 一律不进入收据。

## 7. 迁移、激活与回滚

Storage 按 authority 分三个 activation scope：

| Scope | 内容 | 激活前提 |
|---|---|---|
| `memory-work` | Memory、Project 资料、Work Unit/Backlog | final-copy + inventory/hash verify |
| `oc-core` | DB、平台表、Project 运行注册、ledger、recovery export | SQLite backup/integrity + 文件 verify |
| `provider-hermes` | Hermes 原生 Home | Provider 停写 + contract + copy/adopt verify |

迁移纪律：

1. 在线 `--copy` 只做不覆盖的 pre-copy。
2. 维护窗口先停所有新旧写者，再做 `--final-copy --verify`；SQLite 必须用 backup API 含 WAL。
3. 只有校验成功才写 activation evidence；仅设置 `OC_STORAGE_ROOT` 不会激活任何 scope。
4. 严格门是 `doctor.py --require-activation --require-backups`。首轮 fresh cutover 经创始人显式接受
   可暂不要求 backups；此时必须明确记录“无异机灾备”，不得伪造回执或宣称严格门已绿。
5. 观察期发现 provider 漂移前可 journal rollback；回滚会把 activation 标为 `revoked`，Doctor 重新变红。
6. 旧 OC 业务数据按 fresh 决策可直接清理；Provider config/credential/profile/cron 与 adoption journal
   不属于可丢业务数据，必须在新 Home 验收后才处理旧位置。

离机 Git remote 与独立 snapshot 目标仍未具备；这是已登记且显式接受的首切风险。不得把“代码已完成”
误写成“生产已切换”，也不得把“已切换”误写成“已有灾备”。

## 8. 介质选择仍由四问推导

新增事实先回答：**谁写、增长是否有界、归谁、谁读/怎样读**。

| 形态 | 推导 |
|---|---|
| Git 文本 | 人写、有界、需要 diff/blame/review/revert |
| SQLite | 机器并发写、结构化查询、事务与 owner 隔离 |
| Memory/Work 文件 | 人与 Agent 写，无界正文，需要按 ref 整篇进入上下文 |
| Desk | principal-owned 任意文件，未必属于某 Project |
| Provider Home | 外部实现拥有格式，OC 只托管生命周期 |
| Derived/cache | 能由 authority 确定性重建 |

`oc.db` 与 Memory 的界仍是**有界结构 vs 无界正文**，不是“数据库永不放字符串”。需要参与
`WHERE/JOIN` 或事务守卫的进 DB；按地址整篇读取的正文进 Memory/Work 文件。

## 9. 不变量

1. 一个逻辑对象恰好一处 authority；其余只能是可重建派生、稳定引用或单向备份。
2. Storage 统一 custody，不拥有业务 schema、状态机、visibility 或领域 mutation。
3. 物理地址只由 Catalog 产生；领域 ref 不含机器、Hand 或绝对路径。
4. principal owner 与业务 visibility 是两根轴；隔离必须结构化，未归属 `''` 不等于 founder。
5. Provider 物理受管不等于语义吞并；Hermes 消失时 OC 的 Project/WorkItem/Memory/Desk 仍应可用。
6. 备份只出不进；recovery/quarantine 不进入正常业务读路径。
7. 派生物可重建且不进备份；所有 authority 必须有已演练恢复路径。
8. 配置根不等于激活；没有 scope evidence 或新鲜离机备份就 fail closed。
9. 迁移不长期双写，不用永久 symlink 掩盖未完成切换。

## 10. 相邻章节

| 想知道 | 去哪 |
|---|---|
| 迁移命令、真实 preflight、门与遗留项 | [`storage-custody-convergence-spec-and-plan.md`](../briefs/storage-custody-convergence-spec-and-plan.md) |
| Hermes provider Home 内部边界 | [`brain-home.md`](brain-home.md) |
| Git/快照/外部仓关系 | [`repo-topology.md`](repo-topology.md) |
| SQLite schema、导出与恢复 | [`runtime-storage-plane.md`](runtime-storage-plane.md) |
| Memory authority 与可见性 | [`memory-plane.md`](memory-plane.md) |
| principal 归属与隔离 | [`tenancy.md`](tenancy.md) |
| Backlog/WorkItem 执行语义 | [`workitem-execution.md`](workitem-execution.md) |

---
*维护：位置、介质、恢复或 Provider custody 有新取舍时，就地更新本章并刷新 `last_reconciled`；不要再建第二份现状 Canon。*
