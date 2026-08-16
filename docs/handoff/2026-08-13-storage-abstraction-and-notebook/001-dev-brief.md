---
ticket: 2026-08-13-storage-abstraction-and-notebook
seq: 001
side: dev
---

# Storage 抽象全景与 Notebook 终局设计 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正，写下一条消息。
>
> 本单是**架构梳理与裁决请求**，不是部署单。请先核对现状与边界，不要直接改代码、迁数据或引入新服务。

## 基于哪个 commit

```text
one-creator@3ba7fead0000b15645ee9778b484b042865b13d7
oc-cockpit@N/A    本单不要求修改或部署 cockpit
```

## 一、创始人的目标

OC 的使命不是造一个笔记 App，而是做**连接人与 Agent 的上下文操作系统/上下文编译器**。Notebook
是这个使命的关键输入面，目标需要同时满足：

1. **人和 Agent 使用同一份知识资产，但获得不同分辨率。**
   - 人需要富编辑、可视化、所见即所得和低上下文切换。
   - Agent 需要按任务编译的最小保真 Context Pack；载荷可能是 Markdown、JSON、文本片段或关系邻域。
2. **摆脱 Obsidian 作为闭源外部壳带来的双中心和中转双写。**
   最终希望在 Cockpit 内完成浏览和编辑，同时保持数据自主、可迁移、可恢复。
3. **Storage 内的 SQLite、Memory Markdown、Central Desk、Work/Backlog 与 Notebook 应共享一条技术主干，**
   但不能为了表面统一，把所有事实压进一个数据库、一种文件格式或通用 CRUD。
4. **glue-only、开源优先、不锁死。**
   编辑器、同步器、Wiki 生成器都应是可替换件；OC 只拥有稳定身份、领域语义、权限、编译和边界。
5. **从第一性原理重判，但不推翻已经证明正确的抽象。**
   要先看清现有 Storage 全貌，再判断缺的是文档、边界收口、Notebook 接入，还是新的公共 profile。

前期调研结论需要作为输入而不是直接裁决：

- “Markdown 给 Agent、HTML 给人”方向上抓到了接收者差异，但表达不准确。
- 更准确的是：**结构化语义/开放正文做真身，富交互视图给人，任务化投影给 Agent，HTML 只是渲染结果。**
- OpenWiki 更像 Agent 文档/Wiki 编译器，不是 Notebook 编辑器或 authority。
- Tiptap/ProseMirror 可作为未来 Cockpit 富编辑壳；Yjs 只应是协作会话机制，不应反向成为 OC 业务真相。

## 二、当前七层架构

当前系统不是“一层 Storage”，而是一条从业务动作到物理字节的七层栈：

```text
L5  Human / Agent Projection
        Cockpit · Context Pack · MCP Resources
                        │
L4  Stable Ref / Resource Protocol
        memory:// · work:// · desk:// · repo:// · artifact://
                        │
L3  Mutation Contract
        approval · audit · writes · validate-after
                        │
L2  Domain Object / Operation
        read · create/upsert · transition · append · amend · document · compile
                        │
L1  Authority Adapter
        SQLite · Desk · Memory files · Backlog · Notebook · Provider Home
                        │
L0  Storage Custody
        Catalog · Location · scope · medium · durability · backup
                        │
L-1 Physical Media
        SQLite/WAL · durable Git · filesystem · independent repo · provider-native state
```

Recovery/Governance 横跨全部层：activation、backup、snapshot、recovery export、secret scan、doctor、
validator 与 `--check`。

### L0 · Storage Custody

权威入口：

- `storage/core/layout.yaml`
- `storage/model.py`
- `storage/api.py`
- `docs/design/5-storage/storage.md`

它已经统一：

- 唯一 `$OC_STORAGE_ROOT`；
- `StoreSpec(authority, medium, scope, path, durability, backup, normal_read, secret_policy)`；
- typed `Location` 与 Catalog 寻址；
- containment、symlink/path traversal 防护；
- activation、backup、restore、snapshot、doctor。

它只回答“字节住哪、怎样安全活过故障”，不拥有业务 schema、状态机或 mutation。

### L1 · Authority Adapter

不同介质保留各自正确机械：

| Authority | 当前 adapter / 机制 | 关键语义 |
|---|---|---|
| WorkItem/Lease/Run/Session | `brain-mcp/kernel/oc_store.py` | WAL、`BEGIN IMMEDIATE`、schema version、revision/lease 定序 |
| Central Desk | `storage/desk.py` | list/stat/read/write/move/trash/restore、ETag CAS、atomic replace、quota |
| Memory/Work files | `brain-mcp/domains/memory/memory_space.py` | project/work ref、frontmatter、tier/owner、archive 后 ref 稳定 |
| Card/DAG | `brain-mcp/domains/execution/backlog_backend.py` | 读直解 Markdown、写走 Backlog CLI、Brain 单写 |
| Notebook | `brain-mcp/domains/notebook/notebook_tools.py` | 独立 repo/mount、glob/open、capture 只新建不覆写 |
| Hermes Home | Storage provider adapter | OC 管位置/恢复，Hermes 管原生格式与生命周期 |

