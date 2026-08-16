---
doc: design
title: "brain-mcp 架构 — 域优先 · 用例编排 · 共享内核 · 组装根"
status: current
summary: "brain-mcp 是按域组织的控制中心:domain 拥有业务不变量,usecase 编排跨域次序,kernel 提供身份/出境/Storage 端口,app 是组装根;Backlog + oc.db 是执行面,Hermes 只保留 Gateway/cron/Provider 适配。"
canon: brain-mcp-architecture
adrs: ["0113", "0112", "0110", "0100", "0099", "0098", "0097", "0091", "0081", "0062", "0034", "0033", "0011", "0009"]
last_reconciled: "2026-08-11"
---

# brain-mcp 架构

> **本章 = brain-mcp 模块骨架的单一真相源(终态)。**
> 本章已吸收并取代改造前的八桶布局说明。
> authority 边界与工具语义仍见 [`control-plane.md`](control-plane.md);
> 存储介质见 [`storage-plane.md`](storage-plane.md);迁移路径见
> [`../briefs/brain-mcp-restructure-spec-and-plan.md`](../briefs/brain-mcp-restructure-spec-and-plan.md)。

## 0. 一句话

**改一件事,动一个目录。** 顶层按**域**分解(对齐概念表,镜像仓库顶层),
横切件降为 `kernel/`,跨域写逻辑上提到 `usecases/`,聚合与注册留在 `app/`。

## 1. 为什么改:轴选错了

### 1.1 症状

问"`project` 在哪",今天答案是**五处**:`registry/project.py` · `registry/projects_registry.py` ·
`intent/control/declare_api.py` · `projection/adapters/projects.py` · `native/team` 里的引用。
**改"项目怎么工作"要动五个目录。**

### 1.2 根因

```
仓库顶层:  goal/  project/  team/  infra/  workitem/  memory/ …   ← 按 owner 分域
brain-mcp: gate/  registry/  native/  intent/  projection/  serve/ ← 全是机制
```

**brain-mcp 是全仓唯一一个不按域组织的模块。** 而顶层概念表本身就是域分解 ——
架构若看不见那些行,它就没有反映模型。

### 1.3 实测:轴断在四处

| # | 现象 | 数字 |
|---|---|---|
| ① | `native/` 是**自持**与**外部反腐层**焊在一起 | 自持 3890 行 / 外部 4206 行,几乎五五开 |
| ② | `intent/` 二级目录混了四种切法 | `serve/`(名义读,却含 `memory_doc_write`/`notebook_capture`)· `control/`(混着 4 个非 API 内部件)· `cockpit/`(按 **ADR 0091 已删掉的面**命名)· `consult/`(1 个文件) |
| ③ | 一个域散在三个桶 | `memory`:布局与业务在 `native/`、外部适配也在 `native/`、MCP 面在 `intent/serve/` |
| ④ | 历史上通往同一个外部 authority 有两道门 | 改造前 `native/hermes_native.py` 与 `native/kanban/plan_tools.py` 都 import `hermes_cli`;ADR 0112 后执行底座已改为 Backlog + `oc.db` |

### 1.4 `federation/` 这个中间方案也错

早期草案把外部适配收进一个顶层 `federation/` 桶。当时 Hermes kanban 的反腐层**只被
`execution` 用**、`bm_engine` **只被 `memory` 用** —— 收进一个"外部适配"桶等于
**按技术角色分组**,正是 ports & adapters 反对的。**端口属于用它的那个域。**

## 2. 三层 + 一层编排

```
app/         组装与聚合(零业务):server · wiring · surface 注册 · snapshot · http
   ▲
usecases/    ★ 跨域编排:次序 + 失败补偿
   ▲
domains/     ★ 承重层:每个域自带不变量与端口
   ▲
kernel/      横切基座:身份 · 出境 · DB 连接 · ref 语法   【永不反向依赖】
```

`offline/` 是第五个,**不在请求路径上**(cron / dispatcher 直调,不经 MCP),故不进这条链。

## 3. 域:统一的内部形状

```
domains/<d>/
  <d>_model.py     域内对象与不变量
  <d>_store.py     自持真相           ← 它是 authority 时才有
  <d>_adapter.py   外部 authority 反腐层 ← 它不是 authority 时才有
  <d>_tools.py     MCP 工具面
  <d>_api.py       域内公开面(给 app / usecases 用)
```

**任何一个域用同一把钥匙打开。** 且 `_store` 与 `_adapter` **互斥** ——
一个域是不是 authority,**看它有哪个文件就知道**,不必读文档。

