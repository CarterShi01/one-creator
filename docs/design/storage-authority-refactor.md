---
doc: design
title: "Storage Authority 重构 — Authority · Port · Adapter · Medium 四层与 Custody 控制面"
status: draft
summary: "Authority/Port/Adapter/Medium 拆分、Storage Catalog v2、Memory/Desk/Notebook 一级 Authority、Cockpit 管理面与 Notebook Project 退役已经落地；旧 Context 一级公民的最终删除仍受生产 P13 人工门约束。"
canon_ref: storage-plane
adrs: []
last_reconciled: "2026-08-14"
---

<!-- markdownlint-disable-next-line MD025 -->
# Storage Authority 重构

> **状态：主体已实施，Context 最终退役仍有门。** Memory、Desk、Notebook 已有一级目录、manifest、
> public API/manager/port/adapter 与 owner MCP Resources；Catalog v2、safe Storage Health receipt、
> Cockpit 的 Memory/Desk/Storage 面及 archived Notebook Project tombstone 已落地。顶层 `context/`、
> `ContextManager`、`context_read` 与 `context://index` 仍是受保护兼容面：生产 P13 fresh cut 和绑定
> deletion-manifest digest 的人工确认完成前，不得删除或宣称 P14 完成。现状细节仍以
> [`storage-plane.md`](storage-plane.md) 与代码为准。

### 0.1 已落地代码锚点

- Authority：`memory/`、`desk/`、`notebook/`；
- Catalog v2：`storage/model.py`、`storage/core/layout.yaml`、`storage/activation.py`；
- owner Resources：`brain-mcp/app/{memory,desk,notebook}_resources_api.py`；
- safe health receipt：`storage/health.py`、`brain-mcp/app/adapters/storage_health.py`；
- Panel/UI：`cockpit/panel/src/authority.ts`、`cockpit/web/src/components/{Memory,Desk,StorageHealth}Domain.tsx`；
- Notebook Project tombstone：`project/core/notebook-manager.yaml`（`status: archived`，无 live Board）。

## 0. 一句话

> **一级源码目录按 Authority/能力分，数据访问按形态定义窄 Port，Adapter 把 Port 翻译成具体介质操作，
> Storage Catalog 在侧面统一字节的位置与生存策略；Context 只按稳定 ref 编译一次工作需要哪些 Authority，
> 不拥有正文，也不成为存储层。**

目标核心结构：

```mermaid
flowchart TB
    subgraph Domains["一级 Authority"]
        Objects["Goal · Project · WorkItem"]
        Memory["Memory"]
        Desk["Desk"]
        Notebook["Notebook"]
    end

    subgraph Ports["数据访问 Port"]
        ObjectPort["CitizenRepository"]
        DocumentPort["DocumentRepository"]
        FilePort["FileSpace"]
        NotebookPort["FederatedNotebook"]
    end

    subgraph Adapters["具体 Adapter"]
        ObjectAdapter["ObjectDbRepository"]
        MemoryAdapter["MarkdownMemoryRepository"]
        DeskAdapter["FilesystemFileSpace"]
        NotebookAdapter["Markdown/Git Notebook Adapter"]
    end

    subgraph Media["物理介质"]
        SQLite[("SQLite")]
        Filesystem[("Filesystem / Git")]
        Vault[("独立 Notebook Vault")]
    end

    Catalog["Storage Catalog<br/>StoreSpec · Location<br/>位置 · 隔离 · 持久度 · 备份策略"]

    Objects --> ObjectPort --> ObjectAdapter --> SQLite
    Memory --> DocumentPort --> MemoryAdapter --> Filesystem
    Desk --> FilePort --> DeskAdapter --> Filesystem
    Notebook --> NotebookPort --> NotebookAdapter --> Vault

    ObjectAdapter -. "解析受管地址" .-> Catalog
    MemoryAdapter -. "解析受管地址" .-> Catalog
    DeskAdapter -. "解析受管地址" .-> Catalog
```

四层分别回答四个不同问题：

