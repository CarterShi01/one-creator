---
doc: design
title: "存储面 — 六种介质 · 介质/派生物/备份通道三层 · 有界结构 vs 无界正文"
status: current
summary: "存储形态由四问(谁写·增长有没有界·归谁·谁读)推导,不由技术偏好选;先把介质/派生物/备份通道三层分开,再落六种介质;oc.db 存有界结构(workitem/record/work_lease/session/export_state 五张表)、Memory 存无界正文;三条不变量:一处 authority 其余非派生即引用、隔离结构性、authority≠存储形态且没有任何逻辑读备份 —— M0–M4 已落地,squad/usage/ownership 三样经论证留在 oc.db 之外"
canon: storage-plane
adrs: ["0100", "0099", "0098", "0097", "0096", "0091", "0086", "0081", "0066", "0062", "0049", "0033", "0021", "0005"]
last_reconciled: "2026-08-08"
---

# 存储面(storage-plane)

> **本章 = "OC 的真相住在哪"的单一真相源。** 决策史在 ADR;Memory 那一格的完整设计在
> [`memory-plane.md`](memory-plane.md);迁移动作在
> [`../briefs/storage-convergence-spec-and-plan.md`](../briefs/storage-convergence-spec-and-plan.md)。
>
> **落地状态(2026-08-08)**:storage-convergence M0–M4 已进 master ——中心 Memory 空间建成、
> ADR 0096 的整套跨机机制删除、`record` 表补上 `owner` 列、`project.members` 从死字段变承重。
> 本章下文的"终态"因此**已经是现状**,§6 保留迁移表是为了让读者知道东西**从哪搬来的**。
> [`runtime-storage-plane.md`](runtime-storage-plane.md) 仍单独存在(它展开 §3 的 ② 那一格)。

## 0. 一句话

**存储形态是推导出来的,不是选出来的。** 四个问题定一种介质:谁写 · 增长有没有界 · 归谁 · 谁读。

## 1. 三层:介质 / 派生物 / 备份通道(本章最先要分开的一件事)

"存储"这个词今天把三种东西混在一起,这是存储面全部混乱的来源:

| 层 | 是什么 | 判据 | 例 |
|---|---|---|---|
| **介质** | 真相住哪 | **丢了就没了** | `oc.db` · git 声明 · Memory 空间 |
| **派生物** | 从介质算出来的 | **可重建** | `*/.gen/` · FTS5 索引 · `inventory.json` · `index.yaml` · `coverage.json` |
| **备份通道** | 把介质搬去别处 | **只出不进** | `oc-brain-bus` · `oc-notebook-bus` · 导出 YAML/JSONL |

三条可机检的规则直接从这个分层落下来:

1. **派生物必须有 `--check`,且不进备份。** 进了备份 = 备份里有两份同一事实,恢复时不知道信哪份。
2. **备份通道只出不进。** 任何逻辑读备份格式即 bug —— 那等于拿一份可能落后的副本当基准。
3. **介质必须进备份。** 不在备份白名单里的介质 = 一次磁盘故障就永久丢失。

> ✅ 三条曾各有一处现役违反(它们不是零散 bug,是缺这个分层的同一后果),已随 storage-convergence
> M0–M4 修完:备份格式当基准的陈旧检测已退役(§5 I-3)、`record` 补上 owner 列(§5 I-2)、
> `oc-work-bus` 整仓退役(§6.1)。派生物今天集中在 `.gen/`(根)· `context/.gen/` ·
> `project/.gen/` · `workitem/.gen/` · `team/.gen/`,各自带 `--check` 由模块闸守。

## 2. 四问定介质

| | 谁写 | 增长 | 归属 | 谁读 | → 介质 | 为什么是它 |
|---|---|---|---|---|---|---|
| **声明** | 人 | 有界(人的手速) | 无 owner | 人 review + 编译器 | **git 文本** | 需要 diff / blame / review / revert —— 这些就是 git 的性质 |
| **运行态** | 机器 | **无界** | **恒有 owner** | 机器查询 | **DB** | 需要事务 / OCC / 索引查询 |
| **正文** | 人 + agent | 无界 | 有 owner | **agent 整篇读** | **markdown + 派生索引** | agent 读文件比读 API 便宜;人要能直接改 |
| **人的笔记** | 人 | 有界 | 是你的 | 人 | git 文本 + 编辑器 | 作者与读者同一个人 |
| **平台** | 系统 | 有界(用户数) | **在所有人之外** | 系统 | 独立文件 + 原子写 | 落进任何用户家 = 那个用户能改别人的账号 |
| **外部** | 上游 | — | — | — | 不碰 | 联邦引用不吞并 |

