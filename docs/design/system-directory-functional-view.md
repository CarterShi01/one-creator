---
doc: design
title: "系统目录功能视图 — 一级目录的职责、authority 与边界"
status: current
summary: "从职责轴、工作/authority 链、物理形态与生命周期三副镜头盘点 one-creator 一级目录；区分七个一级公民与元规范、Cockpit/Brain/Hermes 运行链、事实/设计/思想/Agent Memory 四类信息资产，以及 vendor/external 两种能力供应形态。"
adrs: []
last_reconciled: "2026-08-10"
---

# 系统目录功能视图

> **本章是跨现有 canon 的目录导航视图，不另造 authority。** 一级公民与六根功能轴以
> [`system-model.md`](system-model.md) 为准；运行链以 [`control-plane.md`](control-plane.md)、
> [`workitem-execution.md`](workitem-execution.md) 为准；Cockpit、大脑之家、存储和外围能力分别以
> [`cockpit-layout.md`](cockpit-layout.md)、[`brain-home.md`](brain-home.md)、
> [`repo-topology.md`](repo-topology.md)、[`external-layout.md`](external-layout.md) 为准。
> 本章只做一件事：把这些正交结论投影回仓库一级目录，让人能一眼回答“它是什么、管什么、不管什么”。

## 0. 读法：同一个目录同时落在三副镜头里

目录不是系统分层本身。盘点一级目录至少要同时使用三副镜头，否则会把物理相邻误写成职责同层：

| 镜头 | 回答 | 典型例子 |
|---|---|---|
| **职责轴** | 系统按功能怎么切 | 声明、Context、控制、命令、存储、治理六根轴 |
| **工作 / authority 链** | 一件活如何流动，哪一段谁说了算 | Cockpit 触达 → Brain 控制 → Agent 规划 → Hermes Card/DAG/Run |
| **物理形态 / 生命周期轴** | 代码和数据怎么被消费、由谁维护 | 本仓源码、独立运行时 Home、独立 Notebook 仓、第三方源码、预构建件、生成物、缓存 |

例如 `infra/` 在职责轴上是一级公民，在物理轴上又是我们维护的 build/compose/deploy/operate 代码；
`hermes-home/` 在物理轴上是运行时之家，但内部内容的 authority 分属 Hermes、Brain MCP 和 Memory 域。
**一个目录可以在多副镜头里有位置，但同一个事实只能有一处 authority。**

## 1. 当前一级目录总览

当前工作树有 27 个一级目录（包含 `.git/`）。其中 19 个是主仓跟踪的一级目录；
`hermes-home/`、`notebook/` 是主仓忽略的独立 Git 工作树，`vendor/` 是按钉定版本检出的第三方源码，
其余为本机状态、缓存或空目录。

### 1.1 一级公民与声明元规范

| 目录 | 是什么 | 承担的角色 |
|---|---|---|
| `goal/` | Area、Goal、Focus 声明域 | 管注意力：长期维持什么、阶段拿下什么、当前主线与不做清单 |
| `project/` | 项目声明域 | 管工作归属：项目身份、Area/Goal 归属、成员、暴露面、看板和各手物化 |
| `workitem/` | WorkItem 业务契约域 | 定义一次完整业务改变、共享 Context、整体验收和 Artifact；不复制 Task/DAG/Run |
| `team/` | Team-as-code 声明与物化域 | 管 Role/Profile、能力绑定、Hand 投影、团队治理与交付验证 |
| `infra/` | 基础设施声明与运维域 | 管 Machine、Hand、Component 及 build、compose、deploy、doctor、恢复路径 |
| `context/` | Context carrier、ref 与生命周期协议域 | 管工作中无界积累、可精简/上浮的 Context；同时是声明面成员与横切 Context 面 |
| `architecture/` | 只读系统全景模型 | join 各域声明、语义卡和 design canon，回答 map/locate/impact；不吞并节点真相 |
| `domain/` | 一级公民的元规范 | 定义并校验 `domain.yaml`：真相在哪、可怎么改、谁管、如何披露；自身不是业务公民 |

概念关系：

```text
Area → Goal → Project → WorkItem
                         ├─ 调用 → Team
                         └─ 运行于 → Infra

Context 横切工作全过程
Domain 规定什么算一级公民
Architecture 把已有声明编成只读全景图
```

### 1.2 运行链、信息资产、能力供应和支撑目录