| 层 | 回答 | 不回答 |
| --- | --- | --- |
| Authority | 谁拥有数据语义、权限、状态机和公开 operation | 字节的绝对路径 |
| Port | 这一形态的数据最少需要哪些操作 | SQLite 表和 filesystem 调用细节 |
| Adapter | 如何把 Port 翻译成某个 backend 的安全操作 | 业务对象为什么允许这次写入 |
| Medium | 字节最终由什么技术承载 | OC 的业务语义 |

`StorageCatalog` 不是第五个串行 I/O 层，而是 Adapter 和 Storage Ops 共同消费的 **custody 控制面**。

## 1. 当前问题与重构动机

### 1.1 当前已有的正确基础

当前 Storage 已有三个值得保留的正确选择：

1. 生产只选择一个 `$OC_STORAGE_ROOT`，业务代码不得自行拼根路径；
2. `StorageCatalog` 通过稳定 store id 和 scope 生成 `Location`；
3. authority、recovery、derived 与 cache 已有显式区分，正常业务禁止回读 recovery。

当前工作树的 [`storage/core/layout.yaml`](../../storage/core/layout.yaml) 登记 29 个 store。`Medium` 枚举有
`sqlite`、`git-file`、`git-tree`、`filesystem`、`provider-home`、`derived`、`cache` 七个值。

### 1.2 当前混淆了三套分类轴

七个 `Medium` 值并非同一维度：

- `sqlite`、`filesystem` 是 backend 技术；
- `git-file`、`git-tree` 同时混入了组织形态和版本策略；
- `provider-home` 是 authority/lifecycle 模式；
- `cache`、`derived` 是数据角色和持久度。

因此调用方很难回答“有几种真实介质”：按枚举是七种，按底层技术其实主要是 SQLite、filesystem、
Git-backed filesystem 三类，Notebook 则是独立联邦 Markdown/Git authority。

### 1.3 当前 `Store` 一词承担了两种完全不同的含义

- `StoreSpec`：一个受管物理 store 的声明；
- `InjectedStore`：Citizen 所需的持久化 Port；
- `ObjectRows`：这个 Port 的 SQLite Adapter。

前者回答“住哪里、怎样托管”，后两者回答“怎样读写一条业务记录”。它们都叫 Store，造成
Repository 与 Storage Catalog 看起来像上下两层的错觉。

### 1.4 Memory、Desk、Notebook 的 Authority 已存在，声明面却悬空

- Memory 已有 visibility、frontmatter、读取、写入、检索和沉淀规则；
- Desk 已有 principal 隔离、quota、CAS/etag、move、trash/restore 和 audit；
- Notebook 已有独立 Vault、`notebook://`、read/search/capture、Git 同步与 Cockpit 浏览面；
- 但三者没有对齐的一级 Authority 目录和 manifest；Memory/Desk mutation 暂挂在旧 Context façade，
  Notebook 则由一个名为 `notebook-manager` 的 Project 代替 Domain 身份。

这使“业务 Authority”“运行实现”“物理介质”和“维护项目”混在三套名称空间中。

## 2. 设计原则

### 2.1 Authority、Port、Adapter、Medium 必须分开

同一份数据只允许一个 Authority。Port 按数据形态定义，Adapter 按具体 backend 实现，Medium 只承载字节。
任何一层都不得冒充相邻层：

- Catalog 不定义 Project schema；
- Repository 不决定 Project visibility；
- Domain 不拼绝对路径；
- Context 不直接写任意正文；
- Cockpit 不持有第二份 truth。

### 2.2 不建万能 Storage Adapter

SQLite 行、Markdown 文档、任意二进制文件和联邦 Notebook 没有一个有意义的最低公分母。禁止设计：

```text
UniversalStore.get/put/list/delete(anything)
```

这类接口会丢失 CAS、事务、流式文件、目录、全文检索、Git、联邦权限等真正承重的语义。目标只保留四种
窄 Port；未来新增形态必须先证明现有 Port 无法表达，而不是为了 backend 数量对称地增加接口。

### 2.3 ref 是身份，Location 是一次调用内的物理状态

业务对象和 Context 只保存：

- `project://...`
- `workitem://...`
- `memory://...`
- `desk://...`
- `notebook://...`

