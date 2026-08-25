---
doc: design-index
title: "OC 设计文档 — 系统现状的单一真相源"
status: current
last_reconciled: "2026-08-25"
---

# OC 设计文档

**这里是系统现在怎么设计、怎么实现的唯一真相源。** 想知道系统某一面现在什么样，读这里。

写给一个**完全不懂 OC 的人**：读本页 + 任意一根枝干，你应当能说出那一枝解决什么问题、
由哪些代码实现。读不懂是文档的缺陷，不是你的。

不认识的词查 [`glossary.md`](glossary.md)。

## OC 是什么

一台**上下文编译器**。

超级个体手上的上下文会无界膨胀，而它必须同时喂给两个吸收力有限的接收者：**人**的带宽固定，
要少到能一眼决策；**agent** 给多了会在信息里捞不到真正的意图、给少了会跑偏，要恰好保真。
同一个动作——把上下文裁到匹配接收者、且意图最显著——两种目标分辨率。

系统本身是一层薄胶水：把可替换的执行手、控制中心、业务公民和存储托管缝成一个整体，
任何一层都能换掉。

## 数据流

系统按**数据实际流过的顺序**切成八根枝干：创始人的物理世界是系统之外的输入，真相从 Storage
起，由业务 Module 持有，经 Module API 编排后被三类入站 adapter 投影，再通过 Distribution 装进
各 Hand，最终在人、交互式 Agent 与 Runner 的触达面使用；Infra 与 Selfcheck 横切全程。

枝干按它回答的问题归属，表中的代码锚点让归属可核验。`oc_app/` 有意横跨业务公民与控制层：
`modules`/`capabilities` 拥有语义，`bootstrap`/协议 adapter/Host 负责组合和触达。

```text
5-surfaces    触达面    人、Hand、Runner 从这进来      cockpit · runner · oc_app adapters
     ▲
4-distribution 分发     MCP 引导被装进各 Hand         distribution · external
     ▲
3-control     控制      组合根、协议边界、身份与导航   oc_app/bootstrap · http_api · machine_api · platform
     ▲
2-citizens    公民      谁拥有业务事实                oc_app/modules · oc_app/capabilities
     ▲                                              goal · project · workitem · team · memory · workspace …
1-storage     存储      物理 custody 与恢复地址        storage
     ▲
0-founder     源头      创始人物理世界的声明，系统只读它  founder-ambient

横切：6-infra（跑在什么之上）· 7-selfcheck（怎么知道自己没坏）
```

| 枝干 | 回答的问题 | 主要代码 |
|---|---|---|
| [`0-founder/`](0-founder/) | 创始人物理世界的信息与状态，系统只记录不推理 | `founder-ambient/` |
| [`1-storage/`](1-storage/) | 真相住在哪、由谁保管、怎么恢复 | `storage/` |
| [`2-citizens/`](2-citizens/) | 系统里有哪些业务模块，各自拥有哪类事实 | `oc_app/modules/` `oc_app/capabilities/` |
| [`3-control/`](3-control/) | 业务能力怎么组合成 MCP、Human HTTP 与机器协议 | `oc_app/bootstrap/` `oc_app/http_api/` `oc_app/machine_api/` `oc_app/platform/` |
| [`4-distribution/`](4-distribution/) | 这些面怎么装到各个 agent 生态里去 | `distribution/` `external/` |
| [`5-surfaces/`](5-surfaces/) | 人与 agent 怎么触达系统 | `cockpit/` `runner/` |
| [`6-infra/`](6-infra/) | 系统跑在什么之上 | `oc_app/modules/infra/` `ops/` |
| [`7-selfcheck/`](7-selfcheck/) | 系统怎么知道自己没坏、谁来管它 | `e2e/` `tools/` `oc_app/tests/` |

**怎么读：** 本页 → 认一根枝 → 读那一枝的 canon 篇 → 需要细节再下钻。
不需要读完全部——树的存在就是为了让你不必。

## 三份工件，别混