| 家族 | 一级目录 | 一句话角色 |
|---|---|---|
| **运行与接触面** | `cockpit/` · `brain-mcp/` · `workflows/` · `hermes-home/` | 跨信任域触达、业务控制、确定性 Card 模板、大脑运行时之家 |
| **信息资产** | `founder-ambient/` · `docs/` · `notebook/` | 物理世界事实、系统当前设计/决策/手册、人的长期思想库 |
| **能力供应** | `vendor/` · `external/` | 需要本地 build 的第三方源码、预构建/只配置的第三方能力与薄 glue |
| **验证与仓库工具** | `e2e/` · `.github/` · `tools/` · `.claude/` · `.gen/` | 端到端验证、CI、仓库级工具、手侧接触配置、全局派生物 |
| **本机状态** | `.oc/` · `.pytest_cache/` · `.git/` | 可弃项目投影、测试缓存、主仓 Git 元数据 |
| **当前无角色** | `docker/` · `scripts/` | 空且未跟踪；当前不是系统有效模块 |

## 2. 运行链：入口、控制、规划、执行、状态分开

### 2.1 authority 链

```text
人
│
├─ 浏览器 ──→ cockpit/web + panel
│
└─ CC / Codex ──→ Brain MCP，或经 cockpit/gateway 从公网进入
                             │
                             ▼
                     brain-mcp 控制面
              权限 · scope · mutation · 跨域用例 · 投影
                             │
              ┌──────────────┴──────────────┐
              ▼                             ▼
        业务 authority                  执行 authority
  Goal/Project/Team/WorkItem/Memory    Hermes Kanban
                                      Card · DAG · Run
                                             │
                               Hermes / CC / Codex worker lane
```

四条边界：

1. `brain-mcp/` 拥有控制动作与边界，不是中央规划智能。
2. 规划者可以是 Hermes、CC、Codex 或确定性的 Workflow 模板；规划与写图是两层。
3. 本地 Task/DAG/Run 只有 Hermes Kanban 一份 authority；WorkItem 只保存业务边界和 root Card ref。
4. `hermes-home/` 是运行实例的物理之家，不等于 Brain 控制面，也不等于 Hermes 引擎源码。

### 2.2 四个一级目录的准确身份

| 目录 | 在运行链中的身份 | 真正拥有 | 明确不拥有 |
|---|---|---|---|
| `cockpit/` | 唯一跨信任域模块；同时含人面与公网手面 | Panel、Web、机器 Gateway、共享契约与准入锁 | 业务真相、Task 状态、规划模型、私域数据持久副本 |
| `brain-mcp/` | 控制面、跨域应用层与外部 authority 反腐层 | mutation、principal×role 能力面、scope/egress、跨域用例次序与补偿、Cockpit 聚合 | Agent 判断与规划、Hermes Card/DAG/Run |
| `workflows/` | 预声明的确定性 Card 来源 | 可复用 DAG 声明与实例化触发 glue | Workflow 状态机、调度器、执行引擎、独立 UI |
| `hermes-home/` | 单个大脑实例的运行时之家 | 作为容器保存身份、配置、Profile、Memory、Cron、OC DB 和 Hermes 本机状态 | 单一 authority；内部各内容分别归 Hermes/Brain/Memory |

### 2.3 `cockpit/` 不是普通前端

`cockpit/` 按**受众**而不是传统前后端切：

| 子目录 | 面向谁 | 角色 |
|---|---|---|
| `web/` | 人 | React 静态前端；构建后交 nginx |
| `panel/` | 人的浏览器 | 人面取数、登录、受控动作和 Brain/Hermes 中继 |
| `gateway/` | 机器上的手 | 公网到私域 Brain MCP 的零业务逻辑反向代理 |
| `contract/` | 编译期 | Panel、Web、Brain 对齐的类型与生成闭集 |
| `shared/` | Panel/Gateway | 共享准入锁 |

Panel 与 Gateway 是两个不互相 import 的独立进程。公网只现取私域数据、断线即报错；
Gateway 不解析 payload、不投影、不落盘、不缓存正文。Cockpit 的本质是把无界系统压缩成人可决的 tip，
再把动作中继回真正的控制面；它永远不是第三个真相源。

### 2.4 `brain-mcp/` 是控制面，不是“脑”

`brain-mcp/` 内部按域组织，依赖方向是：

```text
app/         组装、MCP/HTTP 注册、读侧聚合
  ▲
usecases/    跨域写动作的次序与失败补偿
  ▲
domains/     各运行期域的不变量与 store/adapter
  ▲
kernel/      身份、边界、审计、oc.db、原子写等横切基座

offline/     dispatcher / cron / housekeeping，不在请求路径上
```

