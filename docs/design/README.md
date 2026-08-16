---
doc: design-index
title: "OC 设计文档 — 系统现状的单一真相源"
status: current
last_reconciled: "2026-08-16"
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

## 七问

系统按**问题**切成七根枝干，不按抽象名词切。判据是：一个事实回答下面哪个问题。
如果它同时回答两个，说明这个事实被切碎了，回去看代码归属。

| 枝干 | 回答的问题 | 主要代码 |
|---|---|---|
| [`1-citizens/`](1-citizens/) | 系统里有哪些一级公民，各自是什么、怎么活 | `domain/` `workitem/` `project/` `goal/` `team/` … |
| [`2-interfaces/`](2-interfaces/) | 业务语义怎么编译成机器可调用面与 agent 身份 | `brain-mcp/` `agent-profile/` |
| [`3-surfaces/`](3-surfaces/) | 人与 agent 怎么触达系统 | `cockpit/` `runner/` |
| [`4-distribution/`](4-distribution/) | 这些面怎么装到各个 agent 生态里去 | `distribution/` `external/` |
| [`5-storage/`](5-storage/) | 真相住在哪、由谁保管、怎么恢复 | `storage/` |
| [`6-infra/`](6-infra/) | 系统跑在什么之上 | `infra/` |
| [`7-selfcheck/`](7-selfcheck/) | 系统怎么知道自己没坏、谁来管它 | `e2e/` 各 `*-ops/` |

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
### 1-citizens/ — 系统里有哪些一级公民,各自是什么、怎么活

| 文件 | 摘要 |
|---|---|
| [`1-citizens/citizens.md`](1-citizens/citizens.md) | 九个一级公民各自拥有一类业务事实。每个公民用两种方式之一声明自己：typed Manager 或 domain.yaml；两者都编译成同一份 DomainSurface，成为系统里唯一的对外面。 |
| &nbsp;&nbsp;↳ [`1-citizens/bodies.md`](1-citizens/bodies.md) | 三个公民拥有的是无界正文而非结构化字段，所以用 domain.yaml 声明而非 typed Manager。Memory 管系统的长期事实，Notebook 管个人知识库，Desk 管 principal 私有文件树。 |
| &nbsp;&nbsp;↳ [`1-citizens/project-goal-intent.md`](1-citizens/project-goal-intent.md) | 三个公民回答工作之前的三个问题。Goal 持注意力配额与终点，Project 持工作线与成员边界，Project Intent 持项目内部的规范图；三者都不持完成态。 |
| &nbsp;&nbsp;↳ [`1-citizens/team.md`](1-citizens/team.md) | Team 声明角色与它们的装备，用带优先级的 selector 把资源匹配给角色。它回答谁来做，不拥有任何工作事实，也不知道自己会被装到哪只手上。 |
| &nbsp;&nbsp;↳ [`1-citizens/workitem.md`](1-citizens/workitem.md) | WorkItem 是「这件事做完了没有」的唯一答案所在：它持目标与验收，用只增不改的台账记过程，用卡片图拆执行，由不绑定具体手的 Runner 领租约执行。 |

### 2-interfaces/ — 业务语义怎么编译成机器可调用面与 Agent 身份

| 文件 | 摘要 |
|---|---|
| [`2-interfaces/interfaces.md`](2-interfaces/interfaces.md) | 同一份 DomainSurface 被两个模块平级地编译成两样东西：Brain MCP 出机器可调用的工具面，Agent Profile 出 agent 的身份面。两者互不经过对方，都不许把执行细节掺进来。 |
| &nbsp;&nbsp;↳ [`2-interfaces/boundaries.md`](2-interfaces/boundaries.md) | 七道横切闸各守一个问题，每道恰好一个实现。「一条规则一份实现」不是洁癖：同一条规则抄两遍，抄错的那次代价是跨租户泄漏。 |
| &nbsp;&nbsp;↳ [`2-interfaces/context.md`](2-interfaces/context.md) | 每个宿主声明自己的 ContextProtocol，编译器按接收者与预算把它编成一份有界的 ContextPack。上下文没有全局表，也没有第二份正文——它永远是即时编译的产物。 |

