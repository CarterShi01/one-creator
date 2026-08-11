---
doc: design
title: "Storage Custody 目标态 — 统一实例根 · Central Desk · 受管 Provider Home"
status: draft
summary: "已批准并开始落地的存储托管目标态：顶层 storage/ 的 Catalog、Central Desk filesystem core 与 Memory/Backlog 最终地址接缝已实现，但生产仍在 legacy 根且尚未翻 OC_STORAGE_ROOT；Storage 只管位置/介质/事务/备份/恢复，不吞并业务语义。"
canon_ref: storage-plane
adrs: ["0112", "0110", "0098", "0097", "0091", "0033"]
last_reconciled: "2026-08-11"
---

# Storage Custody 目标态

> **状态说明（2026-08-11）：ADR 0112 已进入实施。** `storage/` Catalog、Central Desk filesystem
> core、最终 `work.unit` 地址，以及 Memory→Backlog 的整组组装接缝已经存在；但生产尚未设置
> `OC_STORAGE_ROOT`，真实数据、备份与 provider home 仍在 legacy 根。本章因此仍是目标态，不是切换
> runbook；实施完成后并入 canonical [`storage-plane.md`](storage-plane.md)，本草案退役。

> **与 Kanban ADR 0110 的接缝：** Backlog 已成为默认 Card authority，取活→收卡 E2E 已在
> `3723e436` 闭环。Storage 通过现有 `unit_dir` 端口接管地址而不接管 Card/DAG/Run 语义；代码接缝已
> 解除阻塞，生产物理切根仍须先完成 legacy 数据 copy/verify 与新 durable 根的离机备份。

> **当前生产门：** 2026-08-11 preflight 发现现有 `hermes-home` 备份本地领先远端 9 个 commit，且
> cron/backup 仍有 bridge 重排前的陈旧路径。故“白名单已包含 `memory/`”只证明 Git 会追踪，不证明
> 离机备份成功；Storage cutover 在远端追平与新 durable 仓恢复演练之前保持关闭。

## 0. 一句话

**Storage 统一托管“字节住哪、怎么安全读写、怎么活过机器损坏”，不统一业务语义，也不把不同介质
压成一种。**

目标态同时解决三件事：

1. OC 自有数据不再以 Hermes 这个 provider 的名字寻址；
2. Project 外有一块所有远程 Hand 共用的中心目录 —— **Central Desk**；
3. Hermes Home 进入 OC 的实例根与运维视野，但仍保持上游原生形状和 authority。

## 1. 两套架构模型正交

### 1.1 四层是依赖方向

```text
接入与呈现层
CLI · Cockpit · Hermes · CC · Codex · Runner
             │
             ▼
协调与用例层
Brain MCP：认证 · 策略 · 单点定序 · 跨域次序/补偿
             │
             ▼
领域层
Project · Goal · WorkItem · Context · Team · Project Intent · …
             │
             ▼
数据托管层
Storage：location · medium · transaction · atomicity · backup · restore
```

### 1.2 六轴是关注点分类

现役全景模型仍是声明、上下文、控制、命令、存储、治理六轴
(`architecture/core/axes.yaml:15-117`)。四层不替换六轴：一项能力可以处在“领域层”，同时被六轴
分别问“声明在哪、怎么触达、住哪、谁治理”。

### 1.3 `storage/` 的身份

目标新增顶层 **`storage/` 一级基础模块**。它与 `domain/` 这种全系统协议模块同类，不是业务一级
公民，因此不建 `storage/domain.yaml`，也不持有业务 mutation。

```text
storage/
├── __init__.py
├── README.md
├── api.py                         # 唯一公共寻址/句柄门
├── model.py                       # Location / StoreSpec / Scope / Durability
├── desk.py                        # Central Desk 的安全文件原语
├── core/
│   ├── layout.yaml                # store id → scope/medium/path/backup/provider
│   ├── layout.schema.json
│   └── migrations/                # layout 与 DB 迁移登记
├── adapters/
│   ├── sqlite.py
│   ├── filesystem.py
│   ├── git.py
│   └── provider_home.py
└── storage-ops/
    ├── validate_layout.py
    ├── inventory.py
    ├── doctor.py
    ├── migrate_legacy.py
    ├── backup.py
    └── restore.py
```