运行期 `domains/` 的清单与仓库顶层一级公民清单不是一回事：前者按控制实现拆，后者按系统声明拆。
Brain MCP 可以编排“怎么写”和“失败怎么补偿”，但不会替 Agent 决定“应该怎么做”。

### 2.5 `workflows/` 只拥有声明与触发

| 关注点 | authority |
|---|---|
| 完整业务改变与整体验收 | WorkItem |
| Card DAG 与运行状态 | Hermes |
| 节点执行 | Role/Profile + Hand |
| 角色闭集 | `team/core/roster.yaml` |
| 可视化 | Hermes WebUI |
| 模板声明与实例化触发 | `workflows/` |

Workflow 适用于控制流必须活在 LLM 外的场景：跨隔离上下文扇出、跨 Role 交接、定时、人闸、
确定可复现结构和持久追踪。线性、单 Role、单上下文的一气呵成流程应写成 Skill，不应承担 Workflow 协调税。

### 2.6 `hermes-home/` 是联邦 authority 的运行时容器

| 内容 | authority / 角色 | 备份 |
|---|---|---|
| `config.yaml` · `SOUL.md` · `profiles/` · `skills/` · `cron/` | Hermes 原生身份与能力运行环境 | 白名单备份 |
| `memories/` | 有界 curated 全局记忆与指针 | 白名单备份；curated 文件不自动写 |
| `memory/` | OC 中心 Memory：单期 Context 与项目长期正文 | 白名单备份；索引可重建 |
| `oc.db` | WorkItem、Record、Lease、Session 等结构化真相 | DB 不入 Git；写时文本导出用于恢复 |
| `kanban/` · `state.db` · `sessions/` | Hermes 本机执行与会话状态 | 当前不完整备份；看板丢失是已知欠账 |

## 3. 信息资产：事实、系统知识、人的思想、Agent 先验

这些内容都能被模型读取，但不能因此合并成一个“知识”桶。判据是**谁写、给谁读、为什么存在**。

| 位置 | 装什么 | 主写者 / 主读者 | 存在理由 |
|---|---|---|---|
| `founder-ambient/` | 创始人与 OC 物理世界的客观事实 | 人记录；角色只读 | 给上下文编译器提供“世界是什么”的地面输入 |
| `docs/` | 当前设计、决策历史、调研快照、Runbook、Brief/Handoff | 人写给人 | 让系统可解释、可审计、可重复操作 |
| `notebook/` | 人的思想、推理过程、长期结论 | 人主写、人主读 | 回答“我过去想明白了什么”，维持跨时间自我一致性 |
| `hermes-home/{memories,memory}/` | 全局先验、WorkItem Context、项目长期学习 | Agent/系统主写和消费 | 回答“下一轮拿什么当底” |

### 3.1 `founder-ambient/` 是事实输入，不是运行态

- `ambient.*` 的主体是创始人；`system.*` 的主体是 OC 系统。
- 文件内只允许事实，不允许分析、结论或建议；推理属于 `ambient-officer`、`oc-revolution` 等消费者。
- 它与 `infra/core/` 不重复：Infra 是机器可读的期望态，Ambient system 是给模型读的现实叙述。
- 无 schema、采集管线、MCP 和服务；只读挂载让消费者物理上写不回来。

### 3.2 `docs/` 的四层真相

| 工件 | 回答 | authority 性质 |
|---|---|---|
| `docs/design/` | 系统现在怎么设计 | 当前状态的精选积分，持续更新 |
| `docs/adr/` | 当时为什么这样决定 | 不可变决策增量，不代表当前状态 |
| `docs/research/` | 怎么调研出来 | 历史快照，无现行 authority |
| 顶层 Runbook / Brief / Handoff | 怎么重复操作、这轮怎么实施/交接 | 操作程序或阶段契约，不是系统模型 |

### 3.3 `notebook/` 与 Memory 的分界是接收者

| | Notebook | Memory |
|---|---|---|
| 主写者 | 人 | Agent / 系统 |
| 主读者 | 人 | Agent |
| 用途 | 保存思想与结论 | 给下一轮执行提供上下文 |
| 流向 | 可经人工审门进入 Memory | 禁止自动反向污染 Notebook |