**判据不是技术偏好。** "要 review 所以用 YAML"是结论不是理由;理由是"人写的、有界的、无 owner 的东西天然适合 git"。

## 3. 六种介质

```
① git 声明      A 块 · 人写 · 无 owner · 有界
   goal/core  project/core  team/core  infra/core  context/core  workitem/core(契约)

② oc.db         B 块 · 机器写 · 恒有 owner · 无界 · 【有界结构】
   五张表(`brain-mcp/kernel/oc_store.py::SCHEMA_SQL`):
   workitem · record · work_lease · session · export_state
   ⚠️ squad / usage / ownership **不在**这五张表里,见下方"② 之外还没进来的"

③ Memory        tier1 + tier3 · 中心化 · 恒有 owner · 【无界正文】
   根 = `OC_MEMORY_ROOT` > `<HERMES_HOME>/memory` > 仓内兜底
   (`brain-mcp/domains/memory/memory_space.py::root()`)
   <root>/<project>/                项目长期(tier3)
   <root>/<project>/<wi>-<slug>/    单期 Context(tier1)
   引擎 Basic Memory(只被 brain-mcp 消费)· 详见 memory-plane.md

④ Notebook      人的学习笔记 · SilverBullet · 独立 repo · 不与 ③ 合并

⑤ 平台          _platform/users.json · _platform/ownership.json
                在所有用户家之外 · 原子写(`brain-mcp/domains/identity/ownership.py`)

⑥ 外部 authority(不碰,只读导出补备份)
   Hermes kanban.db · Hermes cron/jobs.json · Gateway(无存储)
```

每一格的一句话判据:

| 介质 | 一句话 |
|---|---|
| ① git | 人写的、要 review 的、无 owner 的 |
| ② oc.db | 机器写的、**要出现在 `WHERE`/`JOIN` 里**的 |
| ③ Memory | **要被整篇读进上下文**的 |
| ④ Notebook | 人写给人的 |
| ⑤ 平台 | 跨用户的事实 |
| ⑥ 外部 | 不是我的 |

### ② 之外还没进来的三样(诚实清单)

设计上属于 ②(机器写 · 有 owner),实现上还在别处 —— 写在这里是为了别让读者以为 `oc.db` 已经收全:

| 什么 | 今天住哪 | 为什么还没进 |
|---|---|---|
| `squad`(项目开了哪些角色/能力) | `hermes-home/projects/<slug>/squad.yaml`(`domains/project/projects_registry.py::squad_path()`) | 它同时是 ADR 0039 的运行态**与**人可手改的开关,搬进 DB 会失去后者 |
| `usage` 事件流 | JSONL,`team/materialize/state/oc_usage.py::record()` | 遥测第一纪律是不阻塞主流程;M4c 只给信封加了**可选** `user` 键,没搬存储 |
| `ownership` 旁表 | `_platform/ownership.json`(⑤) | 它是**跨用户**事实,按定义住在所有人家之外,不属于任何一家的 `oc.db` |

## 4. ② 与 ③ 的边界:有界结构 vs 无界正文

这条最容易被写成"② 不存正文",而那太死板 —— `ask.verbatim`(人的原话)字面是正文,却**必须**留在 ②,因为
`ledger[].ref` 要逐条锚定它、校验要抓孤儿。

**准确的判据是有界 vs 无界,不是正文 vs 字段:**

| | ② oc.db | ③ Memory |
|---|---|---|
| 装 | **有界的、要被查询或被锚定的** | **无界的、按地址整篇取的** |
| 例 | `ask{verbatim, premises, not_this}` · `ledger[]` · status · 各种 ref · revision | spec · plan · acceptance · reports · 项目长期结论 |
| 取法 | SQL | 按 ref 取整篇 + byte budget |
| 判据 | 它会不会出现在 `WHERE` / `JOIN` 里 | 它会不会被**整篇**读进上下文 |

② **以元数据与结构化数据为主**;大篇幅文档去 ③。这是主次之分,不是绝对禁令。

## 5. 三条不变量

### I-1 · 一个逻辑对象恰好一处 authority,其余非「派生」即「引用」