| 工件 | 答什么 | 生命周期 |
|---|---|---|
| **代码** | 系统**实际**怎么跑 | 运行态 |
| **设计文档**（本目录） | 系统**现在**怎么设计的、由哪些代码实现 | 持续编辑，永远最新 |
| **ADR**（[`../adr/`](../adr/)） | **当时**为什么这么决定 | 定稿不改，按需考古 |

**不要从 ADR 推理现状。** 一堆决策增量拼不出连贯的当前状态，还会拽着你去捍卫已经不成立的
旧结论。现状只在本目录。被取代的 ADR 住 [`../adr/archive/`](../adr/archive/)。

**设计文档只写终态。** 不写决策史、不写某个部件什么时候被拿掉、不写日期与 ADR 编号——
当作系统一直就是现在这样。同一条规矩早已适用于代码注释。

**提案不住这里。** 还没落地的形态住 [`../briefs/`](../briefs/)。本目录里的每一句都是现状。

## 章节

<!-- DOC-INDEX:START (auto, gen-design-index.py) -->
### 0-founder/ — 创始人物理世界的信息与状态,系统只记录、不推理

| 文件 | 摘要 |
|---|---|
| [`0-founder/founder-ambient.md`](0-founder/founder-ambient.md) | founder-ambient/ 是创始人物理世界的纯记录，不判断、不推理、不下结论；数据层没有写口、没有 schema、没有采集管线，推理只允许发生在消费它的角色那一层。 |

### 1-storage/ — 真相住在哪、由谁保管、怎么恢复

| 文件 | 摘要 |
|---|---|
| [`1-storage/storage.md`](1-storage/storage.md) | Storage Catalog 把每个逻辑 store 映射到 OC_STORAGE_ROOT 下的介质、scope、custody 与 recovery；业务 Module 只使用逻辑地址，不能自己拼物理路径。 |
| &nbsp;&nbsp;↳ [`1-storage/repos-and-homes.md`](1-storage/repos-and-homes.md) | OC 把人维护的代码声明、运行时 authority、Provider-native 状态、Notebook 和宿主缓存放进不同故障域；是否权威、由谁解释和怎样恢复都不得靠路径猜测。 |

### 2-citizens/ — 系统里有哪些 owner Module,各自拥有哪类事实

| 文件 | 摘要 |
|---|---|
| [`2-citizens/citizens.md`](2-citizens/citizens.md) | OC App 是能力型模块化单体：每类业务事实只有一个 owner module；模块通过稳定 API 公开命令、查询与 DTO，Capability、HTTP 和机器协议只是并列入站适配器。 |
| &nbsp;&nbsp;↳ [`2-citizens/desk.md`](2-citizens/desk.md) | Workspace Module 同时拥有 principal 私有 Desk 的文件生命周期和 Project Work Unit 的正文边界；两者都经 Storage Catalog 定位，并在 Application 做 principal/project 授权。 |
| &nbsp;&nbsp;↳ [`2-citizens/goal.md`](2-citizens/goal.md) | Goal Module 拥有 Area、Goal 与 Focus；Object DB 是运行权威，Domain 强制 Area/Goal 关系、预算和 revision，Capability 与 HTTP 都调用同一个 Goal API。 |
| &nbsp;&nbsp;↳ [`2-citizens/memory.md`](2-citizens/memory.md) | Memory Module 通过 Storage Catalog 读写项目/全局 Markdown，并把 Work Unit 正文委托给 Workspace API；授权在 Application 以 principal 的 project scope/founder 身份统一执行。 |
| &nbsp;&nbsp;↳ [`2-citizens/notebook.md`](2-citizens/notebook.md) | Notebook truth 位于 OC_NOTEBOOK_DIR 指向的外部 Markdown Git 仓；Notebook Module 只提供 path-safe 的 metadata/search/read/capture，不托管其同步、备份或编辑器状态。 |
| &nbsp;&nbsp;↳ [`2-citizens/project-intent.md`](2-citizens/project-intent.md) | Project Intent Module 以 Object DB 保存项目规范节点和有类型的边；读图、校验、推理建议与有 revision 的写命令由同一个 API 提供，dream/ask-context 只返回提议。 |
| &nbsp;&nbsp;↳ [`2-citizens/project.md`](2-citizens/project.md) | Project Module 以 Object DB 为权威，拥有归属 Area/Goal、成员、可见性、组件和 context 配置；写入用 revision/CAS，并通过 Goal API 校验跨模块引用。 |
| &nbsp;&nbsp;↳ [`2-citizens/team.md`](2-citizens/team.md) | Team 的 Profile/Skill/Tool/Hand 是 Contexture-native Capability 声明，Team Module 将其投影成普通 DTO，并独立管理 Squad、Placement 与 DraftDecision；它不拥有工作事实。 |
| &nbsp;&nbsp;↳ [`2-citizens/workitem.md`](2-citizens/workitem.md) | WorkItem Module 拥有一次业务改变的目标、验收、ledger 与 runtime binding；Workspace 持 Work Unit，WorkPlan 适配 Kanboard 卡图，Execution/Runner 负责领取和运行。 |