`notebook/` 是独立仓 `oc-notebook-bus` 的工作树，不属于主仓，也不属于 Hermes Home。
Cockpit 可只读浏览，Agent 可经 `recall_notebook` 检索，但不改变其“人写给人”的本质。

## 4. 能力供应：第三方源码与预构建件分开

| 目录 | 物理判据 | 角色 |
|---|---|---|
| `vendor/` | 第三方源码，需要从本地工作树 build | 提供 Hermes Agent、Hermes WebUI、Hermes Studio 等上游能力源码 |
| `external/` | 预构建/只配置，不从这里 build；允许包裹组件的薄 glue | 提供 CLI 手、MCP 工具、模型路由、工具枢纽、感知连接器和 Notebook 外壳 |

`external/` 内按“跟谁同生共死”的功能角色分区，而不是按作者分区：

| 子目录 | 角色 |
|---|---|
| `external/cli/` | CC、Codex、GitHub CLI 等命令行手 |
| `external/mcp/` | Playwright、Lark、中国平台等工具叶子 |
| `external/router/` | 模型与计费通道路由 |
| `external/gateway/` | 聚合 MCP 叶子的工具枢纽 |
| `external/connectors/` | 外部事件入站的感知连接器角色槽 |
| `external/notebook/` | SilverBullet、Mac/Obsidian 接入、备份发布等可替换外壳 |

上层只认端点契约，不认具体实现；换 Router、MCP server 或 Notebook 编辑器，不应改上层业务语义。
`infra/` 则是我们写的、让这些组件跑起来的拓扑与运维代码，不属于第三方能力桶。

## 5. 四组同名对象必须分清

| 容易混淆 | 正确区别 |
|---|---|
| `notebook/` vs `external/notebook/` | 前者是人的知识正文与独立 Git 仓；后者是编辑、同步、备份、发布等可换外壳 |
| `cockpit/gateway/` vs `external/gateway/` | 前者是公网手进入 Brain 的安全反代；后者是把多个 MCP 工具叶子聚成一个端点 |
| `cockpit/` vs Hermes WebUI | Cockpit 看 WorkItem、异常和人可决事项；Hermes WebUI 管 Card、DAG、Run 与执行细节 |
| `hermes-home/` vs `vendor/hermes-agent/` | 前者是运行实例的家和状态；后者是执行引擎源码 |

## 6. 验证、生成物和本机状态

| 目录 | 角色 | 是否手改 |
|---|---|---|
| `e2e/` | 验证平面的端到端层：功能断言、跨面 Journey、全景验收 | 用例与 Harness 可手改；报告是产物 |
| `.github/` | CI 路由与声明/生成物漂移门 | 手改工作流 |
| `tools/` | 跨域但不拥有业务概念的发布、迁移、生成、专项验证工具 | 手改 |
| `.claude/` | Claude Code 对本项目的接触面与本地权限配置 | 按项目策略维护 |
| `.gen/` | 由各域 `domain.yaml` 编译出的全局能力目录 | **不手改** |
| `.oc/` | 当前工作区的 Project/Team/Squad/Gate 等可弃物化 | **不手改**；重跑物化器 |
| `.pytest_cache/` | Pytest 缓存 | 不手改，可删除 |
| `.git/` | 主仓 Git 元数据 | 不作为业务目录处理 |
| `docker/` · `scripts/` | 当前为空且未跟踪 | 无有效职责；不要据空目录推导模块存在 |

## 7. 关键不变量 / 边界

1. 目录视图是导航，不是新的真相源；具体结论仍回各 canon 和代码。
2. 一级公民、Brain 内部运行期域、Cockpit UI 模块不是同一份清单。
3. Brain MCP 拥有控制与边界，Agent 拥有判断与规划，Hermes 拥有本地 Task/DAG/Run。
4. WorkItem 是业务改变，Card 是执行工作；Workflow 只生成 Card DAG，不复制状态。
5. Cockpit 只投影和中继，不持业务真相；Gateway 不长业务逻辑。
6. Ambient、Docs、Notebook、Memory 分别保存现实事实、系统知识、人的思想和 Agent 先验，不互相吞并。
7. `vendor/` 与 `external/` 按是否本地 build 分；`infra/` 是我们自己的运行拓扑代码。
8. 生成物和本机投影必须能回到声明源重建；空目录不算系统能力。

---
*维护：新增、删除或改名一级目录，或任一目录的 authority/生命周期发生变化时，更新本章并刷新
`last_reconciled`；若只是某域内部实现变化，更新对应 canon，本视图仅在功能概要受影响时跟进。*