不得保存 `$OC_STORAGE_ROOT`、宿主路径、容器挂载路径或 Catalog `Location`。`Location` 只在 Adapter
初始化或一次操作内存在。

### 2.4 中心 Custody 与联邦 Authority 可以并存

Memory、Desk 和 Object DB 由 OC Storage Custody 管理。Notebook 保持独立 repo/Vault，由 Notebook
Domain 通过 federation Port 接入。统一产品接口不要求吞并物理 authority。

## 3. 四层目标模型

### 3.1 一级 Authority

#### 结构化对象 Authority

`Goal`、`Project`、`WorkItem` 继续拥有：

- 字段和 invariant；
- owner、membership、visibility；
- lifecycle 和 mutation；
- ContextConfig；
- 对外 Resource/Tool/Command。

它们通过 `CitizenRepository` 持久化到中心 Object DB，但不 import SQLite。

#### Memory Authority

Memory 拥有：

- global/project/work-unit 正文语义；
- frontmatter 契约；
- owner 记录与 project visibility；
- read/write/list/search/deposit；
- promotion/harvest；
- 索引引擎的反腐边界。

Memory 不是“Markdown 目录的别名”；Markdown 只是当前 Adapter 选择。

#### Desk Authority

Desk 拥有：

- `desk://` ref；
- authenticated principal 绑定；
- quota 和单文件限制；
- CAS/etag；
- move、trash、restore；
- content-free audit；
- 业务错误同貌策略。

Filesystem containment、safe open、atomic replace、fsync 等通用机制不属于 Desk 业务语义，应留在
Storage filesystem primitive 或具体 Adapter。

#### Notebook Authority

Notebook 拥有：

- `notebook://` ref；
- list/search/read/capture/promote；
- inbox 的 append-only 和人工晋级策略；
- 笔记正文、链接和知识结构；
- 联邦 Vault contract；
- Cockpit 的索引与按需正文读面；
- Notebook Ops 的治理入口。

Notebook Vault 仍是独立 Markdown/Git authority，不进入 Object DB，也不要求搬入 `$OC_STORAGE_ROOT`。

### 3.2 数据访问 Port

#### `CitizenRepository`

适用于结构化 Citizen：

```text
rows()
get(key)
put(key, document, expected_revision)
restore(key, snapshot)
```

要求：

- CAS 必须在 backend 的同一事务/原子操作中比较；
- Repository 只映射 persistence shape，不拥有字段合法性和业务权限；
- 测试可注入隔离实现；
- 不向 Domain 泄漏 SQL connection 或绝对数据库路径。

目标命名：

| 当前 | 目标 |
| --- | --- |
| `InjectedStore` | `InjectedRepository` 或 `CitizenRepositoryPort` |
| `ObjectRows` | `ObjectDbRepository` |
| `object_store.py` | `object_db.py` 或 `sqlite_object_backend.py` |

命名迁移可以后置，但最终必须消除 Repository Store 与 Catalog Store 的同名歧义。

#### `DocumentRepository`

适用于 Memory 和 Work Unit 正文：

```text
read(ref, byte_budget)
list(ref)
write(ref, body, metadata, expected_revision)
search(query, scope, limit)
```

并非每个实现都必须原生支持 search；检索可以由可重建索引 Adapter 组合，但 authority read/write 必须在
索引不可用时仍成立。

#### `FileSpace`

适用于 Desk 任意文件：

```text
stat(ref)
list(ref)
read(ref, byte_budget)
write(ref, stream_or_bytes, expected_etag)
mkdir(ref)
move(source_ref, target_ref)
trash(ref)
restore(trash_ref)
```

该接口保留文件和目录语义，不伪装成 row repository。

#### `FederatedNotebook`

适用于独立 Notebook Vault：

```text
list(limit)
search(query, limit)
read(notebook_ref, byte_budget)
capture(note)
promote(candidate, approval)
```

它明确表达联邦 authority：OC 调用公开能力，但不接管 Vault 的内部数据库、编辑器状态或 Git 双向同步细节。

### 3.3 具体 Adapter

首版目标 Adapter：

