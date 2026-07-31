---
doc: design
title: "Context 平面 — 上下文承载注册表 · 三条横切 · records/memory/runlog/artifact/semantic 五承载 · 声明与运行态分离"
status: current
summary: "Context 是横切面不是海拔:五域回答『工作怎么分配』,Context 回答『每一层的上下文用什么承载、按什么规矩流动』;carriers.yaml 是承载的出生控制与 context_read 合法 scheme 的单一真相源;context/ 只装声明,实例留项目、运行态留 brain-mcp"
canon: context
adrs: ["0081", "0080", "0061", "0057", "0049"]
last_reconciled: "2026-07-31"
---

# Context 平面(context-plane)

> **ADR 0081 当前边界:**持久 Context 的最小业务粒度是 Project × WorkItem；Role/Hand 间执行交接
> 复用 Hermes worker context。`artifact` carrier 已由 WorkItem Artifact Index 持有，Brain Task Store
> 不再是 ContextReader 的依赖。
>
> **本章 = OC 上下文体系的单一真相源。** 想知道「上下文有哪几种承载、各自住哪、谁能写、怎么被读」→ 读这里。
> 决策增量在 [ADR 0080](../adr/0080-context-plane-first-class-carriers-registry.md);
> 怎么落地在 [`../briefs/context-plane-spec-and-implementation-plan.md`](../briefs/context-plane-spec-and-implementation-plan.md);
> 概念海拔的真相源仍是 [`concept-hierarchy.md`](concept-hierarchy.md)(本章与它正交,不覆盖它)。
>
> **状态:one-creator 侧 C0-C6 已落。** 标准件住 `context/`;`context_read` 的 scheme 白名单
> 从 `carriers.yaml` 取;`context` 命名空间的 semantic card 与 `.gen` 契约已出。
> **尚未完成:oc-cockpit 侧消费**(契约类型 + 对象页「上下文」段),另起单子。进度见 brief §7。

## 0. 一句话

**OC 的第一性是上下文管理,但上下文这件事此前没有户口。** 本章把它立成一级模块 `context/`:
一张 `carriers.yaml` 承载注册表 + 照抄五域的目录形状 + 严格的三层分离。
**Context 是横切面(plane),不是海拔(altitude)** —— 它与五域正交,五域的每个对象都在产生和消费上下文。

## 1. 定位:横切面不是第六域

这条是本章最承重的一句,写在最前面防止后来者误读。

```
使命 → 领域 Area → 目标 Goal → 项目 Project → WorkItem → 能力(团队 × 基建)     ← 五海拔(concept-hierarchy)
   ┊         ┊            ┊              ┊            ┊
   └─────────┴────────────┴──────────────┴────────────┴──▶  Context 平面(本章)
                                                              每一格都在产生/消费上下文
```

| | 五域(海拔) | Context(横切面) |
|---|---|---|
| 回答 | 工作怎么分配 | 每一层的上下文用什么承载、按什么规矩流动 |
| 对象 | Area/Goal/Project/WorkItem/Team/Infra | records / memory / runlog / artifact / semantic |
| 真相 | **持有**工作真相 | **不持真相,指回老家** |
| 关系 | 层层向下分配 | 与全部海拔正交 |

**两条硬边界(违反即回到本节重读)**:

1. **不新增第六域。** [`task-plane.md`](task-plane.md) §1.2 已明文:*「Records 是发生过什么的证据索引;
   Memory 是影响未来编译的精选沉淀。它们横切所有五域,不是与 Goal/Task 平级的工作分配对象。」*
   本章与那句一致,不是推翻它,是给「横切」这件事一个模块。
2. **不新增 Cockpit 第六频道。** 消费面是**各对象页里的一段**(与 evidence 同级),
   不是一个 tab。把正交的横切塞进海拔式导航,IA 必烂。

### 1.1 三条横切(这是 concept-hierarchy 两横切的补全)

[`concept-hierarchy.md`](concept-hierarchy.md) §2 画了消息(向上)与记忆(向下)两条。工作面实际是缺的第三条:

