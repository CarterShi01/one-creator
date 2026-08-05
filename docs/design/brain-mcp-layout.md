---
doc: design
title: "brain-mcp/ 顶层目录设计 — 一根横轴八个桶 · 两个面两种分辨率 · 一个反腐层"
status: current
summary: "brain-mcp 是第一方 MCP 服务层的模块骨架:gate/intent/projection/native/serve/bridge/registry/tenancy 八个桶按『前门→意图→原生』一根横轴切;intent/ 给 agent、projection/ 给人是同一份真相的两种分辨率;native/hermes_native.py 是 kanban_db 的唯一 import 站点;同一份代码经 surface_for(principal,role) 起三个宽窄不同的实例,数据隔离另由 tenancy/ 在工具内部按 owner 过滤"
canon: brain-mcp-layout
adrs: ["0004", "0009", "0010", "0011", "0021", "0034", "0055", "0072", "0079", "0080", "0088"]
last_reconciled: "2026-08-04"
---

# brain-mcp/ 顶层目录设计

> **本章讲 `brain-mcp/` 这个模块怎么组织、每个桶装什么、边界画在哪。**
> 谁拥有什么 authority、工具语义如何 → [`control-plane.md`](control-plane.md)。
> 怎么起服务、怎么注册、怎么跑 selftest → [`brain-mcp/README.md`](../../brain-mcp/README.md)。

## 1. 它是什么

brain-mcp 是 OC 唯一的**第一方 MCP 服务层**:把大脑(Hermes)的数据操作,按接收者裁成宽窄不同的
协议面暴露出去。它做四件事 —— **校验 · 路由 · 持久化 · 投影**,四件之外一件不做。

三条硬性质决定了整个模块的形状:

| 性质 | 含义 |
|---|---|
| **零模型调用** | 模块内没有一处打模型 API。推理留在 Hermes(大脑)与交互式 CC(手) |
| **零 Hermes 重写** | 看板状态机、run-id 守卫、heartbeat 回收 100% 复用原生 `kanban_db` |
| **一份代码三个面** | 不是三份实现,是同一进程代码按能力清单裁出三种宽窄 |

**不规划**是第三条的推论:brain-mcp 不做目标拆解、不做路由决策。推理归 agent,协议层只负责让它
拿到对的东西、写回对的地方。

## 2. 一根横轴 × 八个桶

顶层按**架构语义**切,不按层号切 —— 目录名直接说出它在系统里的位置:

```
手 / 浏览器 / 座舱 ──▶ gate/ ──▶ intent/ ──▶ native/ ──▶ Hermes 原生 kanban_db
                        │          │
                        │          └─ projection/   同一批真相的人面读模型
                        ├─ serve/       HTTP 传输壳,零业务
                        ├─ bridge/      脑侧异步桥,不经 MCP
                        ├─ registry/    项目身份解析
                        └─ tenancy/     用户维度:账号、归属、家的解析
```

| 桶 | 位置 | 装什么 | 入口文件 |
|---|---|---|---|
| `gate/` | **前门 + 边界** | 「本系统有哪些边界」看这一个目录就够 | `persona.py` · `surface.py` · `admission.py` · `ingress.py` · `egress.py` · `audit.py` |
| `intent/` | **agent 面** | 按模式纵切:`serve/` 读 · `control/` 写与统筹 · `cockpit/` 座舱专属 · `consult/` 咨询 | `control/work_api.py` · `serve/recall_api.py` |
| `projection/` | **人面** | `intent/` 的对偶:多源聚合 + 逐源容错的全景读模型;含语义卡编译器 | `snapshot.py` · `adapters/*.py` · `semantic/` |
| `native/` | **反腐层** | Hermes 原生适配,手不直碰;按资源域切 kanban/team/memory/notebook/records/workitem/cron/gateway/sessions/context | `hermes_native.py` |
| `serve/` | **HTTP 传输** | 不占 MCP 工具面的只读路由:座舱快照 · 准入清单 · 分发包 | `cockpit_routes.py` · `admission_routes.py` · `bundle_routes.py` |
| `bridge/` | **脑侧异步桥** | 按方向切:`dispatch/` 出向派卡 · `sourcing/` 入向回流 · `housekeeping/` 家务 | `dispatch/bridge.py` · `sourcing/reflux.py` |
| `registry/` | **项目身份** | roots→slug 解析、项目注册表、可达性与记录清扫 | `project.py` · `projects_registry.py` |
| `tenancy/` | **用户维度** | 账号权威、归属旁表、按 principal 解析"这次读写谁的家" | `users_store.py` · `ownership.py` · `home.py` |