### 3-control/ — 业务能力怎么组合成 MCP、Human HTTP 与机器协议

| 文件 | 摘要 |
|---|---|
| [`3-control/brain-mcp.md`](3-control/brain-mcp.md) | OC App 在 :8932 的一个 Service Host 上挂载 MCP、显式人面 HTTP 与 Runner 机器协议；三种入站适配器共享同一组 Module API 服务、身份与业务规则，但各自拥有独立协议合同。 |
| &nbsp;&nbsp;↳ [`3-control/agent-profile.md`](3-control/agent-profile.md) | 业务 Profile 是 Team Capability 中的 Contexture Role 声明；它显式组合 Hand、Skill、Tool 与 connector，并经 Team API 投影成普通 DTO 供其他模块读取。 |
| &nbsp;&nbsp;↳ [`3-control/architecture.md`](3-control/architecture.md) | Architecture Module 把轴声明、OC App capability manifest、Cockpit 语义目录与 design frontmatter join 成可追溯系统图，并只提供 map/locate/impact 三个查询。 |
| &nbsp;&nbsp;↳ [`3-control/boundaries.md`](3-control/boundaries.md) | 认证在 Host 收口，请求身份绑定到当前调用；HTTP/MCP/Machine 只做协议校验，资源授权与状态不变量由 owner Module 执行，高风险写另有审批、幂等和审计合同。 |
| &nbsp;&nbsp;↳ [`3-control/context.md`](3-control/context.md) | 每个宿主内部的 context 是它的一个 child Role：一个统一的编译引擎按接收者与预算把宿主声明的现场编成一份有界的 ContextPack。上下文没有全局表，也没有第二份正文——它永远是即时编译的产物。 |

### 4-distribution/ — live endpoint 怎么装进 Hand,外部运行依赖怎样登记

| 文件 | 摘要 |
|---|---|
| [`4-distribution/distribution.md`](4-distribution/distribution.md) | Distribution 消费 capability manifest，只把一个 OC App MCP 注册、目标原生插件壳与薄 lifecycle adapter 装进 Claude Code、Codex、Hermes；安装与卸载由 owned-file ledger 做成可回滚事务。 |
| &nbsp;&nbsp;↳ [`4-distribution/external.md`](4-distribution/external.md) | external/ 只登记和装配 OC 运行时真正依赖的外部组件；第一方领域、策略和业务代码必须留在 oc_app。 |

### 5-surfaces/ — 人、交互式 Hand 与 Runner 怎么触达系统