```
派生 = 可从 authority 完全重建(导出 / 索引 / .gen)  → 必须有 --check,不进备份
引用 = authority 在别处,本处只存 ref                → 不带内容
```

**不允许第三类:「authority 的一部分住在别处」。** 今天 WorkItem 违反它 —— manifest 在 `oc.db`、
正文的人写块在手侧、artifact-index 在项目 repo,三处都带不可重建的内容。修法见
[`memory-plane.md`](memory-plane.md):把 Context 单元收进 ③ 并让它成为自己的 authority,
WorkItem 只持 ref。

### I-2 · 隔离在数据面,且必须是结构性的

不靠"每个查询记得带 owner"。**custody 层永不发裸连接**,只发 `Store(principal)` —— 它的每个方法
都已经带上归属条件。忘不了,因为没有能忘的地方。

这是把 [`tenancy.md`](tenancy.md) 那句"承重墙是数据面"从**纪律**变成**类型**。

**已修**(storage-convergence M4 / ADR 0098):`record` 曾是唯一没有 `owner` 列的运行期表,
而 `records_api` 又零归属闸、快照也不裁 —— 四层都没有,于是任何已认证用户 `record_list`
就能拿到全部用户的回执(含 `actor: principal://<别人>` 与别人 WorkItem 的 id)。
今天四张运行期表 `workitem` / `record` / `session` 都带 `owner` 列
(`brain-mcp/kernel/oc_store.py::SCHEMA_SQL`),`work_lease` 靠 `(board, card_id)` 主键
经板归属间接判。

⚠️ `owner` 默认值是 `''` = **未归属**,不是"属于创始人" —— 同 `ownership.owner_of` 纪律。
存量行升级后一律是 `''`,`records_tools.list_(principal=…)` 对它们的处置是这条纪律的落点。

### I-3 · authority ≠ 存储形态;且没有任何逻辑读备份

ADR 0097 已经证明两者可分离:WorkItem 的 authority 一个字没变,存储从 YAML 换成 SQLite,
YAML 降级为**写时导出的备份格式**。

推论:**导出只出不进。** 曾经的一处违反已修:`context/workitem/materialize/create-context.py`
的跨机陈旧检测读的是 `<home>/projects/*/workitems/<id>.yaml` —— 那是备份格式,用它当正确性
基准会在导出脏窗口里静默判错。M3 随「索引 · 陈旧」两道检查一并退役,只留下第 3 道漂移检查。

## 6. 字段归属(M0–M4 已落地)

> 本节写**东西现在在哪、从哪搬来的**;搬的过程在实施计划。

### 6.1 已删(位置不再是状态)

③ 中心化之后,ADR 0096 那条"ref 是身份、位置是状态"里的**位置变成了常量**,于是整套跨机机制
失去存在理由,已随 M3 删除:

| 删了什么 | 原来在哪 | 现状 |
|---|---|---|
| `context.locations[]` · `context.shared_at` · `context.shared_revision` · `context.origin_hand_ref` | `workitem/core/workitem.schema.json` | 已删净 |
| `sharing_required()` · `staleness()` | `brain-mcp/domains/work/workitem_service.py` | 已删,原址留一行退役说明 |
| **`oc-work-bus` 整个 git 仓** | [`repo-topology.md`](repo-topology.md) | 已退役,仅 ADR 里留作决策史 |
| 跨机陈旧检测 / `index.yaml` / `.gitignore` 三件套 | `context/workitem/materialize/create-context.py` | 三道检查剩一道(漂移) |

**顺带解掉一处错名**:`execution_policy` 今天同时编码"谁能做"(路由)与"要不要推总线"(分发),
`sharing_required()` 直接读它 —— 给一件活多加一只备选手会静默把"一个字节都不出本地"翻成"必须推总线"。
删掉分发那半,`execution_policy` 回到只管路由。

### 6.2 已迁

| 原来在 | 现在在 | 备注 |
|---|---|---|
| `~/.oc/work/<user>/<proj>/<wi>-<slug>/` | **③ 中心** | 位置反转;手侧只留可丢弃 cache |
| `hermes-home/projects/<slug>/memory.md` | ③ tier3 | |
| `hermes-home/projects/<slug>/{docs,notes,resources}/` | ③ | |
| `hermes-home/resources/` | ③ 全局空间 | `memory_space.global_dir()` |
| `hermes-home/memories/global-notes.md` | ③ 全局空间 | |
| `artifact-index.yaml`(项目 repo) | ③ 单期目录内 | `artifact_index_ref` 已从 `repo://` 改 `work://`(`workitem/core/workitem.schema.json`) |