**为什么是桶不是层**:`bridge/` 与 `registry/` 根本不在请求路径上 —— bridge 是脑侧自己跑的进程
(cron / dispatcher 直调,不经 MCP),registry 是被各层横向调用的解析器。给它们编层号只会编出假的
依赖关系。**桶按「它做什么」命名,不按「它离用户几跳」编号。**

`tenancy/` 同理:它不是请求路径上的一站,是**被各层横向查询的一根轴** ——
`gate/` 问它"这是谁",`intent/` 的每个工具问它"这条记录归谁",`native/` 问它"该读哪个家"。

同一条纪律也管命名:**目录名绑「它做什么」,不绑「它怎么传输」。** 绑传输方式的名字,传输一换就成化石。

## 3. 两个面 = 两种分辨率

`intent/` 与 `projection/` 是**同一批真相**的两次编译,只因接收者不同而形态不同:

| | `intent/`(给 agent) | `projection/`(给人) |
|---|---|---|
| 目标 | **意图保真** —— 裁到核心意图最显著、恰好不失真 | **一眼可决** —— 压到 exception-first、一屏 |
| 形态 | 一个面(ADR 0091 起不再按 persona 收窄)、一次一类、私域全量字段 | 多源聚合、逐源容错、经 `gate/egress` 构造式减法 |
| 失败语义 | 无权与不存在统一报 `not_found`(不泄漏存在性) | **可用性不做乘法** —— 某源接不上只把它自己标 `ok:false` |
| 正文 | 经 `context_read` 按接收者与 byte budget 取 | **恒 metadata-only**,快照里没有正文 |

`serve/` 只是它们的 HTTP 传输,不含业务逻辑。

「可用性不做乘法」直接决定了包外依赖怎么加载:裸 host 上 `infra/`、`team/`、`project/`、`goal/`
可能压根不在,所以 `_repo.py` 的 `ensure_*()` 是**惰性且允许失败**的,由 `projection/snapshot.py`
的探测逻辑兜住 —— 一个源缺席只该让它自己变灰,不该让整个进程起不来。

## 4. gate/ — 四道边界收在一个目录

问「这个系统有哪些边界」,答案不该散在五个文件里。四道边界各管一个正交问题:

| 文件 | 边界 | 回答 |
|---|---|---|
| `admission.py` | **准入** | 谁能进门(token → sha256 清单;本机状态不进库) |
| `persona.py` + `surface.py` | **面** | 对外的工具清单(ADR 0091 起**恒为全量**,不再按身份切) |
| `viewer.py` + `intent/control/scope.py` | **归属** | 这次调用该看谁的数据(0091 的那条唯一横切规则) |
| `ingress.py` | **入境** | 外部提案的白名单校验 —— **公网写进来的是「提案」,不是真相** |
| `egress.py` | **出境** | **构造式减法:快照只能由它构造** |

**两头都是 fail-closed,方向不能反。** 黑名单扫描漏一条模式就 fail-open(数据照发),
白名单漏一条只是 fail-closed(发不出去)。同一条方向纪律在发布闸上再出现一次,
见 [`verification-plane.md`](verification-plane.md)。

## 5. native/ — 一个反腐层,一个 import 站点

`native/hermes_native.py:33` 是全模块**唯一**直接 `from hermes_cli import kanban_db` 的地方;
其余一律 `import hermes_native` → `hermes_native.kb()`。

这不是洁癖,是**换引擎的代价**:上游改包名或模块布局时,要改的地方恰好一处。
`tests/selftest_layering.py` 把它当不变量守 —— 每个 `*_api.py` 必须 import 自己的适配层,
且不得直接 import `hermes_cli`,漂了就红。