| Port | Adapter | Backend |
| --- | --- | --- |
| `CitizenRepository` | `ObjectDbRepository` | SQLite |
| `DocumentRepository` | `MarkdownMemoryRepository` | filesystem + optional Git versioning |
| `FileSpace` | `FilesystemFileSpace` | filesystem |
| `FederatedNotebook` | `MarkdownGitNotebookAdapter` | 独立 Vault + Git |

Adapter 负责：

- 调用 Catalog 取得受管 `Location`，或接收显式 federation endpoint；
- 把 Port 操作转换为 driver 操作；
- 实现 backend 级原子性、CAS、编码与 containment；
- 将底层错误转换为 Port 级错误；
- 不自行决定业务 visibility 或 approval。

### 3.4 物理介质

目标 backend 维度首版只保留：

- `sqlite`
- `filesystem`
- `external/federated`

Git 不再与 SQLite 并列为 backend，而是 filesystem 上的 versioning/recovery 策略。`cache` 和 `derived`
不再是 medium，而是 data role/durability。

## 4. Storage Catalog：Custody 控制面

### 4.1 定位

`StorageCatalog` 回答：

> 一个 OC 托管的逻辑 store，在本实例中位于哪里、按什么 scope 隔离、是什么 backend、丢失后怎样恢复、
> 正常运行是否允许读取。

它不回答：

- Project 有哪些字段；
- Memory frontmatter 是否合法；
- 某 principal 是否是 Project member；
- Notebook 某篇正文能否被当前用户读取；
- SQLite 表怎样 JOIN。

### 4.2 为什么它在侧面而非最底层串行链

真实调用关系是：

```text
Adapter ──向 Catalog 解析地址和 custody policy──▶ Location
Adapter ──通过 Driver 执行内容操作──────────────▶ SQLite/filesystem
Storage Ops ──按 Catalog inventory──────────────▶ backup/doctor/restore
```

Catalog 不是 runtime data proxy。I/O 字节不经过 Catalog 转发；它只产生经过校验的地址和策略。

### 4.3 Catalog 必须保留的职责

1. **Addressing**：store id + scope → 安全 `Location`；
2. **Containment**：scope segment、根逃逸和 provider 边界校验；
3. **Inventory**：列出实例所有受管 authority/recovery/derived/cache；
4. **Custody policy**：durability、normal-read、secret policy；
5. **Recovery routing**：声明 backup/restore strategy；
6. **Activation**：配置根不等于 authority 已完成切换；
7. **Ops input**：Doctor、迁移、备份和恢复从 Catalog 获取闭集，不猜目录。

### 4.4 Catalog 不应承担的职责

- 通用正文 CRUD；
- 业务 schema；
- 业务 authorization；
- Repository table mapping；
- Notebook 联邦索引；
- Cockpit 内容导航。

### 4.5 `StoreSpec` v2 轴拆分

目标 `StoreSpec` 将当前混合的 `medium` 拆成正交字段：

```yaml
id: project.memory
authority: memory
scope: project
address:
  template: durable/git/projects/{project}/memory
backend:
  kind: filesystem
  format: markdown-tree
  versioning: git
custody:
  role: authority
  durability: authoritative
  normal_read: authority-only
  secret_policy: scan
recovery:
  strategy: git-push
```

推荐闭集：

```text
backend.kind       sqlite | filesystem
backend.format     relational | json-document | markdown-tree | arbitrary-files | provider-native
backend.versioning none | git | provider
custody.role       authority | recovery | derived | cache
custody.durability authoritative | recoverable | rebuildable | ephemeral
```

联邦 Notebook 不必登记为 OC-owned store。若需要统一 Doctor 可见性，应登记 federation endpoint/health，
而不是伪造一个 `$OC_STORAGE_ROOT` 下的 `Location`。

## 5. Context 在本架构中的位置

### 5.1 Context 不是第五个存储层

最新 Context 设计中，`ContextProtocol` 与 `Citizen`、`Manager` 并列，是业务对象的第三元协议：

```text
Goal / Project / WorkItem
├── model       对象事实
├── manager     对象操作
└── context     资料、沉淀、协作与执行纪律
```