### L2 · Domain Object / Operation

`domain/manager.py`、`domain/operation.py` 与各公民 `model.py/manager.py` 已把业务改动声明为 typed
operation，而不是 CRUD：

- `read`
- `write(create/upsert)`
- `transition`
- `append`
- `amend`
- `document`
- `compile`

`OperationSpec` 声明 target、可改字段、状态前置、幂等、审批、validators、writes 和 exposure。
同一份定义继续派生 manifest、MCP schema 与 disclosure。

### L3 · Mutation Contract

`brain-mcp/kernel/mutation_contract.py` 与各域生成的 `domain.yaml` 统一：

- mutation 是否已声明；
- 写向哪个 authority；
- approval policy；
- implemented-by；
- validate-after；
- metadata-only audit。

它统一的是**写入治理**，不是底层写入算法。SQLite、Desk、Backlog、Memory 仍由各自 adapter 保证原子性。

### L4 · Stable Ref / MCP Resource

`context_resources.py`、`desk_resources.py` 与 Context registry 统一：

- `memory://`、`work://`、`desk://`、`repo://`、`artifact://` 等稳定身份；
- MCP list/template/read；
- MIME、audience、lastModified、truncation、ETag；
- 不存在、无权、语法错误的 fail-closed 同貌。

它是读取/投影协议，不拥有正文。

### L5 · Context Compiler / Projection

Cockpit、MCP Resources、Progressive Disclosure、Context Pack、generated catalog、搜索/索引等都属于：

```text
authority → compile → receiver-specific projection
```

这些只能派生，不能回写或成为第二 truth。

### L6 · Recovery / Governance

包括：

- SQLite recovery export；
- durable Git backup；
- Desk/provider snapshot；
- secret scan；
- activation evidence；
- domain validators、`--check` 和 doctor。

## 三、现有统一到底统一了什么

当前已经存在的公共脊柱是：

```text
Stable Ref
→ Domain Operation
→ Mutation Contract
→ Authority Adapter
→ Physical Store
→ Audit/Event
→ Human/Agent Projection
```

已经统一：

- 寻址和 owner/scope；
- 操作如何声明与暴露；
- 谁能调用、是否审批；
- 写向哪里、写后校验什么；
- 如何审计；
- 如何被人和 Agent 稳定引用与投影。

有意没有统一：

- SQLite 与文件的事务算法；
- 正文格式；
- lifecycle/state machine；
- 并发机制；
- 备份介质。

这与 `domain-resource-protocol.md` 的裁决一致：**操作统一为 Mutation Contract，不统一为 CRUD。**

## 四、当前真实缺口

### 1. Context 声明面过宽

当前 `context/domain.yaml` 同时声明：

- ref syntax / carrier lifecycle；
- Memory body write surface；
- Desk file access surface。

因此 Context 看起来同时像协议域、Memory 域、Desk 域和 Storage facade。需要裁定：

- Context 是否只保留 ref/carrier/budget/projection；
- Memory 与 Desk 的操作声明是否回到各自 resource family；
- 是否需要升格为独立一级公民，还是只拆清 manifest/manager 边界。

### 2. Notebook 尚未接入公共脊柱

Notebook 当前：

- 不在 Storage Catalog；
- 没有自己的 domain manifest；
- 没有 `notebook://` 稳定 ref；
- 读写仍由独立工具直接操作文件；
- 没有统一 mutation/approval/audit/CAS 契约。

这是本次最明确、最高价值的接入点。

### 3. Execution 语义存在但声明分散

真实 authority 已经分清：

- Card/DAG → Backlog Markdown；
- lease/run event → SQLite；
- WorkItem → SQLite；
- Brain 单写和跨 authority 次序 → use case。

但 Execution 没有独立顶层 manifest，声明分散在 WorkItem、Context 与 Brain execution implementation。
需要判断这是合理组合，还是需要一个只声明语义、不吞并 WorkItem 的 Execution resource family。

### 4. Canon 与现状有历史差异

旧 `domain-resource-protocol.md` 曾描述 Memory/Execution 的终态形状；当前生成 capability catalog 的八个域
实际是 Team、Project、Goal、Infra、Context、WorkItem、Architecture、Project Intent。

必须先区分 current / planned / historical，不能直接按旧终态文字重构。

## 五、建议下一步

### P0 · 先固化全景，不改系统

在 current Canon 中补一张“七层架构 + 代表调用链 + truth/facade/projection/cache/recovery”全景图。
避免继续把 Storage、Context、Memory、Resource 混成一个词。

