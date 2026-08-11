---
id: "0111"
title: "Storage 独立成一级托管模块：统一根、Central Desk 与受管 Hermes Home"
status: accepted
date: "2026-08-11"
deciders: [founder]
tags: [storage, custody, paths, desktop, hermes, backup, migration]
project: "one-creator"
decision: "新增顶层基础模块 storage/ 与唯一实例根 OC_STORAGE_ROOT；把 OC 自有运行数据迁出 HERMES_HOME；新增独立于 Project 的 Central Desk（desk://<principal>/<path>）作为远程中心文件空间；Hermes 原生 Home 物理纳入 providers/hermes/home，由 OC 托管位置与生命周期、由 Hermes 保持格式与语义 authority。"
why: "Hermes 已退回常驻事件入口与平级 Hand，OC 的数据库、Memory、项目注册表、平台表和审计继续寄居 HERMES_HOME 会让物理所有权反向绑死 provider；同时创始人缺少一块不依附 Project、能让所有远程 Hand 看到同一份文件的中心目录。现有 home.py、oc_store.py、memory_space.py、oc_paths.py 只分别收口局部介质，系统级仍没有统一 Storage Catalog、统一根和可演练的恢复边界。"
design_refs: [storage-custody]
superseded_by: null
depends_on: ["0110", "0097", "0098", "0101", "0102"]
related_to: ["0033", "0091", "0109"]
---

# ADR 0111 · Storage 独立成一级托管模块：统一根、Central Desk 与受管 Hermes Home

> **一句话(Y-statement)**：在 Hermes 已从任务/看板 authority 退回常驻事件入口与平级 Hand、而
> OC 自有数据仍寄居其原生 Home 的背景下，面对系统路径随 provider 漂移、跨介质寻址分叉、以及
> 没有 Project 外中心文件空间的问题，我们决定建立 **Storage Custody**：一个顶层 `storage/`
> 基础模块、一个 `$OC_STORAGE_ROOT` 实例根、一块 Central Desk，以及受管但不被吞并的 Hermes Home；
> 放弃“把 `hermes-home` 改名继续混住”和“把所有业务声明集中进一个数据目录”，以得到稳定寻址、
> 可替换 provider 与可演练恢复，接受一次停写迁移、备份通道重画和路径调用方批量收口的成本。

## 决定

### 1. 四层是依赖层，六轴仍是关注点轴

OC 的运行时依赖固定为：接入与呈现 → Brain MCP 协调与用例 → 领域一级公民 → Storage Custody。
它不取代 `architecture/core/axes.yaml` 的声明、上下文、控制、命令、存储、治理六轴；两套模型正交。

`storage/` 是**一级基础模块，不是业务一级公民**。它拥有位置、介质、事务、原子文件、备份、恢复与
provider mount；它不拥有 WorkItem 状态机、Memory 可见性、Project members、Backlog 字段或 Hermes
cron 语义。

### 2. 一个实例根，多个有意不同的 scope

新增唯一生产根 `$OC_STORAGE_ROOT`。其下区分：需离机恢复的 durable、运行期 DB state、可重建
derived/cache、以及外部 provider 的原生 Home。统一根不意味着一个大数据库，也不意味着所有数据按
同一维度分区：`oc.db` 可按 principal 分家，Project Memory/Backlog 按 Project/WorkItem 分，平台表在
所有用户之外。

主仓 `goal/core`、`project/core`、`team/core` 等声明继续住拥有它们的业务模块；Notebook 继续是独立
联邦 authority。Storage Catalog 登记并寻址它们，不吞并它们。

### 3. Central Desk 是 Project 外的中心文件空间

新增 **Central Desk（中央桌面）**：一块 principal-owned、与 Project/WorkItem 正交的普通目录空间。
它等价于把个人电脑上的 Desktop 搬到远程中心：Hermes、CC、Codex 等 Hand 代表同一 principal 工作时，
经 Brain MCP 看见同一份权威目录；手侧若物化，只能是可删除 cache。

稳定地址为 `desk://<principal>/<path>`。调用方不传 owner，owner 从认证 principal 注入。Desk 支持自由
子目录与任意文件类型，适合未归项目的材料、外部交互收件、跨项目资料和通用交付文件；它不装 secret、
运行日志、DB、Project/WorkItem authority 或可重建 cache。Desk 本体用版本化快照备份，不强迫整个目录
进 Git；需要 Git 语义的内容应进入项目仓、OC 的文本 authority，或由用户在明确子目录单独初始化。