它不放在 Port 与 Adapter 之间，也不拥有 Memory、Desk、Notebook 或 Project 文档正文。

### 5.2 ContextConfig 的持久化位置

`ContextConfig` 是 Goal/Project/WorkItem 的 required member：

- 与宿主一起通过 `CitizenRepository` 写入 Object DB；
- 使用宿主同一个 revision/CAS；
- 只保存实例差异、收窄策略和稳定 ref；
- 不保存正文、绝对路径、Session handle 或最终 `ContextPack`。

因此 Context 与 Storage 的唯一持久化交点是：**宿主对象的 ContextConfig 作为结构化字段进入 Object DB。**

### 5.3 Context 如何使用 Authority

Context 编译器按宿主和当前执行现场生成 inventory：

```text
ContextProtocol 类型默认
+ ContextConfig 实例 binding/override
+ ContextEnvironment 当前认证现场
= ContextPack
```

`ContextPack.sources/sinks` 只包含稳定 ref 和公开 operation：

- `memory://...` 由 Memory Authority 读取或沉淀；
- `desk://...` 只允许显式绑定，由 Desk Authority 执行；
- `notebook://...` 只允许显式绑定或显式 sink，由 Notebook Authority 执行；
- `project://...`、`workitem://...` 由各业务 Authority 执行。

Context 不扫描整个 Desk/Notebook，不把正文复制进 ContextConfig，也不绕过目标域公开 operation。

### 5.4 Context 的最小关系图

```mermaid
flowchart LR
    Subject["Goal / Project / WorkItem<br/>Model + ContextConfig"]
    Protocol["ContextProtocol"]
    Pack["ContextPack<br/>refs + operations + instructions"]
    Authorities["Project · Memory · Desk · Notebook"]

    Subject --> Protocol --> Pack
    Pack -. "按稳定 ref 读取/沉淀" .-> Authorities
```

Context 是 Authority 之间面向一次工作的**编译计划**，不是新的 Authority、Repository 或 Storage。

## 6. 一级目录目标结构

### 6.1 `memory/`

```text
memory/
├── domain.yaml
├── api.py
├── manager.py
├── service.py
├── ports.py
├── model.py              # ref/frontmatter/DTO；不为每篇正文伪造 Citizen
├── adapters/
│   └── markdown.py
├── memory-ops/
└── README.md
```

归入：

- 当前 `brain-mcp/domains/memory/` 的业务规则；
- Memory capability/manifest；
- Markdown layout Adapter；
- Basic Memory 索引反腐层；
- Memory-specific doctor/reindex。

Brain MCP 只保留认证、wiring、MCP binding 和跨域 usecase。

### 6.2 `desk/`

```text
desk/
├── domain.yaml
├── api.py
├── manager.py
├── service.py
├── ports.py
├── model.py
├── adapters/
│   └── filesystem.py
├── desk-ops/
└── README.md
```

归入：

- principal、quota、etag、trash、restore、audit 等 Desk 语义；
- `desk://` ref；
- Desk capability/manifest。

通用 `DirectoryBoundary`、safe open、no-follow、atomic replace 等 filesystem primitive 继续留在
`storage/adapters/`，由 Desk filesystem Adapter 复用。

### 6.3 `notebook/`

```text
notebook/
├── domain.yaml
├── api.py
├── manager.py            # NotebookManager：公开 operation façade
├── service.py
├── ports.py
├── model.py
├── adapters/
│   └── markdown_git.py
├── notebook-ops/
└── README.md
```

真实 Vault 不住这个源码目录。它继续是独立 repo/mount，通过显式配置注入。

创建该目录前必须删除当前“仓库根 `./notebook` 是 Vault”的隐式 fallback，否则源码目录会被误扫描、
Cockpit 会把代码 Markdown 当笔记，capture 也可能写进源码。生产与开发都应显式配置 federation endpoint，
测试使用临时 Vault。

## 7. `notebook-manager` 合并设计

### 7.1 身份裁决

