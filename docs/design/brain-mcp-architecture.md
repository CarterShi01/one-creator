---
doc: design
title: "brain-mcp 架构 — 域优先 · 用例编排 · 共享内核 · 组装根"
status: draft
summary: "brain-mcp 从按机制分层改为按域分解:14 个域各自持有它的不变量与端口(store 或 adapter 二选一),跨域写逻辑上提到 usecases 层(次序与补偿),横切件降为 kernel(永不反向依赖,靠端口注入拿域数据),聚合与注册留在 app;四条结构不变量可机检 + kernel 两条准入纪律防它变成新的 native/"
canon: brain-mcp-architecture
adrs: ["0098", "0097", "0091", "0081", "0062", "0034", "0033", "0011", "0009"]
last_reconciled: "2026-08-08"
---

# brain-mcp 架构

> **本章 = brain-mcp 模块骨架的单一真相源(终态)。**
> 落地后**吸收** [`brain-mcp-layout.md`](brain-mcp-layout.md)(那一篇讲的是改造前的八桶)。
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
仓库顶层:  goal/  project/  team/  infra/  workitem/  context/    ← 全是域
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
| ④ | 通往同一个外部 authority 有两道门 | `native/hermes_native.py` 与 `native/kanban/plan_tools.py` 都 import `hermes_cli` |

### 1.4 `federation/` 这个中间方案也错

早期草案把外部适配收进一个顶层 `federation/` 桶。但 Hermes kanban 的反腐层**只被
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
  <d>_surface.py   MCP 工具面
  <d>_view.py      人面投影
```

**任何一个域用同一把钥匙打开。** 且 `_store` 与 `_adapter` **互斥** ——
一个域是不是 authority,**看它有哪个文件就知道**,不必读文档。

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
| **B** 运行期 | `work` | 管工作 | **brain-mcp**(`oc.db`) | **store** |
| | `context` | 锚意图 + 定标准 | manifest 半 + Memory 空间半 | **store** + adapter |
| | `execution` | 跑执行 | Hermes kanban | adapter |
| | `schedule` | cron | Hermes `cron.jobs` | adapter **+ store**(归属旁表) |
| | `agent` | 直驱执行 | Hermes Gateway | adapter ⚠️ **无 store** |
| **C** 沉淀 | `memory` | 沉淀(先验) | **brain-mcp**(Memory 空间) | **store** + adapter(索引 port) |
| | `record` | 沉淀(证据) | **brain-mcp**(`oc.db`) | **store** |
| | `notebook` | 沉淀(人的笔记) | 独立 repo | adapter |
| | `usage` | 沉淀(给机器编译) | 文件账本 | adapter |
| **D** 边界 | `identity` | 认边界 | **brain-mcp**(平台层) | **store** |

**14 个域不是膨胀**:今天 `native/` 有 12 个子目录、`projection/adapters/` 有 13 个 ——
这一版只是让**同一套词在每一层都一致**。

`agent` 那行的「无 store」把此前查出的**飞地**变成结构上可见:
它是唯一一个既无自持真相、又无归属记录的域。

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

跨域引用只经 ref(`workitem://` `kanban://` `work://`)。
这让「联邦引用不吞并」从纪律变成结构:`work/` 里出现 `import execution_adapter`
= 结构违规,可机检。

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

**11 个,数得清。** 每个用例一个文件 ——「这个动作到底做了哪几步」有唯一答案。

### 5.4 为什么不用事件总线

域间事件解耦是标准选项之一,这里**明确不用**:14 个域不足以摊平一个事件总线的成本,
而事件会让「这个动作做了哪几步」失去唯一答案。这个系统已经吃过「机制散在多处」的亏。
**用例的显式次序在这里优于事件的隐式次序**,也与 glue-only 总纲一致。

## 6. kernel:横切基座,以及它最大的风险

### 6.1 装什么

```
kernel/
  boundary/   principal(contextvars) · admission · scope · egress · ingress · audit
  db.py       oc.db 唯一 connect —— ★ 永不发裸连接,只发 Store(principal)
  refs.py     ref 语法:五处登记的真相源
  errors.py   not_found 同貌 · Rejected 分档
```

### 6.2 依赖倒置:kernel 需要域数据时怎么办

`scope.check(board, principal)` 要同时知道 board→WorkItem→owner(`work` 域)与
project→members(`project` 域)。若直接 import,kernel 就反向依赖了域。

**解法是端口注入**:kernel 声明它需要什么,`app/wiring.py` 在装配期供给。

```python
# kernel/boundary/scope.py —— 只有规则,不认识任何域
_RESOLVERS = {}
def register(kind, fn): ...
def check(board, principal): ...        # 规则在这;数据从注入的 resolver 来

# app/wiring.py —— 唯一知道"谁实现谁"的地方(Composition Root)
scope.register("board_owner",      work.owner_of_board)
scope.register("project_members",  project.members_of)
```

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
app/
  server.py     瘦装配器:按清单注册 domains/*/*_surface
  wiring.py     ★ Composition Root —— 唯一知道"谁实现谁"的地方
  surface.py    工具清单 —— **从 domains 生成,不手写**
  snapshot.py   21 源聚合(读跨域 = 组合,不是用例)
  semantic/     语义卡编译器 + cards/<domain>/
  http/         cockpit_routes · admission_routes · bundle_routes
```

## 8. 四条结构不变量(可机检)

这是本章相对任何一版草案最大的增量 —— **不是多一层,是多四条能红的规则**:

| # | 规则 | 怎么检 | 违反了意味着 |
|---|---|---|---|
| 1 | `kernel/` 不出现 `domains`/`usecases` 的 import | 静态扫描 | 横切件被域污染,kernel 开始长大 |
| 2 | `domains/A` 不出现 `domains/B` 的 import | 静态扫描 | 联邦引用被吞并,迟早出现环 |
| 3 | 每个域**要么有 `_store` 要么有 `_adapter`**,不可两者皆无 | 目录断言 | 有个域既不持真相也不适配 = 它不是域 |
| 4 | 每个碰 ≥2 个域的**写**动作,必须在 `usecases/` 有一个文件 | 工具面 × 用例清单比对 | 有人图省事在 `<d>_surface` 里直接调别的域 |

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
- **存量文件不改名**(`_paths.py` 扁平导入的代价与红利);新建文件带域前缀。
- **四条结构不变量必须是断言**,不能是注释。

## 11. 相邻章节

| 想知道 | 去哪 |
|---|---|
| authority 边界、工具语义、写路径 | [`control-plane.md`](control-plane.md) |
| 六种存储介质、三条存储不变量 | [`storage-plane.md`](storage-plane.md) |
| Memory 空间的完整设计 | [`memory-plane.md`](memory-plane.md) |
| 归属与隔离的判据 | [`tenancy.md`](tenancy.md) |
| 改造前的八桶(落地后本章吸收它) | [`brain-mcp-layout.md`](brain-mcp-layout.md) |
| 怎么迁 | [`../briefs/brain-mcp-restructure-spec-and-plan.md`](../briefs/brain-mcp-restructure-spec-and-plan.md) |

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。*