| 横切 | 方向 `direction` | 给谁 | 时间尺度 | 典型承载 |
|---|---|---|---|---|
| 消息 | `upward` | 人,**现在** | 瞬时 | (投影,不入注册表,见 §2.3) |
| 记忆 | `downward` | **未来**的编译 | 累积 | `memory` · `runlog` |
| **工作面/交接** | `sideways` | **同期**的其他手/角色 | 一次改变的存续期 | `records` · `artifact` |
| 自描述 | `inward` | 系统对自己的解释 | 随系统演化 | `semantic` |

> ADR 0061 把工作面认作「records 标准的第二个平面」,是把一个**上下文架构问题**降格成了
> **文档治理问题** —— 这就是它机器全绿却零住户的结构性原因。本章把它正位。

### 1.2 与 `idp-standards-layer.md` 的边界(两个 canon,别读串)

上下文这件事横跨两章。**不是一章该吞掉另一章 —— 它们回答的是不同的问题:**

| 你想知道 | 读哪一章 | canon |
|---|---|---|
| 上下文有**哪几种承载**、各自住哪、谁能写、`context_read` 认哪些 scheme、方向是什么 | **本章** | `context` |
| 标准件怎么被**声明→install→进项目**、装 vs 跑边界、paved-road 范式、vendor vs reference-by-version | [`idp-standards-layer.md`](idp-standards-layer.md) | `doc-standard` |
| **records 承载内部**:六知识文种 + 三工作文种、canon 仲裁、生命周期状态机、积分边收割、genres 出生控制、三层切与 roster 绑定 | [`idp-standards-layer.md`](idp-standards-layer.md) §3 / §10 / §11 | `doc-standard` |

**为什么 records 的文种机制刻意留在那一章、没搬过来**:那些 `§3/§10/§11` 的章节号被 schema
描述、6 个 write-* skill、以及若干 **append-only 的 ADR 正文**引用着 —— 搬 = 成批锚点失效,
而 ADR 那部分**改不了**(append-only 优先于整洁)。故取:**物理不动,逻辑归属由本章 §4 声明。**

> **冲突时谁赢**:凡涉及「承载体系/方向/注册表/读门」以**本章**为准;
> 凡涉及「records 文种规则/生命周期/分发机制」以 `idp-standards-layer.md` 为准。
> 两章都不得声称拥有对方的那一半。

## 2. 承载注册表 `core/carriers.yaml`

**承载(carrier)= 一种上下文的物理住法。** 注册表是它们的出生控制,也是
`context_read` 合法 scheme 的单一真相源。形制与纪律照抄已被验证有效的
[`genres.yaml`](../../context/core/genres.yaml)(ADR 0061 ④)。

### 2.1 字段

| 字段 | 含义 |
|---|---|
| `carrier` | 稳定 id;`context_read` 与 semantic card 都按它引用 |
| `direction` | `upward` / `downward` / `sideways` / `inward`(§1.1);新增承载先问方向 |
| `substrate` | 物理介质:`git` / `task-store` / `brain-runtime` / `external` |
| `scope` | 作用域:`global` / `project` / `workitem` / `task` 的组合；`task` 仅兼容冻结旧面至 W6 |
| `authority` | 真相住哪(**承载本身不持真相,只声明指回哪** ) |
| `read_scheme` | `context_read` 认的 URI scheme;`null` = 尚不可读 |
| `lifecycle` | 生命周期模型 slug(指向本章或 records 标准的对应节) |
| `owner_model` | 写权模型:`single-writer` / `promote-gate` / `system-generated` / `immutable-after-terminal` |
| `status` | `implemented` / `planned`;**planned 是一等状态**,让「已声明未实现」进机检 |
| `genres_ref` | 可选:该承载内部还有文种时,指向其文种子注册表 |
| `note` | 一句话人读说明 |

### 2.2 当前五条承载

| carrier | direction | substrate | scope | read_scheme | status | 说明 |
|---|---|---|---|---|---|---|
| `records` | sideways | git | project | `repo://` | implemented | 知识面 6 文种 + 工作面 4 文种;经 `genres_ref` 指 genres.yaml |
| `memory` | downward | git | global · project | `memory://` | implemented | 有界精选,每轮注入系统提示;上浮门 |
| `runlog` | downward | git | project | `runlog://` | **planned** | 对话/运行细节全收;**机制待建**,名字先在 |
| `artifact` | sideways | git · external | workitem | `artifact://` | implemented | Index 只存正式产物 refs；接受后不可变 |
| `semantic` | inward | git | global | `null` | implemented | Semantic Catalog 卡;当前无读 scheme(缺口) |