> **落地时后缀没有整齐到这个程度,这是刻意的取舍。** 存量文件保持原名(见下方命名纪律),
> 所以实际看到的是 `workitem_store.py` / `hermes_native.py` / `bm_engine.py` /
> `memory_center.py` 这类名字。因此**不变量 3 按语义判而不是按后缀判**(§8)——
> 把闸绑在文件名上,就等于逼所有存量文件改名,那正是这次重构里唯一不划算的动作。
> 判据仍然成立,只是它读的是代码里的痕迹而不是文件名。

> ⚠️ **命名纪律**:`_paths.py` 把全部子目录扁平入 `sys.path`,代价是**文件名全局唯一**。
> 故**新建**文件一律带域前缀(`work_store.py` 而不是 `store.py`);
> **存量文件保持原名不改** —— 目录已经给出上下文,而改名会波及每一处 import,
> 是这次重构里唯一不划算的动作。

## 4. 域清单(对齐概念表)

| 块 | 域 | 概念表的行 | authority | store / adapter |
|---|---|---|---|---|
| **A** 声明期 | `goal` | 定方向 | `goal/core/*.yaml` | adapter |
| | `project` | 定方向 | `project/core/*.yaml` + 物化注册表 | adapter **+ store** |
| | `team` | 配班底 | `team/core/*.yaml` | adapter |
| | `infra` | 养系统 | `infra/core/*.yaml` + doctor | adapter |
| **B** 运行期 | `work` | 管工作 | **brain-mcp**(`oc.db`,由 Storage `work.runtime-db` 托管) | **store** |
| | `execution` | 跑执行 | Backlog markdown(Card/DAG) + `oc.db` lease/run event | **store + adapter**(Backlog CLI 写端口) |
| | `schedule` | cron | Hermes Provider `cron/jobs.json` | adapter **+ store**(归属旁表) |
| | `agent` | 直驱执行 | Hermes Gateway | adapter ⚠️ **无 store** |
| **C** 沉淀 | `memory` | 沉淀(先验) | **brain-mcp**(Storage `memory.global` / `project.memory`) | **store** + adapter(索引 port) |
| | `record` | 沉淀(证据) | **brain-mcp**(`oc.db`,由 Storage 托管) | **store** |
| | `notebook` | 沉淀(人的笔记) | 独立 repo | adapter |
| | `usage` | 沉淀(给机器编译) | Storage `ledger.usage` | adapter |
| **D** 边界 | `identity` | 认边界 | **brain-mcp**(平台层,由 Storage 托管) | **store** |

**13 个域不是膨胀**:改造前 `native/` 有 12 个子目录、`projection/adapters/` 有 13 个 ——
这一版只是让**同一套词在每一层都一致**。

> ⚠️ **`context` 没有独立域目录,这是有意的。** 公共协议位于 `domain/context.py`，具体
> ContextProtocol 归 Goal/Project/WorkItem 等宿主，正文与 mutation 归 Memory/Desk/Notebook/Project/
> WorkItem 等 owner；Brain application 只把它们编译成一次运行使用的 SessionEnvelope。不存在顶层
> Context authority，也不在 Brain 内重建一份 carrier catalog。

`agent` 那行的「无 store」把此前查出的**飞地**变成结构上可见:
它是唯一一个既无自持真相、又无归属记录的域。

`goal` / `infra` / `usage` 三个域今天目录近乎空(闸里的 `EMPTY_OK`),
它们的读面还在 `app/adapters/` —— 这是已知的、被闸显式豁免的缺口,不是违规。

## 5. usecases:跨域写逻辑的家

### 5.1 为什么必须有这一层

一个 `workitem_create` 真正碰**五个域**:

```
project(slug 解析 → 可见性 → board 名) · work(建 manifest)
· execution(建 root Card + 绑定) · context(建单元骨架) · record(落回执)
```

让 `work` 去 import 其余四个,`work` 就成 god-domain —— 这正是今天
`workitem_service.py` 1121 行且直接 import kanban 的成因。

### 5.2 三条规则(防它变成垃圾场)

**规则一 · 域拥有不变量,用例拥有次序。**

| | 域 | 用例 |
|---|---|---|
| 拥有 | `revision` OCC · 状态机 · owner 赋值 · ref 形状 | 步骤**顺序** · 第 N 步失败时前 N-1 步怎么办 |
| 判据 | **只用本域数据就能判** | **需要两个域的数据才能判** |
| 例 | "accepted 必须有 `artifact_index_ref`" | "accept 前 root Card 必须 done"(work × execution) |