当前 `notebook-manager` 是 Project，但其描述包含 Notebook 本体、同步、备份、知识治理和执行角色。
Notebook 没有终点，不能合理地进入 `done`；它是长期 Authority，不是 Project。

终态：

- 新 `NotebookManager` 是 `notebook/manager.py` 中的 operation façade；
- 旧 `project://notebook-manager` 在迁移完成后归档；
- 不保留“Notebook Domain”和“Notebook Manager Project”两套 authority。

### 7.2 现有内容归位

| 当前内容 | 终态 owner |
| --- | --- |
| Notebook 正文、ref、read/search/capture/promote | Notebook Domain |
| backup、restore、sync、doctor、import、gardening 检查 | Notebook Ops |
| SilverBullet/Obsidian 服务壳 | External/Infra |
| `notebook-editor`、`notebook-gardener`、`notebook-synthesizer` | Team |
| cron/周期触发 | Schedule/Execution |
| Hermes/Claude Code profile | Team/Provider materialization |
| 一次具体 Notebook 改造 | 正常 Project/WorkItem，target 引用 Notebook capability |

### 7.3 Notebook Ops 边界

Notebook Ops 是 Notebook Domain 的运维工具箱，不是新的业务 Authority。它包括：

- Vault doctor；
- Git sync/backup receipt；
- restore drill；
- inbox backlog 检测；
- orphan/broken-link/gardening report；
- import；
- SilverBullet contract check。

Ops 可以调用 Notebook Port 和 federation adapter，但不得绕过 Notebook operation 任意改写已有笔记。
需要语义编辑的动作仍由带审批的 Notebook operation 或人用编辑器执行。

### 7.4 Team scope 迁移

三个 Notebook 角色与对应 skill/plugin 已从历史 Project scope 改成 `project: "*"` 的全局 Authority
能力。Team 当前没有独立 domain label 轴，因此通配 Project 表示“可服务任何业务 Project”，而不是
Notebook 自己重新成为 Project。历史 slug 已从 Team project 闭集删除，不保留双写兼容。

## 8. Cockpit 投影

Cockpit 按用户任务组织，不照搬源码目录或物理介质。

### 8.1 用户内容面

| 用户入口 | 展示 |
| --- | --- |
| 文件 | Desk 收件、最近文件、目录、上传、移动、回收站、归入 Project |
| 知识 / 我的笔记 | Notebook 索引、搜索、按需正文、capture；编辑仍在外部编辑器 |
| 知识 / 系统沉淀 | Global Memory 的授权索引与按需正文 |
| Project 详情 | Documents、Intent、Project Memory、相关 WorkItems |
| WorkItem 详情 | Context、Reports、Outputs、Artifacts、沉淀动作 |

### 8.2 Storage Health 管理面

介质和 custody 信息只进入管理员/运维页面：

- Object DB 与 runtime DB 健康；
- durable Git 备份新鲜度；
- Desk snapshot；
- provider snapshot；
- activation；
- recovery/restore drill；
- derived index 是否可重建；
- Notebook federation health。

用户不需要在内容导航中理解 SQLite、git-tree 或 filesystem。

### 8.3 快照纪律

- Cockpit Snapshot 只带 metadata/index/ref；
- Memory、Notebook、Desk 正文按需读取；
- `null` 表示源不可达，`[]` 表示 authority 确认为空；
- Cockpit 不创建第二份全文索引或业务 truth；
- mutation 必须回到对应 Authority 的公开 operation。

## 9. 依赖与组装方向

目标依赖方向：

```text
Cockpit / CLI / Hand
        ↓
Brain MCP application/usecase
        ↓
Authority Manager / Service / ContextProtocol
        ↓
Port
        ↓
Adapter ──────▶ Storage Catalog（OC-owned 地址与 custody）
        ↓
Backend Driver
        ↓
Physical Authority
```

规则：

1. Domain 不 import Brain MCP app；
2. Domain 不读取 `$OC_STORAGE_ROOT`；
3. Brain composition root 绑定 Port 实现；
4. Adapter 可依赖 Storage public API，不依赖 Storage Ops CLI；
5. Catalog 不反向 import 业务 Domain；
6. Federation Adapter 接收显式 endpoint，不伪装成 OC-owned Location；
7. Context compiler 只依赖 Authority 公开 ref/operation，不 import 介质实现。