`storage/` **拥有**：

- `$OC_STORAGE_ROOT` 的解析与 layout version；
- store/location 注册、scope 展开、路径包含检查；
- SQLite 连接、事务、PRAGMA 与 schema migration 协调；
- 原子文件、CAS/etag、锁、回收站；
- authority/projection/export/cache/provider 的分类；
- backup、restore、inventory、doctor；
- provider Home 的挂载与生命周期元数据。

`storage/` **不拥有**：

- WorkItem 状态机与字段校验；
- Backlog Card/DAG/SECTION 语义；
- Memory frontmatter、可见性与上浮；
- Project members、squad 业务规则；
- Project Intent 图不变量；
- Hermes config/cron/session 的内部格式。

领域 store/adapter 继续拥有“这些字节是什么意思”，只把“去哪里拿句柄”交给 Storage。

## 2. 一个根，不是一种介质

### 2.1 唯一根

目标生产环境只有一个根变量：

```text
OC_STORAGE_ROOT
```

`OC_DB_HOME`、`OC_MEMORY_ROOT`、`OC_PROJECTS_ROOT`、`OC_PLATFORM_ROOT`、`OC_WORKITEM_ROOT`、
`OC_HERMES_HOME` 等只允许在迁移/测试兼容层短期存在，终态不得作为生产配置面。

当前局部入口并未形成系统单源：`home.py` 的基础根仍等于 `HERMES_HOME`
(`brain-mcp/kernel/home.py:57-80`)；`oc_store` 另有 DB override 链
(`brain-mcp/kernel/oc_store.py:150-180`)；Memory 又独立解析 `OC_MEMORY_ROOT > HERMES_HOME`
(`brain-mcp/domains/memory/memory_space.py:60-75`)；Team 还有第四套 home 探测
(`team/materialize/state/oc_paths.py:19-30`)。Storage Facade 要吸收这些分叉。

### 2.2 目标物理布局

```text
$OC_STORAGE_ROOT/
├── durable/                                  # 必须能从离机副本恢复
│   ├── git/                                  # 小而可 diff 的文本 authority + DB exports
│   │   ├── platform/
│   │   │   ├── users.json
│   │   │   └── ownership.json
│   │   ├── global/
│   │   │   └── memory/
│   │   ├── projects/<slug>/
│   │   │   ├── project.yaml
│   │   │   ├── squad.yaml
│   │   │   ├── intent/
│   │   │   ├── memory/
│   │   │   └── work/<unit>/                  # BACKLOG_CWD 指这里
│   │   │       └── backlog/
│   │   ├── ledgers/
│   │   │   ├── audit/
│   │   │   ├── usage/
│   │   │   └── reflux/
│   │   └── exports/                          # 只出不进
│   │       ├── workitems/
│   │       └── records/
│   └── desks/<principal>/                    # 普通目录；快照备份，不强迫全树进 Git
├── state/                                    # 当前运行权威；本身不进 Git
│   ├── system/
│   └── tenants/<principal>/oc.db
├── derived/                                  # 可完全重建
│   ├── indexes/
│   └── projections/
├── cache/                                    # 本实例可删除 cache
└── providers/
    └── hermes/
        └── home/                             # HERMES_HOME 精确指向这里
```

`durable` 的含义是“必须有离机恢复通道”，不是“全部用 Git”。`durable/git` 适合 Markdown、YAML、
JSONL 和 DB 文本导出；Central Desk 允许任意文件与大对象，所以用目录快照备份，不能让一个视频或数据包
把整棵 Git 历史变成二进制垃圾场。

### 2.3 scope 刻意不统一

| scope | 例 | 分区判据 |
|---|---|---|
| `platform` | users、ownership | 在所有用户之外 |
| `principal` | oc.db、Central Desk | owner 排他；按认证 principal 解析 |
| `project` | Memory、Project Intent、squad | 多成员共享；visibility 走 Project members |
| `workitem` | Backlog project、Context unit | Project × WorkItem 稳定地址 |
| `global` | 跨项目 Memory/资料 | 明确的共享面，不拿“无 project”冒充 global |
| `provider` | Hermes Home | 上游原生 authority，OC 只托管位置/生命周期 |