### 2.3 为什么「消息」不在注册表里(刻意的边界)

消息是**给人现在看的向上投影**,真相在别处,且 [`concept-hierarchy.md`](concept-hierarchy.md) §2 已经拥有它。
把它登记进 carriers 会造成两个 authority 争夺同一概念,并稀释注册表的用途
(注册表要回答的是「`context_read` 该认哪些 scheme」)。**方向轴上它在,注册表里它不在。**

## 3. 目录形状与三层分离

### 3.1 形状(照抄五域,零发明)

```
context/
├── core/                     声明层(人写、可 review、单向下行)
│   ├── carriers.yaml         ★ 承载注册表(本章 §2)
│   ├── carriers.schema.json
│   ├── genres.yaml           records carrier 的文种子注册表(ADR 0061 ④,零改动)
│   ├── genres.schema.json
│   └── *.schema.json         work-doc / adr / design-doc / product-doc / research-doc / ops-doc
├── materialize/              分发面(原 IDP「装」的那一半)
│   ├── templates/{knowledge,work}/
│   ├── install/
│   └── ci/
├── .gen/                     契约快照(给 oc-cockpit 消费,不手编类型)
├── context-ops/              验收运维(validator / 索引生成 / selftest)
├── reference/                上游 miner(照抄 team/reference 先例)
├── api.py                    ★ 唯一读门(照抄 goal/api.py · infra/api.py)
└── README.md
```

### 3.2 三层分离(ADR 0069,本章的承重纪律)

| 层 | 内容 | 住哪 |
|---|---|---|
| **声明** 人写、as-code、单向下行 | carriers / genres / schema / 模板 / CI 模板 / validator | `context/` |
| **运行态** 机器写、实时 | `context_reader.py` · WorkItem Store · Hermes Card/Run | `brain-mcp/` + `hermes-home/` |
| **物化/实例** 每项目一份、可弃、可重建 | 各项目 `docs/{design,adr,work,product,research}/` · `hermes-home/memories/` | **原地不动** |

> **`context/` 里一份实例文档都没有。** 同 `project/core/<slug>.yaml` 不装项目代码、
> `team/core/roster.yaml` 不装 agent 记忆 —— 一级模块装的是「该长什么样」,不是「长成了什么」。

### 3.3 「装 vs 跑」边界保留

ADR 0049 §1 的承重刀不变:标准件**被安装**(钉版本、可 vendored、每项目一份快照),
脑**在运行**(单实例、常驻、跨项目)。`idp-standards/` 伞目录退役后,
这条边界由 `context/materialize/install/` 继续承担 —— 与 `team/materialize/install/` 完全同形。
**IDP ⊊ one-creator 这条结论不变**,只是它的家从伞目录挪进了各自的功能域。

## 4. records 承载(两面一协议)

records 是当前唯一有子文种体系的承载。它的机制细节**不在本章重复** ——
知识面六文种 + 工作面三文种(spec/plan/report)、生命周期、canon 仲裁、积分边收割、单写者、genres 出生控制、
三层切与三档 roster 绑定,全部沿用 [`idp-standards-layer.md`](idp-standards-layer.md) §3/§10/§11,
**规则零改动**(ADR 0080 硬边界)。

本章只补一句它在 Context 里的身份:

> **records = `sideways` 方向、`git` 介质、`project` 作用域的承载。**
> ADR 0049 D1 的正名继续有效;`records` 从「一个文档治理标准」变成「Context 的一个承载」,
> 名字不变,海拔变了。

## 5. 读门:声明侧与运行侧

| | 声明侧 | 运行侧 |
|---|---|---|
| 谁 | `context/api.py` | `brain-mcp/native/context/context_reader.py` |
| 答什么 | 有哪些承载、认哪些 scheme、各自什么生命周期 | 给我这几个 ref 的正文,按 audience 裁 |
| 对外 | 被 brain-mcp / validator / 生成器 import | MCP 工具 `context_read` |