这条防的是业界公认的头号失败模式 **Anemic Domain Model**(Fowler 2003):
逻辑全漂进应用服务,域退化成数据袋。标准解药就是这一条 ——
**把不变量推回域,应用层只编排、不拥有业务规则**。

**规则二 · 写跨域才要用例;读跨域是组合。**

```
写跨域(有次序、有补偿) → usecases/
读跨域(纯 join、无副作用) → app/(snapshot 就是这个)
```

不然会长出两百个用例。`snapshot` 碰 14 个域却**不是**用例 ——
它没有次序,失败只标 `ok:false`。

**规则三 · 用例只调域的公开面;域之间不互相 import。**

跨域引用只经 ref(`workitem://` `board://` `work://`)。`kanban://` 仅作兼容 scheme,
不表示 Hermes 仍是 authority。
这让「联邦引用不吞并」从纪律变成结构:`work/` 里出现 `import backlog_backend`
= 结构违规,可机检；跨域接线只在 composition root。

### 5.3 用例清单(可枚举 = 好信号)

| 用例 | 碰哪些域 | 补偿 |
|---|---|---|
| `open_work` | project · work · execution · context · record | root Card 建失败 → `binding_state: failed`,不留半截 |
| `plan_work` | work · team · execution | OCC 撞了白烧一轮 LLM,数据不坏 |
| `accept_work` | work · execution · context · record | 四道结构性前置全过才盖章 |
| `abandon_work` | work · execution · record | `archived` 是退场态,无 undo |
| `pull_next` | execution · work · project · identity | 异常时**一张不派** |
| `report_work` | execution · record · context | run-id 守卫,`stale` 不重试 |
| `respond_pending` | execution · agent | 热(回 live run)/ 冷(靠卡上下文)两条恢复路 |
| `deposit_learning` | memory · usage · team | draft 入队,不直写 `team/core` |
| `harvest_work` | context · memory · record | tier1→tier3 = 改字段 + 移目录 |
| `declare` | project · goal · team · infra | validator 红则**整文件回滚** |
| `onboard_user` | identity · project | 开户 + members |
| `compact_context` ★ | context · memory | **层内**精简;失败 = 白烧一轮,原文不动 |
| `promote_context` ★ | context · memory · record | **跨层**上浮;失败 = 上层没收到,下层仍在 |

**13 个,数得清。** 每个用例一个文件 ——「这个动作到底做了哪几步」有唯一答案。

★ 两条是 ADR 0100 把 `harvest` 拆开的结果:**精简(层内 compact)与上浮(跨层 promote)
失败模式不同,故必须分文件**,不能合成一个"收割"。清单是断言的一部分 ——
不变量 4 逐个比对这 13 个名字。

> `usecases/appliers.py` 不是用例,是 `declare` 用的写入器族,别把它算进清单。

### 5.4 为什么不用事件总线

域间事件解耦是标准选项之一,这里**明确不用**:14 个域不足以摊平一个事件总线的成本,
而事件会让「这个动作做了哪几步」失去唯一答案。这个系统已经吃过「机制散在多处」的亏。
**用例的显式次序在这里优于事件的隐式次序**,也与 glue-only 总纲一致。

## 6. kernel:横切基座,以及它最大的风险

### 6.1 装什么

```
kernel/
  boundary/              principal_ctx(contextvars) · admission · scope · egress · ingress ·
                         audit · tool_audit · persona · surface · viewer · resource_contract
  oc_store.py            oc.db 唯一 connect + SCHEMA_SQL —— ★ 不自己拼路径,经 Storage Catalog 寻址
  oc_export.py           写时导出 / 脏行清扫 / import 验收(ADR 0097)
  oc_filelock.py         跨进程互斥
  atomic_file.py         temp + rename 原子落盘
  home.py                <home> 解析(多家模式的唯一入口)
  ports.py               ★ 端口注入的载体(见 §6.2)
  mutation_contract.py   写动作契约(ADR 0099 收口)
  disclosure_catalog.py  能力名录(见 disclosure-plane.md)
```

**没有 `db.py` / `refs.py` / `errors.py` 这三个文件** —— 早期草案的命名,实际落成上表。
ref 语法的真相源不在 kernel。`domain/context.py` 只守通用逻辑 ref 形状;每种稳定 scheme 的
具体语法与解析归对应 owner Domain/MCP Resource。Brain 只消费发布后的 resource contract,
不再维护一张全局 scheme 登记表。

### 6.2 依赖倒置:kernel 需要域数据时怎么办