### 3-surfaces/ — 人与 agent 怎么触达系统

| 文件 | 摘要 |
|---|---|
| [`3-surfaces/surfaces.md`](3-surfaces/surfaces.md) | 同一份业务真相有三个入口：座舱给人，命令面给交互中的手，Runner 给自动执行。三者共用同一个控制中心与同一套边界闸，各自只做自己那种接收者需要的裁剪。 |
| &nbsp;&nbsp;↳ [`3-surfaces/progressive-disclosure.md`](3-surfaces/progressive-disclosure.md) | 一只手每次会话常驻的只有「能问什么」，不含任何答案。常驻成本随入口数增长而不是随能力数增长；给人看的状态走状态栏，一个字都不进 agent 的上下文。 |

### 4-distribution/ — 这些面怎么装到各个 Agent 生态里去

> 待建。

### 5-storage/ — 真相住在哪、由谁保管、怎么恢复

| 文件 | 摘要 |
|---|---|
| [`5-storage/storage.md`](5-storage/storage.md) | 一份 29 条的地址簿把每一份真相的物理位置、介质、托管角色与恢复策略统一声明出来。Storage 只管字节住哪，不懂任何业务语义；哪些位在正常运行时根本不该被读，也在同一份声明里。 |
| &nbsp;&nbsp;↳ [`5-storage/repos-and-homes.md`](5-storage/repos-and-homes.md) | 同一个项目的东西散落在四个物理落点，分法不是随意的：按分发面、敏感度、写入模型与恢复故障域切。只有前两个是真相，后两个随时可丢。 |

### 6-infra/ — 系统跑在什么之上

> 待建。

### 7-selfcheck/ — 系统怎么知道自己没坏、谁来管它

> 待建。

### 未归枝(25 篇,待消化)

> 这些章节还没有进入任何一根枝干。它们不是现状的一部分,只是尚未重写完。