## 10. 迁移计划

当前进度：Phase 0–5 已实现并由 Storage/Brain/Panel/Web 测试守住；Phase 6 中重复业务实现与 owner
Resources 迁移已完成，但删除旧 Context 一级公民的部分严格暂停在生产 P13 人工门之前。

### Phase 0：立名与结构闸

- 确认本设计；
- 建 `layout.authority ⊆ domain manifest ∪ infrastructure exemption` 检查；
- Catalog 文档与当前 29 store 对齐；
- 给 Repository Store 与 Catalog Store 加术语检查/文档说明；
- 给旧 ContextManager 的 Memory/Desk mutation 加退役前置门。

完成门：删除旧 ContextManager 不会使 Memory/Desk capability catalog 净减少。

### Phase 1：建立三个一级 Authority 壳

- 创建 `memory/`、`desk/`、`notebook/` 的 manifest、public API、manager/service/ports；
- 暂不移动物理数据；
- Brain MCP binding 改为调用一级模块；
- 保持公开 tool/resource 名和 ref 不变。

完成门：三个 Authority 都能被 Domain/Capability Catalog 发现，且没有第二份业务实现。

### Phase 2：抽离 Port 与 Adapter

- 将 `InjectedStore`/`ObjectRows` 命名和接口收成 `CitizenRepository`；
- Memory 分出 `DocumentRepository` 与 Markdown Adapter；
- Desk 分出 `DeskService` 与 `FilesystemFileSpace`；
- Notebook 分出 federation Port 与 Markdown/Git Adapter；
- 保留现有行为构造式测试。

完成门：Domain service 测试可注入 fake Port；Adapter 测试独立验证 backend 行为。

### Phase 3：Catalog v2 轴拆分

- 为 `StoreSpec` 增加 backend/format/versioning/role；
- 提供 layout v1 → v2 机械迁移；
- Doctor、backup、snapshot、migration 改读新轴；
- 删除以 `cache`/`derived` 冒充 medium 的逻辑；
- 保持 store id 和物理路径不变，避免无意义数据迁移。

完成门：同一 Catalog inventory 可机械解释所有 OC-owned store 的 addressing、runtime-read 和 recovery。

### Phase 4：合并 `notebook-manager`

- 先移除 repo-root `./notebook` Vault fallback，改为显式 endpoint；
- 将 Notebook tools/resources/capture 迁入一级 Notebook；
- 将 external Notebook 脚本分类为 Notebook Ops 与 External shell；
- Team 增加 Notebook capability scope；
- 迁移三个 Notebook roles/profile；
- 归档 `project://notebook-manager`；
- 移除 Board 和 Project 专属兼容映射。

完成门：归档 Project 后，Notebook browse/capture/edit/gardening/synthesis/backup/restore 全部仍有唯一 owner。

### Phase 5：Cockpit 补齐人面

- 增加 Desk 文件面；
- 增加 Memory 授权按需正文面；
- 保持 Notebook 现有索引 + 按需正文；
- Project/WorkItem 页面按 ref 聚合相关 Authority；
- 增加 Storage Health 管理页。

完成门：用户能按“文件、知识、Project、WorkItem”完成任务，不需要理解物理 medium。

### Phase 6：删除兼容层

- 删除 Context 下的 Memory/Desk mutation façade；
- 删除 Brain MCP 中重复业务实现；
- 删除旧 Notebook Project scope；
- 删除 legacy Catalog 字段和路径 fallback；
- 更新 `storage-plane` 为 current 终态并退役本 draft。

## 11. 验证策略

### 11.1 架构闸

- 每个业务 authority 必须有唯一 manifest owner；
- Catalog 不得 import domain；
- Domain 不得读取 `OC_STORAGE_ROOT` 或拼 Catalog 子路径；
- ContextConfig 不得包含绝对路径；
- Notebook 源码目录不得被识别为 Vault；
- recovery store 不得被 runtime purpose 解析；
- 一个 ref scheme 只有一个正文 authority。