`scope.check(board, principal)` 要同时知道 board→WorkItem→owner(`work` 域)与
project→members(`project` 域)。若直接 import,kernel 就反向依赖了域。

**解法是端口注入**:kernel 声明它需要什么,`app/wiring.py` 在装配期供给。

**解法是端口注入**,载体是 `kernel/ports.py` 的 `PortSet`;唯一注入点是 `app/wiring.py`:

```python
# 域侧声明它需要什么(例:domains/memory/memory_center.py)
_PORTS = PortSet(project_members=lambda slug: [])
def register_project_members(fn): _PORTS.configure(project_members=fn)

# app/wiring.py —— 唯一知道"谁实现谁"的地方(Composition Root)
memory_center.register_project_members(projects_registry.members_of)
workitem_dispatch.register_project_members(projects_registry.members_of)
```

**默认值刻意是"什么都看不见"**(`lambda slug: []`)而不是"全都能看见":
装配漏了会表现成读不到,不会表现成越权 —— fail-closed。

kernel 仍然零 domain import,而那条规则只有**一处**实现 ——
改造前它有 **7 处实现,其中 3 处逐字节相同**。

### 6.3 ⚠️ kernel 的两条准入纪律(不设就会长成新的 `native/`)

按 Shared Kernel 的通行警告:**它必须小而精选;一旦变大,它本身就是耦合源**。
而这里它要吸收 `gate/`(2938 行)+ `tenancy/`(1523 行)≈ **4400 行** —— 按标准这是红旗。

| 纪律 | 判据 |
|---|---|
| **准入** | 只有 **≥3 个域**都需要的东西才进 kernel。只有 1–2 个域用 → 放进那个域,或做成端口注入 |
| **预算** | kernel 行数**不随域数增长**。域多了 kernel 变大 = 有东西放错了,CI 报警 |

还有一条社会性约束,来自 Shared Kernel 的原始定义(**不可单方面修改**),
在单人系统里翻译成:**改 kernel = 必须重新过一遍每个域**。

## 7. app:组装根,零业务

```
brain-mcp/
  server.py             瘦装配器(在 brain-mcp 根,不在 app/)
  _paths.py             扁平 sys.path —— 代价是文件名全局唯一(不变量 2d 守)
app/
  wiring.py             ★ Composition Root —— 唯一知道"谁实现谁"的地方
  snapshot.py           多源聚合(读跨域 = 组合,不是用例)
  *_api.py              declare · learn · recall · squad · users · work · cron · cockpit
  context_reader.py     ref → 正文(handler 表 = 五处登记之一)
  context_resources*.py 跨域组合的 Resources provider(不变量 2f 白名单内)
  *_resources_api.py    board · goal · project · team · notebook · context
  adapters/             14 个只读投影(cron / focus / health / infra / kanban / memory /
                        notebook / projects / records / resources / team / usage / workitems)
  semantic/             语义卡编译器 + cards/<domain>/ + dist/
  http/                 cockpit_routes · admission_routes · bundle_routes
  fixtures/             离线夹具
```

⚠️ **工具清单不是 `app/surface.py`** —— 那个文件不存在。面的闭集在
`kernel/boundary/surface.py` 与 `persona.py`,由各域的 `*_tools.py` 注册进来。

## 8. 结构不变量(可机检)

这是本章相对任何一版草案最大的增量 —— **不是多一层,是多一组能红的规则**。
唯一实现:`brain-mcp/tests/selftest_architecture.py`。

原设计的四条落地时**分裂成九条** —— 不是加需求,是"域之间不互相 import"这一条在实现时
发现要分方向管(横向 2、向上 2b/2c、命名 2d、深度 2e、归属 2f),合成一条就检不出来:

| # | 规则 | 违反了意味着 |
|---|---|---|
| **1** | `kernel/` 不 import `domains`/`usecases` | 横切件被域污染,kernel 开始长大 |
| **2** | `domains/A` 不 import `domains/B` | 联邦引用被吞并,迟早出现环 |
| **2b** | `domains` 不 import `app`/`usecases` | 域反向依赖组装层,域不再能独立测 |
| **2c** | `usecases` 不 import `app` | 写编排碰了组装层,用例不再可复用 |
| **2d** | 生产模块文件名**全局唯一** | `_paths.py` 扁平导入下会**静默遮蔽**,最难查的一类 bug |
| **2e** | `usecases` 不调 domain service 的**私有**方法(`service._x()`) | 绕过公开面 = 不变量被绕过 |
| **2f** | 单域 Resources provider 留在 `domains`,`app` 只放跨域组合 | provider 归属漂移(白名单只有 `board_resources.py` / `context_resources.py`) |
| **3** | 每个域**要么持真相要么适配外部** | 两者皆无 = 它不是域 |
| **4** | 13 个用例各有一个文件 | 有人图省事在 `*_tools.py` 里直接调别的域 |