**未迁,且判断是对的**(原计划要搬进 ②,实施时推翻):

| 什么 | 留在哪 | 推翻理由 |
|---|---|---|
| `squad.yaml` | 原地 | 它同时是运行态与人手改的开关 |
| `hermes-usage-state.json` | JSONL 原地 | 遥测不阻塞主流程;M4c 只加了可选 `user` 键 |
| `hermes-home/memories/.reflux/pending.md` | 原地 | `domains/memory/reflux.py::_pending_path()`,git-backed 的周报累加器,不是需要事务的队列 |

### 6.3 不迁(联邦引用不吞并)

| 什么 | 为什么 |
|---|---|
| `hermes-home/memories/{MEMORY.md, USER.md}` | **Hermes 原生注入面,是它的不是 OC 的**。ADR 0021 红线:USER.md 谁都不碰 |
| Hermes `kanban.db` · `cron/jobs.json` | 上游 authority;只加只读导出补备份缺口 |
| `hermes-home/profiles/<role>/` | 物化产物 = 派生物,可从 roster 重建 |
| `notebook/` | ④,人的笔记,与 ③ 分开(判据见 `memory-plane.md` §9) |

### 6.4 死字段归位

③ 建立之后,原先零承重的声明字段重新承重:

| 字段 | 原来 | 现在 |
|---|---|---|
| `project.members` | **5 个项目 0 个写**,`project_upsert` 连参数都没有 | ✅ **已承重** = ③ 的可见性判据。唯一判据源是 `projects_registry.members_of()`,由 `app/wiring.py` 同时注入 `memory_center` 与 `workitem_dispatch` —— **刻意不另写第二份**,否则会出现"手读得到但座舱看不见"这类最难查的不一致 |
| `project.exposure` | 承重塌成"description 能不能出境"(`kernel/boundary/egress.py`) | ③ 正文能否出私域(恢复 ADR 0066 原职责) |
| `project.category` | 与 `area` 字面撞名、语义重叠 | **建议废**(未动) |
| `infra hands.capacity.max_active` | 零消费者 | 未动 |
| `infra machines.trust_zone` | 零消费者 | 未动 |

> `members` 需要人**手写一次**才生效 —— 迁移不会凭空造出成员名单,空 members 在
> `memory_center` 里按 fail-closed 处理(看不见 · 不存在 · 语法不合三者同貌 `MemoryNotFound`)。

## 7. 关键不变量 / 边界

- **介质 / 派生物 / 备份通道是三层**,不是一个词。派生物有 `--check` 且不进备份;备份只出不进;介质必进备份。
- **四问定介质**:谁写 · 增长有没有界 · 归谁 · 谁读。不由技术偏好选。
- **② 与 ③ 的界是有界 vs 无界**,不是正文 vs 字段。② 以元数据与结构化数据为主。
- **I-1 一处 authority**,其余非派生即引用;不允许「authority 的一部分住在别处」。
- **I-2 隔离结构性** —— custody 层永不发裸连接,只发已按 principal 收窄的句柄。
- **I-3 authority ≠ 存储形态**,且**没有任何逻辑读备份**。
- **owner 与 visibility 是两根轴**:owner 排他(谁能改)、visibility 可共享(谁能看)。运行期资源恒有唯一 owner;
  共享的只是可见性。
- **联邦引用不吞并** —— Hermes 的记忆、看板、cron 各归其主,OC 只引用。

## 8. 相邻章节

| 想知道 | 去哪 |
|---|---|
| ③ Memory 的完整设计 | [`memory-plane.md`](memory-plane.md) |
| ② 的 schema / 并发 / 导出机制 | [`runtime-storage-plane.md`](runtime-storage-plane.md)(落地后并入本章) |
| 归属与隔离的判据来源 | [`tenancy.md`](tenancy.md) |
| WorkItem / Card / Run 的执行语义 | [`workitem-execution.md`](workitem-execution.md) |
| 上下文生命周期、持久度四档 | [`context-plane.md`](context-plane.md) |
| 有几个 git 仓、各装什么 | [`repo-topology.md`](repo-topology.md) |

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。*