统一根绝不推出“一个大 DB 加 owner 列”，也绝不推出“所有目录都带 `<principal>`”。物理分区继续服从
数据主体与可见性，而不是服从目录美观。

## 3. Central Desk（中央桌面）

### 3.1 它是什么

Central Desk 是 **principal-owned、Project-independent、目录原生**的中心文件空间。它对应个人电脑的
Desktop，只是权威位置在核心存储：同一 principal 的 Hermes、CC、Codex、Runner 经 Brain MCP 看到
同一棵目录。

Desk 不是“待分类 inbox”的别名。文件可以长期留在这里，也可以由人自由建立任意子目录；Storage 不
强迫 `inbox/working/archive` 这类业务分类。只保留 Storage 自己的隐藏元数据/回收站命名空间，用户内容
不得写入该保留前缀。

### 3.2 稳定地址

```text
desk://<principal>/<path>
```

- 工具调用只收相对 `path`，不收 owner；principal 从认证上下文注入；
- 持久 ref 总是返回真实 principal，不写 `desk://me/...` 这种随调用者变化的身份；
- path 支持 UTF-8 文件名并做 NFC 规范化；空段、`.`、`..`、NUL、绝对路径和符号链接逃逸全部拒绝；
- ref 是身份，绝对路径是 Storage Catalog 的实现细节。

目标 API：

```python
storage.desk_list(principal, path="")
storage.desk_stat(principal, path)
storage.desk_read(principal, path, byte_budget=...)
storage.desk_write(principal, path, data, expected_etag=...)
storage.desk_mkdir(principal, path)
storage.desk_move(principal, source, target, expected_etag=...)
storage.desk_trash(principal, path, expected_etag=...)
storage.desk_restore(principal, trash_id)
```

删除默认进入可恢复 trash，不提供普通调用方的永久删除。写入使用同目录 temp + fsync + replace；覆盖与
move 带 etag/CAS，避免两个 Hand 的旧视图互相覆盖。Brain MCP 是规范写入口，远程 Hand 不直接挂载
authority 目录。

### 3.3 放什么、不放什么

| 放 Desk | 不放 Desk |
|---|---|
| 外部交互收到的文件、下载、附件 | secret、token、`.env` |
| 尚未归属 Project 的资料 | WorkItem/Card/lease authority |
| 跨项目但不属于 Memory 的通用文件 | 运行日志、cache、派生索引 |
| 通用数据包、图片、音视频、压缩包 | `goal/core` 等业务声明 |
| 个人长期保留、但不适合 Notebook 的目录 | 为绕过 Project visibility 而复制的项目正文 |

Desk、Memory、Notebook、Project 的边界：

| 空间 | 主体 | 主要接收者 | 结构 |
|---|---|---|---|
| Desk | principal | 人 + Hand 的文件工具 | 自由目录、任意文件 |
| Memory | project/principal | agent 上下文 | Markdown + frontmatter + 检索索引 |
| Notebook | principal | 人 | 独立知识库 repo/编辑器协议 |
| Project repo | project | 人 + 开发工具 | Git 声明、源码、长期文档 |
| Work unit | workitem | Hand 交接 + 人验收 | Backlog Markdown + `work://` |

Desk 文件若成为 Project/WorkItem 正式真相，必须通过显式 move/import 动作迁入目标域，并在原位置留下
ref 或进入 trash；不能让两个副本同时自称 authority。

### 3.4 暴露与本地 cache

Brain MCP 给 Desk 提供 Resource/Tool 面：list/stat/read 是按 principal 收窄的读；write/mkdir/move/trash
走 Mutation Contract 与审计。小文件可直接通过 MCP byte budget 读取；大文件返回 metadata 与受控下载/
流式句柄，不能把任意大对象塞进 LLM context。

手侧可物化到：

```text
~/.oc/cache/desk/<principal>/
```

它可删、不可被正常写回扫描当成 truth。写回必须经 Brain/Storage API；离线编辑在首版不是需求。