**运行侧的 scheme 白名单从声明侧取**(已落):`context_reader.registry_schemes()` →
`_repo.context_api().read_schemes()`。新增承载 = 改数据 + 写一个 handler,**不是在 reader 里加 `elif`**。

**两道门、一个外观(fail-closed)**:注册表未声明的 scheme · 声明了但 reader 未实现的
(如 `status: planned` 的承载)· 调用方看不见的对象 —— 三者返回**同一个** `not_found`,
不泄漏存在性(ADR 0078,不变)。

> ⚠️ **注册表本身取不到 ≠ 对象不存在**:那是部署故障,招 `ContextReadError` 响亮报错,
> **不得退化成“全都 not_found”** —— 那会把一个壞掉的部署伪装成“什么都没有”。

### 5.1 `repo://` 是一等 ref(C5 新增)

`repo://<project-slug>/<path>` 以前**只能在 Artifact part 里**被解析;现在它是顶层 ref,
走的是**同一个解析器**(因而同一套项目可见性与路径穿越防护)。
意义:records 承载(含工作面文档)**不必先包成 Artifact 才能被读**。

## 6. 对外投影:semantic card 与生成契约

上下文体系必须能**被系统自己讲出来**,否则 Bot 面对“上下文是怎么管的”只能编。

| 件 | 落点 | 说明 |
|---|---|---|
| Semantic Card | `brain-mcp/projection/semantic/cards/context/` | `concept.context.{context-plane,carrier,records}`;新增 `context` 为第 9 个 domain |
| 生成契约 | `context/.gen/context-protocol.v1.json` | 给 oc-cockpit 消费,**不手编类型**;带 `contractSha256`,`--check` 守漂 |
| 生成器 | `context/materialize/compile/gen-contracts.py` | 形制照抄 `task/materialize/compile/gen-contracts.py` |

**契约是构造式白名单**:只出 `carrier/title/direction/substrate/scope/lifecycle/owner_model/status/read_scheme`。
`authority`(实例真相的内部落点)· `genres_ref`(内部指针)· `note`(可带内部文档引用)**刻意不出**,
且有红防线断言守着(已反证非空跑)。

> ⚠️ **跨仓顺序**:`context` 这个 domain 在 oc-cockpit 的 `contract/semantic.ts` 里还没登记。
> 它在 Cockpit **只是 TS 类型、无运行时校验**,所以 core 先行不会炸线上;但类型不补就是 rot。
> 部署顺序恒为 **core 先、Cockpit 后**。

## 7. 与五域的关系(只有一个方向)

```text
Area → Goal → Project → WorkItem → Artifact / Record / Memory candidate
                            ├─ Team:assigned/coordinated by Agent
                            └─ Infra:Attempt runs on Hand
        ┊
        └── 任一格 ──引用──▶ Context carrier(单向;carrier 不回写五域)
```

与 task-plane §1.1「没有反向 `tasks[]`」同理:**carrier 不保存反向的宿主列表**。
「这个 WorkItem 有哪些上下文」是 Brain MCP 查询时按 scope join 的派生 read-model,不是源字段。

## 关键不变量 / 边界

- **Context 是横切面不是海拔**;不新增第六域,不新增 Cockpit 频道。
- **carriers.yaml 是 `context_read` 合法 scheme 的唯一真相源**;新增承载先注册(出生控制),
  `status: planned` 是一等状态而非缺陷。
- **`context/` 只装声明**;实例留项目、运行态留 brain-mcp(ADR 0069 三层分离)。
- **carrier 不持真相,只声明指回哪**;不回写五域。
- **records 规则零改动**;ADR 0049 D1 与 0057/0061 的全部机制继续有效。
- **项目侧 runtime 路径与文件名不改名**(沿用 0049 D1 纪律),迁移只动中央源。
- **CI 只守形**(ADR 0049 D4):carriers 校验同样只查字段与唯一性,不判内容对错。

---
*维护:Context 平面有新取舍就**就地更新本章 + 刷 `last_reconciled`**;迁移进度在 brief §7 就地勾。*