**第 3 条按语义判,不按文件名判** —— 因为存量文件不改名(§3 命名纪律),
所以扫的是"域内有没有持久化写或外部 authority 调用"的痕迹
(`oc_store` / `INSERT INTO` / `atomic_file` / `memory_space` vs
`hermes_native` / `hermes_cli` / `subprocess.run` / `httpx` / …),
并对 `goal` / `infra` / `usage` 三个待建域显式豁免。

**`KNOWN_VIOLATIONS` 今天是空的,且必须保持为空** —— 原话:
「四条结构不变量已经是防线,**不是债务账本**」。往里加一条 = 把防线降级成待办清单。

第 4 条挡的是这一层最典型的腐化。

> **纪律必须是断言,不能是注释。** 本轮的实证:`verification-plane.md` §2 那条
> 「触发条件里写的是会影响我的文件」的纪律,**被写着它的那个 workflow 自己违反了** ——
> 因为它只写在注释里。写成断言的那些,一条都没漂。

## 9. 它在业界叫什么

几乎每一格都有教科书名字 —— 这个设计走在成熟路上,不是自创:

| 本章的 | 业界名字 |
|---|---|
| `usecases/` | **Use Cases**(Clean Architecture 第二环)= **Application Service**(DDD) |
| `domains/<d>/` | **Bounded Context** / Modular Monolith 的 **Module** |
| `kernel/` | **Shared Kernel**(DDD 战略模式) |
| `domains/*/_adapter` | **Anticorruption Layer** + **Port/Adapter**(Hexagonal) |
| `app/wiring.py` | **Composition Root** |
| 顶层按域切 | **Package by Feature** / **Screaming Architecture** |
| 一个用例一个文件 | **Transaction Script** 的轻量形态 |

**整体最准确的标签**:Modular Monolith(DDD bounded contexts)+ Application Service 层
+ Shared Kernel,在 Composition Root 装配。Clean Architecture 贡献 `usecases` 这个名字
与依赖方向;Hexagonal 贡献「端口属于域」。

**两处有意偏离标准:**

1. **适配器在域内,不在全局外环。** 严格 Clean Architecture 把适配器放在
   Interface Adapters 环;这里放域内,理由见 §1.4。
2. **不用重形态。** Clean Architecture 完整形态每个用例要
   Interactor + Boundary + RequestModel + ResponseModel 四个类;
   这里一个用例 = 一个模块 + 几个函数。总纲是 glue-only,重形态在这里是负收益。

## 10. 关键不变量 / 边界

- **顶层按域,不按机制** —— 改一件事动一个目录。
- **域的形状统一**:`_model` / `_store` 或 `_adapter` / `_surface` / `_view`;
  `_store` 与 `_adapter` **互斥**。
- **域拥有不变量,用例拥有次序** —— 防 Anemic Domain Model。
- **写跨域才要用例,读跨域是组合**。
- **域之间不互相 import**,跨域引用只经 ref。
- **kernel 永不反向依赖**;需要域数据时**端口注入**,注入点唯一(`app/wiring.py`)。
- **kernel 只收 ≥3 个域需要的东西**,且行数不随域数增长。
- **改 kernel = 重新过一遍每个域**。
- **存量文件不改名**(`_paths.py` 扁平导入的代价与红利);新建文件带域前缀,
  且**文件名全局唯一**是可机检的(不变量 2d)——扁平导入下重名会静默遮蔽。
- **九条结构不变量必须是断言**,不能是注释;`KNOWN_VIOLATIONS` 保持为空,
  它是防线不是债务账本。

## 11. 相邻章节

| 想知道 | 去哪 |
|---|---|
| authority 边界、工具语义、写路径 | [`control-plane.md`](control-plane.md) |
| 六种存储介质、三条存储不变量 | [`storage-plane.md`](storage-plane.md) |
| Memory 空间的完整设计 | [`memory-plane.md`](memory-plane.md) |
| 归属与隔离的判据 | [`tenancy.md`](tenancy.md) |
| brain-mcp 当前模块骨架 | 本章 |
| 怎么迁 | [`../briefs/brain-mcp-restructure-spec-and-plan.md`](../briefs/brain-mcp-restructure-spec-and-plan.md) |

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。*