### 3.5 备份与容量

- Desk 本体必须有版本化、加密的离机快照；备份工具由实施期 spike 选定，恢复语义先于产品选型；
- 快照必须支持单文件恢复、整棵 principal Desk 恢复、校验和验证与保留期；
- secret 扫描在备份前运行，命中时阻止该对象出境并告警；
- 每 principal 有 quota、单文件上限与 free-space guard；超限响亮失败，不靠磁盘满才发现；
- 内容检索索引住 `derived/indexes`，可重建、不进恢复基准。

## 4. Hermes：内部托管，外部 authority

### 4.1 两个维度不要混

```text
执行语义：Hermes == CC == Codex == Runner       （都是 Hand）
部署语义：Hermes = managed resident provider     （常驻 + 外部事件 + cron）
```

所以 Hermes 既不应继续当“大脑/数据之家”，也不应被当成一只完全不可管理的远端手。Storage Catalog
登记 `provider.hermes.home`，OC 的 compose、doctor、backup/restore 能找到它；领域代码只看到
`hand://hermes-core`、`cron://...` 等稳定 ref。

### 4.2 原生 Home 内部分类

| 内容 | authority/性质 | 目标策略 |
|---|---|---|
| `config.yaml`、`SOUL.md` | Hermes 实例配置 | 备份 |
| `cron/jobs.json` | Hermes Schedule provider authority | 备份 + 可恢复演练 |
| `memories/` | Hermes 这只 Hand 的私有经验 | 备份；不冒充 OC 全局 Memory |
| `profiles/`、部分 skills/plugins | Team/配置的物化或上游资源 | 可重建项不当 authority |
| `sessions/` | provider 运行历史 | 按保留期；是否备份逐类声明 |
| `logs/`、cache | 可弃 | 不备份 |
| `.env`、凭证 | secret | 永不进 Git/通用快照 |

Hermes 的经验要跨 Hand 复利，必须经 `learn_deposit`/Memory mutation 显式上浮；“文件恰好在常驻 Hand
的 memories 下”不再自动等于全系统记忆。

### 4.3 删除测试

目标态最强验收不是“路径看起来干净”，而是：停掉 Hermes，移走整个
`$OC_STORAGE_ROOT/providers/hermes/`，Brain/Cockpit 仍能读取 Project、WorkItem、Backlog、Memory、
Project Intent、Desk 和平台账号；只有 Hermes 外部事件、cron 与该 Hand 私有历史不可用。

## 5. 统一寻址契约

### 5.1 Store Catalog

`storage/core/layout.yaml` 每项至少声明：

```yaml
id: work.runtime-db
authority: oc
medium: sqlite
scope: principal
path: state/tenants/{principal}/oc.db
durability: exported
backup: durable/git/exports
normal_read: authority-only
```

字段闭集覆盖：`id`、`authority`、`medium`、`scope`、`path`、`durability`、`backup`、
`normal_read`、`provider`、`secret_policy`。路径模板允许的变量由 scope 决定，未知变量、`..`、绝对路径、
两个 store 写同一 authority 路径均为校验错误。

### 5.2 公共 API

```python
storage.root()
storage.location(store_id, *, principal=None, project=None, unit=None)
storage.open_sqlite(store_id, *, principal=None)
storage.resolve_ref(ref, *, principal=None)       # 内部；返回 typed Location
storage.provider_home(provider, instance="default")
storage.describe(store_id)
storage.inventory()
```

返回 `Location`，不返回可被业务层长期保存的绝对路径字符串。确需文件工具时，由 adapter 在一次调用内
消费 Location。业务模块不允许 `os.environ.get("OC_STORAGE_ROOT")` 后自行 `join`。

### 5.3 ref 与 physical location 的所有权

- 领域拥有 ref 语义与对象校验；
- Context 登记哪些 ref 能进入 LLM、预算和 visibility；
- Storage 登记 ref 到 medium/location 的解析；
- Brain composition root 注入 principal、Project members 与 provider adapter；
- 绝对路径不出现在 WorkItem manifest、Backlog frontmatter 或跨机协议中。

## 6. 数据放置矩阵