至少画清四条链：

```text
Desk write
→ desk_write mutation
→ Mutation Contract
→ storage_port.desk
→ Desk.write(expected_etag)
→ atomic replace

Memory write
→ memory_* mutation
→ Mutation Contract
→ memory implementation
→ memory_space
→ Storage Catalog
→ Markdown authority

WorkItem write
→ WorkItemManager typed operation
→ Mutation Contract
→ revision OCC
→ oc_store
→ principal SQLite

Card mutation
→ lease verify(SQLite)
→ Backlog adapter
→ Backlog CLI(Markdown authority)
→ run_event/outbox(SQLite)
```

### P1 · 裁定 Context / Memory / Desk 边界

目标不是为了对称强拆，而是让每个资源的 truth owner 与 mutation declaration 不说谎。

### P2 · 让 Notebook 接入现有主干

目标形状：

```text
notebook:// stable ref
→ Notebook semantic operations
→ Mutation Contract
→ independent Git authority adapter
→ Cockpit rich human projection
→ task-specific Agent projection
```

注意：接入 Storage 不等于吞并独立 Notebook repo。Storage 可以只登记 federation/custody adapter；
Notebook 的 Git authority 和可迁移正文仍保留。

### P3 · 再决定是否抽 Content Resource Profile

不要先造万能 Content Kernel。只有 Notebook、Memory、Desk text、Work documents 开始重复出现这些机械时再抽：

- ETag/CAS；
- atomic text write；
- revision；
- MIME/body profile；
- common metadata；
- move/trash；
- render/export。

即使抽，也应是 Domain Resource Protocol 下的窄 profile，不是新的一级母域。

### P4 · 人类富编辑与 OpenWiki 后置

- Cockpit 富编辑器可优先评估 Tiptap/ProseMirror；
- Yjs 只在出现多设备离线或多人实时协作需求时加入；
- OpenWiki 作为可删除、可重建的 Agent Wiki/compiler projection；
- HTML 只作为经过 sanitize 的渲染输出，不成为 authority。

## 六、请 core 执行

```bash
cd /home/claude-user/workspace/one-creator
git pull --ff-only origin master
git rev-parse HEAD

# 只读核对，不改代码、不迁数据
sed -n '24,225p' docs/design/5-storage/storage.md
sed -n '114,166p' docs/design/1-citizens/citizens.md
sed -n '1,360p' context/domain.yaml
sed -n '1,260p' workitem/domain.yaml
sed -n '1,260p' storage/api.py
sed -n '1,560p' storage/desk.py
sed -n '1,300p' brain-mcp/domains/memory/memory_space.py
sed -n '1,280p' brain-mcp/domains/execution/backlog_backend.py
sed -n '1,220p' brain-mcp/domains/notebook/notebook_tools.py
```

核对后新增：

```text
docs/handoff/2026-08-13-storage-abstraction-and-notebook/002-core-report.md
```

请在 report 中回答：

1. 七层是否与生产代码/部署事实一致；若不一致，逐项给出文件与事实。
2. Context 当前承载 Memory/Desk 声明面是有意终态还是待拆过渡态。
3. Notebook 作为 federated authority，接入现有脊柱的最小边界是什么。
4. Execution 是否需要独立 manifest/resource family，还是保持 WorkItem + adapter 组合更诚实。
5. 是否已经出现足够重复，值得抽 Content Resource Profile；没有则明确写“不抽”。
6. 推荐先写哪一份 ADR/Design Canon，以及实施前必须守住哪些不变量。

## 七、怎么算成功

- `002-core-report.md` 明确区分 current / planned / historical。
- 对七层逐层给出代码事实，不只复述本文。
- 对 Context、Notebook、Execution、Content Resource Profile 四个问题给出明确结论和理由。
- 不产生代码改动、数据迁移、服务重启或新的双写。
- 不把 OpenWiki/Tiptap/Yjs 直接选成 authority。

## 八、怎么算失败

- 直接开始实现富编辑器或迁 Notebook。
- 把“统一技术架构”解释成“全部进 SQLite/Markdown/HTML”。
- 新造一个与 Storage、Domain Resource Protocol、Mutation Contract 平行的母域。
- 只按历史 research/ADR 推理，没有核对 current code 与 generated manifest。
- report 没有回答上述六个问题。

失败时无需贴大日志；只贴：

- 失败的只读命令；
- 退出码；
- 缺失/冲突文件的路径；
- 前后约 20 行最小片段。

## 九、已知风险 / 不可逆动作

- 本轮无不可逆动作；明确禁止部署、迁移和写 authority。
- `docs/handoff/` 是流水，不是长期索引。core 裁决后，长期有效结论必须上浮到 ADR/Design Canon，
  handoff 只保留指针。