### 4. Hermes 是受管 provider，不再是 OC 的数据之家

Hermes 在执行语义上与 CC/Codex 平级；在部署拓扑上因常驻、外部事件和定时触发而属于
**managed resident provider**。其原生 Home 迁到：

```text
$OC_STORAGE_ROOT/providers/hermes/home/
```

`HERMES_HOME` 精确指向该目录。OC 管它的位置、挂载、备份分类、doctor 与恢复；Hermes 继续拥有目录内
原生格式和行为。`config.yaml`、cron authority、Hermes 私有 memories 等按 policy 备份；profiles 等
物化物可重建；sessions 按保留期；logs/cache 可弃；`.env` 与凭证禁止进入备份。

迁移不能把今天的混合 `hermes-home` 整体搬过去：必须先把 `oc.db`、OC Memory、projects registry、
platform、audit、usage 与 exports 搬到 OC 自有区，再把剩余“纯 Hermes Home”原样迁入 provider 区。

### 5. 领域 ref 稳定，物理位置只在 Storage Catalog

`project://`、`workitem://`、`work://`、`memory://` 等领域 ref 不携带机器、Hand 或绝对路径。
Central Desk 增加 `desk://`。内部通过 store id 与 scope 请求位置；业务代码不得读取
`OC_STORAGE_ROOT` 后自行拼路径。`HERMES_HOME` 只允许出现在 Hermes provider adapter 与部署接线。

### 6. Kanban 代码可先行，正式 authority 等最终地址

ADR 0110 的 Backlog 后端已经通过 `unit_dir` 端口隔离路径，因此其代码与测试不被 Storage 阻塞；但
`OC_CARD_BACKEND=backlog` 成为生产默认、以及第一份需要长期保留的 Backlog authority，必须等待
`work.unit` 解析到 `$OC_STORAGE_ROOT/durable/git/projects/<project>/work/<unit>`。这是切换门，不是让
Storage 反向拥有 Card/DAG/Run 语义。

## 为什么不选另外三条路

| 方案 | 不选原因 |
|---|---|
| 保持 `./hermes-home` 不动 | provider 名继续决定 OC 数据地址；换 Hermes 等于搬整个 OC |
| 只把 `hermes-home` 改名成 `oc-home` | 只洗名字，不拆 authority；混住与备份边界原样保留 |
| 所有内容塞进一个 `oc.db` | Project/Desk/Memory 文件要被人和 agent 直接读；声明需要 Git diff；介质判据被抹平 |
| 把业务声明也搬进 `storage/` | 领域失去对真相的所有权，`storage/` 变成新的母域 |

## 后果

- Hermes 可以替换、重装甚至整棵删除，而不丢 OC 业务真相；只失去 Hermes 自己的 provider 状态。
- 所有中心运行数据第一次有统一实例根、统一 inventory 和统一恢复入口。
- Project 外首次有稳定、跨 Hand、可寻址的中心文件空间；不再拿 Memory、Notebook 或临时项目冒充桌面。
- 现有 `home.py`、`oc_paths.py` 与各类 `OC_*_ROOT` 要被统一 facade 吸收；迁移期允许短期兼容映射，终态不留永久软链或双写。
- Desk 的任意文件要求独立于 Git 的版本化快照通道、容量/配额、原子写、回收站和路径穿越防护。
- 目标态落地前，现行真相仍以 `docs/design/storage-plane.md` 为准；目标设计见
  `docs/design/storage-custody.md`，执行路径见
  `docs/briefs/storage-custody-convergence-spec-and-plan.md`。

## 关键边界

- **物理托管不等于语义吞并**：Hermes Home 在 OC 根下，但仍是 provider-owned native home。
- **Desk 不等于 Project、Memory 或 Notebook**：它的主体是 principal，内容可长期存在，不要求先归项目。
- **统一根不等于统一介质**：SQLite、Git 文本、普通文件、快照和 provider-native state 各守自己的判据。
- **备份只出不进**：正常业务逻辑永远不读 recovery export。
- **迁移不长期双写**：停写、复制、验证、切根、观察、清旧；旧根只作短期只读回滚点。

> 注：这是决策档案，不是现状参考。系统现在怎么设计看 `docs/design/`；本文过期会被加历史 banner。