| 文件 | 摘要 |
|---|---|
| [`code-comment-convention.md`](code-comment-convention.md) | 代码注释只记终态,不记历史:ADR 号与日期戳不进源码(它们在 docs/adr/ 与 git blame 里已有家),约束改写成祈使句现在时,复述设计文档的压成一行指针,会漂移的事实改成断言。全仓统一英文,注释预算硬约束,增量由 CI 守。 |
| [`content-intel.md`](content-intel.md) | 内容情报流水线 — 原始case · extract · oc-content-intel · 三入口 · 视频分析 |
| [`dify-integration.md`](dify-integration.md) | Dify 集成 — 叶子引擎(workflow-as-MCP)· 信任区双实例隔离 · idea-factory 联动 |
| [`external-layout.md`](external-layout.md) | external/ 是『第三方·预构建/只配置』这个桶,内部按执行层功能角色切六个功能区(cli/mcp/router/gateway/connectors/notebook);分区判据是『跟谁同生共死』而非『谁写的』,所以自研薄 glue 也住功能区内;同一角色永远同一区、具体实现随时可换 |
| [`founder-ambient.md`](founder-ambient.md) | founder-ambient 是两个孪生主体(创始人 / OC 系统)的事实底座:声明式 markdown,无 schema、无采集管线、无端点;数据层只记录,推理只允许在消费层(角色)发生,只读挂载让这条边界在文件系统上兑现 |
| [`idp-standards-layer.md`](idp-standards-layer.md) | IDP 标准层 + records 标准 — 装 vs 跑分层、记录六类+工作面、生命周期与 canon 仲裁、skill/契约/review 三分、分发模型 |
| [`info-interaction-gateway.md`](info-interaction-gateway.md) | B线工具枢纽 — 三客户端共指一端点 · L1/L2 · agentgateway · 扁平+前缀 |
| [`info-interaction-inbound.md`](info-interaction-inbound.md) | A线入站 — 原生 adapter · 单写者总线 · 连接器(原生/LangBot/RSSHub) |
| [`info-interaction-officer.md`](info-interaction-officer.md) | 信息交互官 — charter · 四步职责 · 门 · 物化与 active profile 绑定 |
| [`info-interaction.md`](info-interaction.md) | 外部信息交互 — 总览(A/B双线 · 种类×方向 · L1/L2/L3 · 三角色) |
| [`infra-ontology.md`](infra-ontology.md) | infra 曾是三张平表,用 layer×area×category×domain 四根重叠分类轴替类型系统干活(实测 category 89% 取同一个值、19% 的组件没有真检查、9 份重复的恢复散文)。现落地的设计不是切更多类型——45 个对象上那是纯成本——而是把关系和断言从属性里拿出来:三张节点表一个字节不动,六种边由 api.edges() 全部派生(其中 backed_by 与 checked_via 此前完全不可见),断言升为 Expectation 公民(一个节点终于能挂多条检查),规程升为 Procedure 公民(produces − 现状 = 你还差什么,exemplar 差集恒为空是它的自校验),agent 面按 ADR 0114 只有一个 infra_query。零写口(ADR 0104)不变 |
| [`install-architecture.md`](install-architecture.md) | Agent 接口安装与分发架构 — Distribution v2 与 oc 动词 |
| [`l2-platforms.md`](l2-platforms.md) | L2 通用平台 — 特性与约束(可投影/可移植性模型) |
| [`learning-lines.md`](learning-lines.md) | 学习这条线(大白话版):统一入口,多落点,一个能力资源中心 |
| [`learning-loop.md`](learning-loop.md) | 学习回流 — reflux v2(记忆按项目共享 / skill 按职责私有)+ 学习漏斗观测(ADR 0056) |
| [`platform-projection.md`](platform-projection.md) | 多 Hand 平台投影 — Distribution target adapter |
| [`resource-model.md`](resource-model.md) | 资源模型 — 底座/资源/profile 三层 · profile 自包含分发 · 两使用模式(A严/B松) |
| [`system-topology.md`](system-topology.md) | 系统由五层异构生命周期组成：宿主、常驻栈、容器内动态、跨机节点、Storage/外部数据。L1 现包含默认关闭、与 Hermes Resident 独立生命周期的 oc-runner-hermes；Hermes 仍只是常驻 provider/Hand。 |
| [`team-core-protocol.md`](team-core-protocol.md) | Team Core Protocol — Business Role、经验资源与 Hand 适用性 |
| [`team-layout.md`](team-layout.md) | Team 保留 Business Role、Skill、Resource、Binding 与 Hand；System Profile、command、hook、安装和分发均由上层模块所有。 |
| [`team-meta-model.md`](team-meta-model.md) | Team 元模型 — Business Role、资源绑定与 Hand 适用范围 |
| [`team-roster.md`](team-roster.md) | 团队 — team-as-code 与 Business Role×Hand 模型 |
| [`team-suggestions.md`](team-suggestions.md) | team-builder 定期检查 roster/边界/装备/scope/执行，建议写 Storage team.operations，座舱只读浮现；机器不自动改 Team truth，定时 Workflow 经统一 Backlog graph writer 执行。 |
| [`usage-telemetry.md`](usage-telemetry.md) | Role 使用是派卡交易,从 Execution 联邦读;资源使用是遥测,用中性事件信封落 Storage ledger.usage;两者只统一读面,不复制真相。 |
| [`verification-plane.md`](verification-plane.md) | 系统怎么知道自己没坏:一条『声明契约↔现实漂移即编译失败』的主线贯穿五档——按 paths 触发的十道模块闸、把人手抄第二遍改成生成器 + --check、跟代码同目录的离线 selftest、e2e 的功能断言层/旅程层/全景层三层、以及发布侧的构造式白名单;默认档位不花钱 |
<!-- DOC-INDEX:END -->

## 命根子

- **活代码锚点**：每篇挂 ≥3 个仓根相对的 `路径:行号`，CI 解析。挂不住锚点的章节没有地面真相。
- **一篇 canon 一根枝**：枝干归属由目录决定，章节不能自称属于别处。
- **预算只降不升**：新增一篇必须合并或删除一篇。

漂移的设计文档比没有更糟——它给的是假信心。以上三条由 `project/documents/ops/validate-adr.py` 守。