| 文件 | 摘要 |
|---|---|
| [`5-surfaces/cockpit.md`](5-surfaces/cockpit.md) | 人经 Cockpit Panel 调显式 OC App HTTP，交互式 Hand 经 MCP 渐进披露，Runner 经专用机器协议；三面共享 Module API 与 authority，各自只持接收者投影。 |
| &nbsp;&nbsp;↳ [`5-surfaces/brain-command.md`](5-surfaces/brain-command.md) | 系统导航由 OC App 的 Architecture、Infra、Project 与 Team 只读能力提供；Hand 经同一个 MCP endpoint 按需查询。 |
| &nbsp;&nbsp;↳ [`5-surfaces/hand-agent.md`](5-surfaces/hand-agent.md) | Claude Code、Codex 与 Hermes 都只安装一个经 Account 鉴权的 OC App MCP endpoint；生命周期 hook 只注入项目锚，不携带业务 Profile 或内部拓扑。 |
| &nbsp;&nbsp;↳ [`5-surfaces/progressive-disclosure.md`](5-surfaces/progressive-disclosure.md) | 客户端常驻一个经 Account 鉴权的 OC App MCP endpoint；Contexture 按 Role/Tool/Resource 导航逐层披露，owner Module 再按 principal 与 project scope 编译上下文和读取正文。 |
| &nbsp;&nbsp;↳ [`5-surfaces/runner.md`](5-surfaces/runner.md) | Runner 用 Account machine credential 通过 OC App 的五条机器路由 heartbeat、claim、读 context、block、complete；Prefect 持流程状态，Kanboard 持 Card，业务授权在 Module API。 |

### 6-infra/ — 系统期望跑在哪里,当前席位观测怎样表达

| 文件 | 摘要 |
|---|---|
| [`6-infra/infra.md`](6-infra/infra.md) | Infra Module 从仓内 YAML 装载 Machine、Component、HandSeat、Expectation 与 Procedure，Domain 派生 typed graph 并做跨引用校验；运行时只有一个查询能力。 |
| &nbsp;&nbsp;↳ [`6-infra/activity.md`](6-infra/activity.md) | Activity Module 保存 AgentNode presence、机器 session inventory 与 dismissal；freshness、schedulable 和 candidate 都从同一政策即时投影，观测永不替代 Infra、Project、Card 或 lease authority。 |

### 7-selfcheck/ — 系统怎样证明架构、合同、生成物与真实入口一致

| 文件 | 摘要 |
|---|---|
| [`7-selfcheck/selfcheck.md`](7-selfcheck/selfcheck.md) | 验证从静态依赖闸、Contexture 编译、Module 合同与生成物漂移逐级扩到真实 Host、安装、live Hand 和 e2e；当前组合 offline 闸有三个 fail-closed 断点，其余核心校验可独立运行。 |
| &nbsp;&nbsp;↳ [`7-selfcheck/e2e.md`](7-selfcheck/e2e.md) | agent_interface_gate 定义 offline、install、live、hand、release 五档机器收据，e2e harness 补 Hand 与 Runner 旅程；当前 offline 组合闸停在目录校验断点，模型调用仍只在显式计量档开启。 |
| &nbsp;&nbsp;↳ [`7-selfcheck/learning.md`](7-selfcheck/learning.md) | 学习回流由 /learn 程序引导到 Memory、Work Unit、Notebook 或 Team Draft；周回流和用量采集是显式 Worker，用量 ledger 保留原始事件并在读取时聚合。 |
| &nbsp;&nbsp;↳ [`7-selfcheck/tools.md`](7-selfcheck/tools.md) | 仓根 tools/ 只属于开发生命周期：架构/验证闸、确定性生成发布和有删除条件的一次性迁移；任何生产 Host、Worker、业务规则或权威写路径都不能依赖它。 |
<!-- DOC-INDEX:END -->

## 命根子

- **活代码锚点**：每篇挂 ≥3 个仓根相对的 `路径:行号`，CI 解析。挂不住锚点的章节没有地面真相。
- **一篇 canon 一根枝**：枝干归属由目录决定，章节不能自称属于别处。
- **预算只降不升**：新增一篇必须合并或删除一篇。

漂移的设计文档比没有更糟——它给的是假信心。以上三条由 `docs/adr/scripts/validate-adr.py` 守。