## 6. 导入策略 — 两个引导文件,分工不混

| 文件 | 管什么 | 时机 | 失败 |
|---|---|---|---|
| `_paths.py` | **包内**扁平导入(全部子目录进 `sys.path`) | 无条件、启动即挂 | 不允许 |
| `_repo.py` | **包外**依赖(`infra/` · `team/` · `project/` · `goal/`) | 惰性 | **允许**(见 §3) |

`_paths.py` 让模块文件名成为稳定的导入名:`import work_api` 不管文件搬到哪个子目录都解析得到。
代价是所有模块文件名必须全局唯一,换来的是**目录结构可以随架构演进重排,而不产生一次 import 大改**。
`server.py` 与每个 selftest 首行先 `import _paths`。

## 7. 一份代码 → 三个实例

`gate/surface.py::surface_for(principal, role)` 是工具集合的唯一真相源;`server.py` 是**瘦装配器**,
自身不实现任何工具,只按清单条件注册。

| 实例 | role / 端口 | 面 | 工具数 | 给谁 |
|---|---|---|---|---|
| `brain-mcp` | worker / `:8930` | `HAND_SURFACE` | 31 | 打工手:窄执行 + 回流 + 只读团队 + WorkItem intake + 规划 + 作废/留痕 + 验收 + HITL respond + `/brain` 问脑 |
| `brain-mcp-orchestrator` | cockpit / `:8932` | `COCKPIT_SURFACE` | 86 | 创始人座舱:手面 ∪ 声明写 / Records / 团队编排 / 账号与席位 / 座舱原语 |
| `brain-mcp-cockpit-bot` | cockpit-bot / `:8933` | `PANEL_SURFACE` | 49 | 公网 panel 进程 |

**授权失败一律收窄,不放宽**:未授权 principal 要 cockpit 面 → 降为手面;要 cockpit-bot 面 → 得到空面。

**能力面只管"你有哪些工具",不管"这些工具能捞到谁的东西"。** 后者是数据面,
由 `tenancy/` 在每个工具内部按 owner 过滤 —— 工具注册是进程级的,做不到按连接发不同的面,
所以隔离的承重墙在数据面而不在能力面。这条让整个多用户改造零上游依赖,详见 [`tenancy.md`](tenancy.md)。

`PANEL_SURFACE` 回答的问题是「**一个被攻陷的公网 panel 进程最多能调到什么**」—— 它是 panel 的
**爆炸半径**,不是某个模型的工具面。座舱侧没有第二层更窄的模型工具面,因为座舱侧不跑模型。

三个面的成员不靠文档同步:`cockpit/contract/brain-surface.gen.ts` 由 `persona.py` 生成,
构建期比对(见 [`cockpit-layout.md`](cockpit-layout.md))。

## 8. 关键不变量

1. **零模型调用** —— 模块内永不打模型 API。
2. **`kanban_db` 只被 import 一次**,状态机 / run-id 守卫 / heartbeat 全用原生。
3. **`server.py` 不实现工具**,只装配。
4. **手面不含**整板写原语、`team_*` 编排、cron 写面 —— 失明在 wire 上成立,不靠约定。
5. **快照恒 metadata-only**,正文只经授权读面按 byte budget 取。
6. **可用性不做乘法** —— 任一投影源不可用只标 `ok:false`。
7. **协议层不规划** —— 推理归 agent。

## 9. 相邻章节

| 想知道 | 去哪 |
|---|---|
| authority 边界、工具语义、写路径 | [`control-plane.md`](control-plane.md) |
| 用户维度:归属、隔离、平台层 | [`tenancy.md`](tenancy.md) |
| WorkItem / Card / Run 的执行语义 | [`workitem-execution.md`](workitem-execution.md) |
| Context 正文怎么读、谁能读多少 | [`context-plane.md`](context-plane.md) |
| 语义卡怎么编译、投给谁 | [`semantic-handbook.md`](semantic-handbook.md) |
| 座舱那三跳怎么走 | [`agent-relay.md`](agent-relay.md) · [`cockpit-layout.md`](cockpit-layout.md) |

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。*
