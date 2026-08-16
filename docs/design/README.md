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

> 待建。

### 3-surfaces/ — 人与 agent 怎么触达系统

> 待建。

### 4-distribution/ — 这些面怎么装到各个 Agent 生态里去

> 待建。

### 5-storage/ — 真相住在哪、由谁保管、怎么恢复

> 待建。

### 6-infra/ — 系统跑在什么之上

> 待建。

### 7-selfcheck/ — 系统怎么知道自己没坏、谁来管它

> 待建。

### 未归枝(58 篇,待消化)

> 这些章节还没有进入任何一根枝干。它们不是现状的一部分,只是尚未重写完。

| 文件 | 摘要 |
|---|---|
| [`agent-interface-compilation.md`](agent-interface-compilation.md) | 已实施的 Agent 接口编译架构：Domain 语义面、Brain MCP 机器面、Agent Profile 身份面与 Distribution 安装面，以及安装事务、验证门和迁移证据。 |
| [`agent-interface-release-lifecycle.md`](agent-interface-release-lifecycle.md) | Domain 持业务语义，Brain MCP 与 Agent Profile 从同一 DomainSurface 平级编译机器面和身份面，Distribution 以同源摘要 join 后适配各 Hand；本文固定从事实变化到用户端收敛的生成、触发和原子发布边界。 |
| [`agent-relay.md`](agent-relay.md) | Action Chat 经 Panel→Brain relay 到固定 oc-cockpit Hermes backend。Gateway /events 实际是一次性消费 SSE queue且无 cursor；Brain 是唯一消费者，以有界 journal 分配单调 seq/cursor供 Panel 轮询和浏览器重放。approval/clarify/steer/queue 复用 Hermes 原生原语，Panel 只把 MCP 轮询投成浏览器 SSE。 |
| [`ask-command.md`](ask-command.md) | 落地之前推敲一个想法：先读 Project Intent 判断是否符合项目内部 larger picture，再以业务 Goal、WorkItem、Memory、repo 补证据；枚举隐含前提并按返工代价排分歧点。主产物是 agent prompt，只有会改变决策的内容才进入；Ask 零存储。视角维分自己换/召集两档，议事面 `/ask discuss` 同步跑、不落卡。 |
| [`automation-runner.md`](automation-runner.md) | 目标形态是一套顶层、hand-neutral OC Runner Core：Resident Agent、cron 与 webhook 只向 Brain 产生标准 WorkItem/Card；Runner 按容量领取租约并以隔离 Worker 执行；Hermes、Claude Code、Codex 只作为可插拔 ACP Driver。源码从 Team 物化器抽离，但 oc run、bundle 分发与本机登录态复用契约保持不变。 |
| [`brain-home.md`](brain-home.md) | Hermes 是 OC 的常驻 provider/Hand，不是 Brain 或业务数据之家；其原生 HERMES_HOME 物理纳入 OC_STORAGE_ROOT/providers/hermes/home，由 Storage 管位置、contract、备份与恢复，Hermes 继续拥有 config/cron/session/private-memory/profile 语义。OC DB、Memory、Backlog、Project 与 Desk 均在 sibling stores，Agent/WebUI 只挂 provider 子树。 |
| [`brain-mcp-architecture.md`](brain-mcp-architecture.md) | brain-mcp 是按域组织的控制中心:domain 拥有业务不变量,usecase 编排跨域次序,kernel 提供身份/出境/Storage 端口,app 是组装根;Backlog + oc.db 是执行面,Hermes 只保留 Gateway/cron/Provider 适配。 |
| [`capability-map.md`](capability-map.md) | OC 的主干是交互手与座舱、Brain 控制中心、业务域、Storage 托管底座四层;Provider、Context、Identity、Observability 是横切边界,不再把 Hermes 当成系统母体。 |
| [`cockpit-bot.md`](cockpit-bot.md) | 座舱当前态:Panel 本地 Function Calling 编排器已退役；A 原生确定性操作直接进 Brain，B Action Chat 经 relay 到固定 oc-cockpit Hermes backend。B 只消费 roster 精确白名单中的 Brain typed tools，业务写在同一 Chat 内通过 WebUI 同构的 clarify/approval HITL 后执行，没有 B→A。 |
| [`cockpit-layout.md`](cockpit-layout.md) | cockpit/ 的模块骨架:contract/shared 是公共契约(含由 brain 生成的三份闭集:面/看板动作/审批 mutation),panel 与 gateway 是两个独立进程按受众分(创始人浏览器 vs 任意机器上的手),web 是 oneshot 构建产物交 nginx 发;人只写 one-creator,机器把 cockpit/ 子树单向投影到公网仓,公网机 ff-only pull |
| [`cockpit-operations-hermes-backend.md`](cockpit-operations-hermes-backend.md) | Cockpit 对同一份 OC 业务真相提供两种独立入口:A 是原生页面/表单经 Panel→Brain 直接确定性操作,B 是 Action Tab 经 Agent Relay 交给常驻 Hermes 理解和执行;B 若调用写工具,直接复用 Hermes WebUI 的 run 内 HITL approval 卡,确认后原 run 继续调用 Brain。没有 B→A、mutation draft 或第二套表单协议。 |
| [`code-comment-convention.md`](code-comment-convention.md) | 代码注释只记终态,不记历史:ADR 号与日期戳不进源码(它们在 docs/adr/ 与 git blame 里已有家),约束改写成祈使句现在时,复述设计文档的压成一行指针,会漂移的事实改成断言。全仓统一英文,注释预算硬约束,增量由 CI 守。 |
| [`command-surface.md`](command-surface.md) | 命令面 — 编译列(/ask · /result)× 收敛列(/do · /next)· Kanban/ACP 薄胶水 |
| [`content-intel.md`](content-intel.md) | 内容情报流水线 — 原始case · extract · oc-content-intel · 三入口 · 视频分析 |
| [`context-interface.md`](context-interface.md) | Context 是 Goal、Project、WorkItem 的 required member；实例只持久化 ContextConfig，运行句柄只进入 ContextEnvironment，ContextPack 由各 owner Context Protocol 经唯一 application compiler 确定性生成。顶层 Context 公民、聚合读面与 carrier catalog 已退役。 |
| [`context-layers.md`](context-layers.md) | Context 不再维护全局 carrier 表；每个宿主 ContextProtocol 声明 typed Source/Sink/Channel，ContextEnvironment 提供认证现场，Disclosure 决定能力和内容如何进入接收方。 |
| [`context-plane.md`](context-plane.md) | Context Plane 由宿主 ContextProtocol、按需 owner Resources 和 application SessionEnvelope 组成；WorkItem 生命周期负责单期沉淀，Memory 等 owner 负责长期沉淀，A2A 负责协作传递。 |
| [`control-plane.md`](control-plane.md) | Brain MCP 负责认证、persona 能力面、跨域用例次序与补偿；业务事实和正文归 owner，所有结构化运行态写中央 Object DB，Card/DAG 写 Backlog。Context 只经宿主 compiler/Resources 进入 Session。 |
| [`cron-runner-placement.md`](cron-runner-placement.md) | Hermes cron 只保留确定性触发与 Provider 本地维护；业务流程幂等地产生 mode-a WorkItem。Brain 复用 Team Role、WorkItem policy、runner_node 心跳和 work_lease，在服务端选择原生 Hand 或显式 fallback，心跳只影响新租约，不迁移在飞任务。 |
| [`dify-integration.md`](dify-integration.md) | Dify 集成 — 叶子引擎(workflow-as-MCP)· 信任区双实例隔离 · idea-factory 联动 |
| [`disclosure-plane.md`](disclosure-plane.md) | 语义发现、可调用线协议、Agent 身份说明和目标入口分四层披露；授权与数据可见性保持正交。 |
| [`external-layout.md`](external-layout.md) | external/ 是『第三方·预构建/只配置』这个桶,内部按执行层功能角色切六个功能区(cli/mcp/router/gateway/connectors/notebook);分区判据是『跟谁同生共死』而非『谁写的』,所以自研薄 glue 也住功能区内;同一角色永远同一区、具体实现随时可换 |
| [`founder-ambient.md`](founder-ambient.md) | founder-ambient 是两个孪生主体(创始人 / OC 系统)的事实底座:声明式 markdown,无 schema、无采集管线、无端点;数据层只记录,推理只允许在消费层(角色)发生,只读挂载让这条边界在文件系统上兑现 |
| [`hand-oc-contact-surface.md`](hand-oc-contact-surface.md) | OC 对手的接触面按渐进式暴露组织:常驻只留入口,内容在需要时进入 context,给人看的状态走 statusline 而不塞进 agent context;MCP 薄面是清单收窄不是权限收窄 |
| [`idp-standards-layer.md`](idp-standards-layer.md) | IDP 标准层 + records 标准 — 装 vs 跑分层、记录六类+工作面、生命周期与 canon 仲裁、skill/契约/review 三分、分发模型 |
| [`info-interaction-gateway.md`](info-interaction-gateway.md) | B线工具枢纽 — 三客户端共指一端点 · L1/L2 · agentgateway · 扁平+前缀 |
| [`info-interaction-inbound.md`](info-interaction-inbound.md) | A线入站 — 原生 adapter · 单写者总线 · 连接器(原生/LangBot/RSSHub) |
| [`info-interaction-officer.md`](info-interaction-officer.md) | 信息交互官 — charter · 四步职责 · 门 · 物化与 active profile 绑定 |
| [`info-interaction.md`](info-interaction.md) | 外部信息交互 — 总览(A/B双线 · 种类×方向 · L1/L2/L3 · 三角色) |
| [`infra-ontology.md`](infra-ontology.md) | infra 曾是三张平表,用 layer×area×category×domain 四根重叠分类轴替类型系统干活(实测 category 89% 取同一个值、19% 的组件没有真检查、9 份重复的恢复散文)。现落地的设计不是切更多类型——45 个对象上那是纯成本——而是把关系和断言从属性里拿出来:三张节点表一个字节不动,六种边由 api.edges() 全部派生(其中 backed_by 与 checked_via 此前完全不可见),断言升为 Expectation 公民(一个节点终于能挂多条检查),规程升为 Procedure 公民(produces − 现状 = 你还差什么,exemplar 差集恒为空是它的自校验),agent 面按 ADR 0114 只有一个 infra_query。零写口(ADR 0104)不变 |
| [`install-architecture.md`](install-architecture.md) | Agent 接口安装与分发架构 — Distribution v2 与 oc 动词 |
| [`interaction-alignment.md`](interaction-alignment.md) | Hermes/Claude Code/Codex 是平级 Hand；Hermes 另具 Resident Agent Provider lifecycle。所有持久业务读写统一经 Brain MCP，Provider Home 只保留原生运行态。 |
| [`l2-platforms.md`](l2-platforms.md) | L2 通用平台 — 特性与约束(可投影/可移植性模型) |
| [`learning-lines.md`](learning-lines.md) | 学习这条线(大白话版):统一入口,多落点,一个能力资源中心 |
| [`learning-loop.md`](learning-loop.md) | 学习回流 — reflux v2(记忆按项目共享 / skill 按职责私有)+ 学习漏斗观测(ADR 0056) |
| [`memory-plane.md`](memory-plane.md) | OC 的中心正文层由 Storage Catalog 定址：project.memory 存项目长期记忆，work.unit 存单期 Context/Backlog/产出，memory.global 存跨项目精选事实。owner 记归属，project.members 判 visibility；手侧只有可丢弃 cache，写回经 Brain MCP。Hermes private memories 是独立 provider authority，不与 OC Memory 双写。 |
| [`onboarding.md`](onboarding.md) | 接入与初始化 — oc join/sync 与项目锚 |
| [`per-project-home.md`](per-project-home.md) | 项目声明、中心运行数据、项目代码与手侧缓存四者分层:声明住 one-creator repo,运行数据由 Storage 按 project 托管,工作交付住项目 repo,手侧 .oc 只是可弃物化。 |
| [`platform-projection.md`](platform-projection.md) | 多 Hand 平台投影 — Distribution target adapter |
| [`repo-topology.md`](repo-topology.md) | OC 的源码/声明、中心 durable authority、个人 Notebook 与任意文件快照有意分开：one-creator 是产品与声明仓，OC_STORAGE_ROOT/durable/git 是只向远端推送的中心数据仓，oc-notebook-bus 是独立双向个人知识库；Desk 与 Hermes Provider Home 不建 Git，分别走全量/白名单 snapshot。分仓判据仍是分发面、敏感度、写入模型与恢复故障域。 |
| [`resource-model.md`](resource-model.md) | 资源模型 — 底座/资源/profile 三层 · profile 自包含分发 · 两使用模式(A严/B松) |
| [`result-command.md`](result-command.md) | 链路上每一份摘要的接收者都是 agent,人是在偷听;/result 是唯一一份写给人的:以人当初写下的关注点为轴逐条给 met/shifted/broken/new 四态判定,其余黑盒;听得懂靠词汇约束(主语必须是用户原词)而非祈使;broken 上浮成 /next 第 5 类,是问错问题在执行期唯一的现形机会 |
| [`runtime-storage-plane.md`](runtime-storage-plane.md) | 所有生产 WorkItem/Record/Session/lease/event/execution/node 状态统一位于中央 Object DB；Card/DAG 正文位于 durable Work Unit Backlog。旧 principal DB/export 只作 recovery evidence，normal runtime 不能解析。 |
| [`semantic-handbook.md`](semantic-handbook.md) | Brain 持有 Bot MCP surface 与核心语义投影，Panel 按 principal/页面/意图编译 Function Manifest 并运行 tool loop，Web 只执行 UI Effect；读写均复用 authority，完成必须有 Observation/Receipt |
| [`storage-plane.md`](storage-plane.md) | Storage Catalog v2 统一物理地址、backend、custody 与 recovery；中央 Object DB 是结构化业务/运行 authority，durable Git、Desk、Notebook 与 Provider Home 各按 owner 恢复，legacy principal DB 与 exports 永不成为正常读面。 |
| [`system-directory-functional-view.md`](system-directory-functional-view.md) | 源码按 Domain 真相、Brain/Agent Profile 双投影、Distribution 交付和独立运行底座分组；生产数据始终位于仓外 Storage。 |
| [`system-model.md`](system-model.md) | OC 同时用四层依赖、六根功能轴、两根工作轴和四根执行轴描述系统。Hermes 是常驻 Hand，顶层 Runner 是 hand-neutral 的自动执行 Supervisor，Backlog+oc.db 仍是本地执行 authority，Storage 只统一 custody。 |
| [`system-topology.md`](system-topology.md) | 系统由五层异构生命周期组成：宿主、常驻栈、容器内动态、跨机节点、Storage/外部数据。L1 现包含默认关闭、与 Hermes Resident 独立生命周期的 oc-runner-hermes；Hermes 仍只是常驻 provider/Hand。 |
| [`team-core-protocol.md`](team-core-protocol.md) | Team Core Protocol — Business Role、经验资源与 Hand 适用性 |
| [`team-layout.md`](team-layout.md) | Team 保留 Business Role、Skill、Resource、Binding 与 Hand；System Profile、command、hook、安装和分发均由上层模块所有。 |
| [`team-meta-model.md`](team-meta-model.md) | Team 元模型 — Business Role、资源绑定与 Hand 适用范围 |
| [`team-portal-ui.md`](team-portal-ui.md) | Team 资源管理总门户 UI(从 0 重设计 · resource-centric · webui Team tab) |
| [`team-roster.md`](team-roster.md) | 团队 — team-as-code 与 Business Role×Hand 模型 |
| [`team-suggestions.md`](team-suggestions.md) | team-builder 定期检查 roster/边界/装备/scope/执行，建议写 Storage team.operations，座舱只读浮现；机器不自动改 Team truth，定时 Workflow 经统一 Backlog graph writer 执行。 |
| [`tenancy.md`](tenancy.md) | Principal、Role、Hand/Provider、Project 四轴正交；结构化运行态集中在中央 Object DB 并以 owner_ref 行级隔离，Desk 按 principal 物理分区，Project Memory/Work Unit 按 project 布局。旧 principal DB 仅为 recovery evidence。 |
| [`top-level-module-architecture.md`](top-level-module-architecture.md) | OC 顶层代码按三层组织：各 Domain 持有事实与操作语义；brain-mcp 与 agent-profile 平级地投影机器可调用面和 Agent 身份面；distribution 只消费两者的公开制品并适配 Claude Code、Codex、Cursor、Hermes 等 Hand。Team 保持 Role/Skill/Resource/selector/binding/hand 核心抽象，System Profile 不再绕经 Team。 |
| [`usage-telemetry.md`](usage-telemetry.md) | Role 使用是派卡交易,从 Execution 联邦读;资源使用是遥测,用中性事件信封落 Storage ledger.usage;两者只统一读面,不复制真相。 |
| [`verification-plane.md`](verification-plane.md) | 系统怎么知道自己没坏:一条『声明契约↔现实漂移即编译失败』的主线贯穿五档——按 paths 触发的十道模块闸、把人手抄第二遍改成生成器 + --check、跟代码同目录的离线 selftest、e2e 的功能断言层/旅程层/全景层三层、以及发布侧的构造式白名单;默认档位不花钱 |
<!-- DOC-INDEX:END -->

## 命根子

- **活代码锚点**：每篇挂 ≥3 个仓根相对的 `路径:行号`，CI 解析。挂不住锚点的章节没有地面真相。
- **一篇 canon 一根枝**：枝干归属由目录决定，章节不能自称属于别处。
- **预算只降不升**：新增一篇必须合并或删除一篇。

漂移的设计文档比没有更糟——它给的是假信心。以上三条由 `project/documents/ops/validate-adr.py` 守。