### 11.2 Port contract tests

每个 Port 提供共享 contract suite：

- 正常读写；
- not-found；
- stale CAS/etag；
- rollback/restore；
- scope/containment；
- 大小与 byte budget；
- backend 错误转换。

Fake 与生产 Adapter 必须通过同一语义测试；backend 特有行为另有 Adapter 测试。

### 11.3 安全负例

- caller 自报 principal 不生效；
- Desk/Notebook 路径穿越和 symlink 逃逸拒绝；
- 无权、非法 ref、不存在对象按各 Authority 既定策略同貌；
- Notebook capture 不接受 caller path；
- Context 不因绑定 ref 获得更宽 visibility；
- recovery/backup 不成为正常读 fallback。

### 11.4 恢复门

- SQLite 使用一致性 backup API；
- Git remote receipt 验证远端 HEAD；
- Desk snapshot 可恢复到空根；
- Notebook Git/Vault 有独立 restore drill；
- derived index 从 authority 全量重建；
- Doctor 区分“运行健康”和“异机灾备完成”。

## 12. 关键不变量

1. 一个逻辑对象恰好一个 Authority；其余只能是 ref、derived 或单向 recovery。
2. Authority 拥有业务语义；Port 只定义数据形态；Adapter 只翻译 backend；Medium 只承载字节。
3. 不存在 Universal Store；不同数据形态不被压成最低公分母 CRUD。
4. `StorageCatalog` 是 custody 控制面，不是正文代理、Repository 或业务权限层。
5. 所有 OC-owned 物理地址只由 Catalog 产生；联邦 Authority 使用显式 endpoint。
6. Repository 的 CAS 必须在 backend 原子操作中执行，不能在 Domain check-then-write。
7. Memory、Desk、Notebook 是一级 Authority，不再借 Context 或 Project 代持声明面。
8. `notebook-manager` 的长期职责归 Notebook；Ops、Team、Schedule、External 各自保留正交 owner。
9. Context 是宿主业务对象的第三元协议；只编译 ref、operation 与纪律，不拥有正文。
10. ContextConfig 与宿主同 identity、revision 和 lifecycle；ContextPack 不持久化。
11. Cockpit 按用户任务组织，正文按需读取，介质只出现在 Storage Health。
12. Provider 物理纳管不等于语义吞并；Notebook 联邦接入也不等于搬入 Storage 根。
13. 迁移不长期双写，不以 fallback 或 symlink 掩盖 authority 未切换。
14. 所有 authority 都必须有已验证恢复路径；derived/cache 不进入普通备份。

## 13. 非目标

本重构不做：

- 把所有正文迁入 SQLite；
- 把 Notebook Vault 搬入 Object DB 或 `$OC_STORAGE_ROOT`；
- 自研新的数据库、对象存储或知识引擎；
- 为每篇 Memory/Notebook 文档创建 Citizen 行；
- 让 Storage Catalog 代理每一次 I/O；
- 让 Context 成为统一文件系统或通用写口；
- 为目录对称而强制所有 Authority 使用相同 Port；
- 在 Cockpit Snapshot 中复制全文。

## 14. 相邻设计

| 关注点 | 文档 |
| --- | --- |
| 当前 Storage 生产事实 | [`storage-plane.md`](storage-plane.md) |
| 结构化对象与新 Context | [`context-interface.md`](context-interface.md) |
| Memory authority | [`memory-plane.md`](memory-plane.md) |
| Notebook、主仓和 durable Git 分仓 | [`repo-topology.md`](repo-topology.md) |
| Domain/Resource owner | [`domain-resource-protocol.md`](domain-resource-protocol.md) |
| Cockpit 人面投影 | [`opc-cockpit.md`](opc-cockpit.md) |
| principal 与 visibility | [`tenancy.md`](tenancy.md) |

---
*维护：本章是 Storage Authority 重构目标的唯一 draft。实施中只在此更新终态设计；具体任务、批次、命令和验收记录进入 brief/WorkItem。完成切换后将稳定结论并入 `storage-plane.md`，再删除或归档本章，避免出现两个 current canon。*