| 数据 | 目标 authority | 介质 | 备份/恢复 |
|---|---|---|---|
| 业务声明 | 各 `<citizen>/core` | 主仓 Git | 主仓远端 |
| WorkItem/Record/Lease/Session | `state/tenants/<p>/oc.db` | SQLite | text export；lease/session 按既有不导出纪律 |
| Project Memory | `durable/git/projects/<slug>/memory` | Markdown | Git 备份 |
| Work unit/Card/DAG | `durable/git/projects/<slug>/work/<unit>/backlog` | Backlog Markdown | Git 备份 |
| Project Intent | `durable/git/projects/<slug>/intent` | Markdown + typed links | Git 备份 |
| Project registry/squad | `durable/git/projects/<slug>` | YAML | Git 备份 |
| Platform/ownership | `durable/git/platform` | 原子 JSON | Git 备份 |
| Audit/usage/reflux | `durable/git/ledgers` | append-only JSONL/Markdown | Git；按增长轮转 |
| Central Desk | `durable/desks/<principal>` | 普通目录 | 版本化加密快照 |
| Notebook | 独立 repo/provider | Markdown | 自己的同步通道 |
| Hermes native state | `providers/hermes/home` | 上游原生 | 按项白名单/secret 排除 |
| 索引/投影/cache | `derived/`、`cache/`、手侧 `~/.oc/cache` | 可重建 | 不备份 |

## 7. 迁移模型

迁移坚持“先统一地址，再搬字节”：

1. 建 Storage Catalog，先把新 store id 映射到今天的 legacy path；
2. 所有 OC 调用方改走 facade，禁止新增直拼；
3. 建 Central Desk 与最终 Work unit 落点；
4. 停写后迁移 OC authority，验证再切 `$OC_STORAGE_ROOT`；
5. 把剩余纯 Hermes Home 迁到 provider 区；
6. 观察期后删兼容映射/旧目录，完成空机恢复演练。

不做长期双写。DB COMMIT 后的文本 export 仍是既有“authority → recovery format”单向关系，不算第二份
authority。详细动作与每阶段验收见
[`storage-custody-convergence-spec-and-plan.md`](../briefs/storage-custody-convergence-spec-and-plan.md)。

## 8. 关键不变量 / 边界

1. **一个逻辑对象恰好一处 authority**；其余非派生即引用。
2. **统一根不统一业务语义，不统一介质，不统一 scope。**
3. **`storage/` 是基础模块，不是业务公民，也不是母域。**
4. **领域 ref 不携带绝对路径、机器、Hand 或 provider 名。**
5. **正常逻辑不读 exports/backup。** 恢复工具是唯一读者。
6. **Central Desk 独立于 Project，但不独立于 owner。** owner 来自认证 principal。
7. **Desk 是任意文件目录，不是 Memory/Notebook/Project 的别名，也不是 secret 仓。**
8. **远程 Hand 不直接写中心 authority 目录。** 所有规范写经 Brain/Storage；本地只有 cache。
9. **Hermes 物理受管、语义联邦。** OC 不解析/改写上游内部格式来制造第二套真相。
10. **删除 provider 不能删除 OC truth。** 删除 Hermes 的爆炸半径必须可演练。
11. **迁移终态无永久软链、无长期双写、无生产 child-root override。**
12. **备份按内容价值，不按目录祖先。** secret 永不出境；authority 必有恢复路线；cache 不搭备份车。

## 9. 落地时的积分动作

全部验收完成的同一批变更必须：

- 把本章目标态并入 `storage-plane.md` 并改为 current 现状；
- 重写 `brain-home.md` 为“受管 Hermes provider home”，不再称 OC 大脑之家；
- 更新 `repo-topology.md`、`runtime-storage-plane.md`、`tenancy.md`、`memory-plane.md`；
- 更新 `architecture/core/axes.yaml`，让 storage 轴指向顶层 `storage/`；
- 更新 Infra/Hand 声明与恢复文案；
- 删除本 draft 或搬入 research，不能与 canonical 并存为两份现状。

---
*维护：这是已批准目标态；实现进度只写执行计划，不在本章逐卡记状态。落地后积分回 canonical。*
