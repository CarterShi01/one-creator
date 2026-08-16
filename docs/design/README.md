---
doc: design-index
title: "OC 设计文档体系 — 当前状态单一真相源 + ADR↔章节 provenance 机制"
status: current
last_reconciled: "2026-08-13"
---

# OC 设计文档(`docs/design/`)

> **这里是 OC 当前状态的单一真相源。** 想知道"系统现在怎么设计的" → 读这里,**不用读几十篇 ADR**。
> 由 ADR-0022 确立(机制见下)。
>
> **OC 是什么(一句话)**:超级个体的上下文操作系统 —— 一层薄 glue，把接入与可换的 Hand、
> Brain MCP 控制中心、业务一级公民和 Storage Custody 缝成一个能复利放大、永不锁死的系统。
> Hermes 是平级 Hand + 常驻 Gateway/外部事件/cron Provider，不是系统母体。完整定义见
> [`system-model.md`](system-model.md)。

## 四层真相(别混)

| 工件 | 是什么 | 生命周期 | 回答 | 类比 |
|---|---|---|---|---|
| **代码** | 行为的地面真相 | 持续 | 系统**实际**怎么跑 | 运行态 |
| **设计文档**(本目录) | 当前状态的**精选整合** | 持续编辑、永远最新 | 系统**现在**怎么设计的(+为什么) | `git` 工作树 HEAD |
| **ADR**(`docs/adr/`) | 一次决策的**不可变增量** | append-only,定稿不改(只 supersede) | **当时**为什么这么决定 | `git log` |
| **调研档**(`docs/research/`) | 深度背景:调研快照 + 设计深挖 | 归档、加 banner、**无权威性** | **怎么调研出来的 / 更深论证** | 旧分支/草稿 |

**ADR 是 diff,设计文档是积分(HEAD)。** ADR 喂设计文档、**不生成**它——一堆决策增量(含被 supersede 的)拼不出连贯的当前状态,所以设计文档**人工精选维护**,机制只保证"纪律 + 一致性",不是生成器。

**第四层 = 调研档(ADR-0027)。** 一次性调研/设计快照既非现状也非决策,若散在 `docs/` 顶层会**锚定**思考。纪律:它们住 [`../research/`](../research/) + 顶部 banner + **不当 live 约束**;现状只在本目录。区别于"活参考"(仍在 shop 的菜单 / 仍成立的机制规范,留 `docs/` 顶层带「活参考」头,如 `team-references` / `hermes-orchestration-mechanics`)—— 活参考是工具,调研档是历史。

> **机器守(ADR-0028)**:调研档的去锚定不再靠人记得——`validate-adr.py` + CI 强制每篇调研档正文首部带去锚定 banner(`⚠️ 历史调研档` / `📐 设计深挖`),漏贴即红;调研档是 `adr/` 记录标准的**第三个被校验的工件类型**(present 时才校验,不预铺空目录)。三类工件(design 现状 / ADR 决策 / research 调研)现在一致由同一道 validator + CI 守同一条铁律:**现状只在 `docs/design/`**。

## 章节(chapters)

> ★索引自动生成★(`gen-design-index.py`,勿手编本表)= 各章 frontmatter 的投影(title/summary/status/canon)。
> 持 `canon` 的是该抽象域的 canonical(单一真相源);缩进行 `↳` 是同域附属(`canon_ref`,各持不同轴)。
> `🟡draft` = 在写/提案;无标记 = current。改章节 frontmatter 后跑 `gen-design-index.py docs/design` 刷新(CI 守 diff)。

<!-- DOC-INDEX:START (auto, gen-design-index.py) -->
### 1-citizens/ — 系统里有哪些一级公民,各自是什么、怎么活

> 待建。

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

### 未归枝(69 篇,待消化)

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
| [`card-sources.md`](card-sources.md) | OC Card authority 只有 Storage work.unit 内 Backlog markdown；WorkItem root、手侧规划与显式写卡均经 Brain 的 Backlog 单写链，board_ref 与 work_ref 同构为 <project>/<unit>。Workflow 作为独立卡源已随 ADR 0116 退役。 |
| [`citizen-object-model.md`](citizen-object-model.md) | 一级公民以 typed model/definition 表达事实，以 Manager 表达操作，经 DomainSurface v2 同时投影到 Brain wire 与 Agent System Profile。 |
| [`cockpit-bot.md`](cockpit-bot.md) | 座舱当前态:Panel 本地 Function Calling 编排器已退役；A 原生确定性操作直接进 Brain，B Action Chat 经 relay 到固定 oc-cockpit Hermes backend。B 只消费 roster 精确白名单中的 Brain typed tools，业务写在同一 Chat 内通过 WebUI 同构的 clarify/approval HITL 后执行，没有 B→A。 |
| [`cockpit-layout.md`](cockpit-layout.md) | cockpit/ 的模块骨架:contract/shared 是公共契约(含由 brain 生成的三份闭集:面/看板动作/审批 mutation),panel 与 gateway 是两个独立进程按受众分(创始人浏览器 vs 任意机器上的手),web 是 oneshot 构建产物交 nginx 发;人只写 one-creator,机器把 cockpit/ 子树单向投影到公网仓,公网机 ff-only pull |
| [`cockpit-operations-hermes-backend.md`](cockpit-operations-hermes-backend.md) | Cockpit 对同一份 OC 业务真相提供两种独立入口:A 是原生页面/表单经 Panel→Brain 直接确定性操作,B 是 Action Tab 经 Agent Relay 交给常驻 Hermes 理解和执行;B 若调用写工具,直接复用 Hermes WebUI 的 run 内 HITL approval 卡,确认后原 run 继续调用 Brain。没有 B→A、mutation draft 或第二套表单协议。 |
| [`code-comment-convention.md`](code-comment-convention.md) | 代码注释只记终态,不记历史:ADR 号与日期戳不进源码(它们在 docs/adr/ 与 git blame 里已有家),约束改写成祈使句现在时,复述设计文档的压成一行指针,会漂移的事实改成断言。全仓统一英文,注释预算硬约束,增量由 CI 守。 |
| [`command-surface.md`](command-surface.md) | 命令面 — 编译列(/ask · /result)× 收敛列(/do · /next)· Kanban/ACP 薄胶水 |
| [`concept-hierarchy.md`](concept-hierarchy.md) | OC 顶层概念的单一真相源:使命/领域/目标/项目/WorkItem 五海拔 + 消息与记忆两横切；Project Intent 是 Project 内部规范图，不新增业务海拔；WorkItem 是业务改变与共享 Context 的最小持久单元。 |
| [`content-intel.md`](content-intel.md) | 内容情报流水线 — 原始case · extract · oc-content-intel · 三入口 · 视频分析 |
| [`context-interface.md`](context-interface.md) | Context 是 Goal、Project、WorkItem 的 required member；实例只持久化 ContextConfig，运行句柄只进入 ContextEnvironment，ContextPack 由各 owner Context Protocol 经唯一 application compiler 确定性生成。顶层 Context 公民、聚合读面与 carrier catalog 已退役。 |
| [`context-layers.md`](context-layers.md) | Context 不再维护全局 carrier 表；每个宿主 ContextProtocol 声明 typed Source/Sink/Channel，ContextEnvironment 提供认证现场，Disclosure 决定能力和内容如何进入接收方。 |
| [`context-plane.md`](context-plane.md) | Context Plane 由宿主 ContextProtocol、按需 owner Resources 和 application SessionEnvelope 组成；WorkItem 生命周期负责单期沉淀，Memory 等 owner 负责长期沉淀，A2A 负责协作传递。 |
| [`control-plane.md`](control-plane.md) | Brain MCP 负责认证、persona 能力面、跨域用例次序与补偿；业务事实和正文归 owner，所有结构化运行态写中央 Object DB，Card/DAG 写 Backlog。Context 只经宿主 compiler/Resources 进入 Session。 |
| [`cron-runner-placement.md`](cron-runner-placement.md) | Hermes cron 只保留确定性触发与 Provider 本地维护；业务流程幂等地产生 mode-a WorkItem。Brain 复用 Team Role、WorkItem policy、runner_node 心跳和 work_lease，在服务端选择原生 Hand 或显式 fallback，心跳只影响新租约，不迁移在飞任务。 |
| [`declaration-modules.md`](declaration-modules.md) | Domain 不再强制 core/api/materialize/ops 四段同构；统一的是 Manager、DomainDefinition、DomainSurface 与校验契约。 |
| [`dify-integration.md`](dify-integration.md) | Dify 集成 — 叶子引擎(workflow-as-MCP)· 信任区双实例隔离 · idea-factory 联动 |
| [`disclosure-plane.md`](disclosure-plane.md) | 语义发现、可调用线协议、Agent 身份说明和目标入口分四层披露；授权与数据可见性保持正交。 |
| [`domain-resource-protocol.md`](domain-resource-protocol.md) | 一级公民通过公共 Manager 协议发布 DomainSurface；Brain 与 Agent Profile 分别反射 wire 和 System Profile。 |
| [`execution-model.md`](execution-model.md) | 执行模型 — Backlog 卡 + oc.db 定序 · profile worker · 拉模型外部手 |
| [`external-layout.md`](external-layout.md) | external/ 是『第三方·预构建/只配置』这个桶,内部按执行层功能角色切六个功能区(cli/mcp/router/gateway/connectors/notebook);分区判据是『跟谁同生共死』而非『谁写的』,所以自研薄 glue 也住功能区内;同一角色永远同一区、具体实现随时可换 |
| [`founder-ambient.md`](founder-ambient.md) | founder-ambient 是两个孪生主体(创始人 / OC 系统)的事实底座:声明式 markdown,无 schema、无采集管线、无端点;数据层只记录,推理只允许在消费层(角色)发生,只读挂载让这条边界在文件系统上兑现 |
| [`goal-attention-layer.md`](goal-attention-layer.md) | 第五频道「目标」的声明层:areas.yaml(永不结束·持配额)与 goals.yaml(有终点·持 horizon)两张表 · 项目归属唯一使错配度不再均分 · 阈值与基准 · FocusFrame 降为派生 |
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
| [`project-declaration-layer.md`](project-declaration-layer.md) | Project as-code 声明经单向编译进入中央 Object DB；Project Model/Manager 是结构化接口，Project owner Resources 提供 repo documents，运行 Work Unit/Memory 位于 Storage，Hand 物化始终可弃。 |
| [`project-intent.md`](project-intent.md) | Goal 是业务上游，Project Intent 是项目内部 larger picture；五类节点、五类 typed links、CAS 生命周期、Ask 编译视图与 propose-only Dream 共用一个纯推理核，Brain MCP 是唯一写入口，存储只留注入端口。 |
| [`repo-topology.md`](repo-topology.md) | OC 的源码/声明、中心 durable authority、个人 Notebook 与任意文件快照有意分开：one-creator 是产品与声明仓，OC_STORAGE_ROOT/durable/git 是只向远端推送的中心数据仓，oc-notebook-bus 是独立双向个人知识库；Desk 与 Hermes Provider Home 不建 Git，分别走全量/白名单 snapshot。分仓判据仍是分发面、敏感度、写入模型与恢复故障域。 |
| [`resource-model.md`](resource-model.md) | 资源模型 — 底座/资源/profile 三层 · profile 自包含分发 · 两使用模式(A严/B松) |
| [`result-command.md`](result-command.md) | 链路上每一份摘要的接收者都是 agent,人是在偷听;/result 是唯一一份写给人的:以人当初写下的关注点为轴逐条给 met/shifted/broken/new 四态判定,其余黑盒;听得懂靠词汇约束(主语必须是用户原词)而非祈使;broken 上浮成 /next 第 5 类,是问错问题在执行期唯一的现形机会 |
| [`runtime-storage-plane.md`](runtime-storage-plane.md) | 所有生产 WorkItem/Record/Session/lease/event/execution/node 状态统一位于中央 Object DB；Card/DAG 正文位于 durable Work Unit Backlog。旧 principal DB/export 只作 recovery evidence，normal runtime 不能解析。 |
| [`semantic-handbook.md`](semantic-handbook.md) | Brain 持有 Bot MCP surface 与核心语义投影，Panel 按 principal/页面/意图编译 Function Manifest 并运行 tool loop，Web 只执行 UI Effect；读写均复用 authority，完成必须有 Observation/Receipt |
| [`storage-plane.md`](storage-plane.md) | Storage Catalog v2 统一物理地址、backend、custody 与 recovery；中央 Object DB 是结构化业务/运行 authority，durable Git、Desk、Notebook 与 Provider Home 各按 owner 恢复，legacy principal DB 与 exports 永不成为正常读面。 |
| [`system-directory-functional-view.md`](system-directory-functional-view.md) | 源码按 Domain 真相、Brain/Agent Profile 双投影、Distribution 交付和独立运行底座分组；生产数据始终位于仓外 Storage。 |
| [`system-model.md`](system-model.md) | OC 同时用四层依赖、六根功能轴、两根工作轴和四根执行轴描述系统。Hermes 是常驻 Hand，顶层 Runner 是 hand-neutral 的自动执行 Supervisor，Backlog+oc.db 仍是本地执行 authority，Storage 只统一 custody。 |
| [`system-topology.md`](system-topology.md) | 系统由五层异构生命周期组成：宿主、常驻栈、容器内动态、跨机节点、Storage/外部数据。L1 现包含默认关闭、与 Hermes Resident 独立生命周期的 oc-runner-hermes；Hermes 仍只是常驻 provider/Hand。 |
| [`task-plane.md`](task-plane.md) | 迁移指针:WorkItem/Task/Run/Workflow/A2A 的 current 边界见 workitem-execution.md;本页不再拥有 canon。 |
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
| [`workitem-execution.md`](workitem-execution.md) | WorkItem 管完整业务改变和整体验收；中央 Object DB 持 WorkItem/Record/lease/event/execution，Storage Work Unit 持 Context/Artifact/Backlog Card DAG。Runner/Provider 只执行，不拥有业务状态。 |
<!-- DOC-INDEX:END -->

> 待建章节:deploy/触达(ADR 0018)。

## 机制:ADR 怎么指导设计文档更新(ADR-0022)

**双向 provenance 链路 + 一条 CI 不变量:**

1. **ADR frontmatter** 加 `design_refs: [<章节文件名 stem>]` —— 这篇 ADR 改了哪些设计章节(如 `design_refs: ["system-model"]`)。
2. **设计章节 frontmatter** 加 `adrs: [<adr-id>]` —— 这章由哪些 ADR 塑造(如 `adrs: ["0020", "0021"]`)。
3. **CI 双向校验**(`validate-adr.py`,复用 supersede 链同款不变式范式):
   - 正向:每篇 **`accepted`** ADR 的 `design_refs` 指向的章节**必须存在**,且该章节 `adrs` **必须回指这篇 ADR**。→ accept 一篇 ADR 却没更新对应章节 = **CI 红**(这就是"ADR 强制驱动设计文档更新")。
   - 反向:每个章节 `adrs` 里的 id **必须是真 ADR**(防 provenance 笔误)。

**纪律(写进 ADR-0022)**:一篇 ADR 进 `accepted` 的那个 PR,**必须同时更新它 `design_refs` 的章节**;`design_refs` 对存量 ADR 可选(不强制回填 21 篇),对新 accepted ADR 是约定。

### 设计文档 = 记录标准的第一类半边(ADR-0026)

设计文档不只是 ADR provenance 的"另一端",它和 ADR 是**一对、同一标准管**(`adr/`:决策 diff + 设计 integral):

- **schema**:章节 frontmatter 合 `project/documents/schemas/design-doc.schema.json`(`doc` ∈ {design, design-index}、`title`、`adrs`、`last_reconciled`);`validate-adr.py` 强制(CI 守)。`design-index` 仅本 README 用,普通章节用 `design`。
- **install**:`project/documents/materialize/install-project-documents.sh <project>` **同时 scaffold**
  `docs/design/`(本体系索引种子 + `design-chapter-template.md` 章节模板)和 `docs/adr/`——装一次两半齐备。
- **不生成**:设计索引/章节**人工精选维护**(integral 拼不出);机制只保证 schema + 双向 provenance + 漂移纪律(`last_reconciled`)。ADR 索引/横幅才由 `gen-adr-index.py` 生成。

## 不要混:决策 / 当前状态 / 学习 / 记忆(四工件定位)

OC 里几个东西都碰"项目知识",看似重叠,定位其实正交。判据靠**两条轴:受众(人 vs agent)+ 内容性质(审慎决策 vs 涌现学习)**。

| 工件 | 受众 | 内容 | 生命周期 | 住哪 |
|---|---|---|---|---|
| **ADR**(`docs/adr/`) | **人** | **审慎的架构决策**(有选项+取舍+论证) | 不可变、append-only(supersede) | 项目 repo(随代码) |
| **设计文档**(本目录) | **人** | **当前状态**(系统现在怎么设计的) | 可变、永远最新(HEAD) | 项目 repo |
| **项目记忆**(`memory://project/<slug>/…`) | **所有获授权 Hand/agent** | 项目长期事实、经验与指针 | 累积 | Storage `project.memory` |
| **OC 全局记忆**(`memory://global/…`) | **所有获授权 Hand/agent** | 跨项目精选事实与指针 | 精选、有界 | Storage `memory.global` |
| **Hermes 私有记忆**(`provider.hermes.home/memories`) | **Hermes Provider** | Provider 人格、会话注入与私有学习 | Provider policy | Storage 托管的 Provider Home |

> **reflux** 不是存储,是把 Hand 执行学到的东西分流到 OC Memory、项目材料或 Team draft 的管道。

**判据**:有"选项+取舍+论证"→ **ADR**;只是个该记住的事实/教训 → **Memory**(经 reflux)。
**联邦原则**(CLAUDE.md):project 级关键决策 → repo(随代码);OC Memory 放高层事实 + **指针，引用而不吞并**。
**重叠红线**:reflux 别去收"审慎决策"(那是 ADR 的活);ADR 别去装"当前状态参考"(那是设计文档的活,否则 ADR 会过期说谎)。

### ⚠️ 去锚定:ADR 是档案,不是推理上下文(ADR-0023)

**推理 OC 的现状/下一步,从 `docs/design/`(本目录,当前状态)出发,不从 ADR 堆出发。** ADR 是**按需查的决策档案**——只在你明确问"当年为什么这么定"时才翻。把 22 篇 ADR 当 live 约束喂给 LLM = **锚定**:过期决策会拽着你/LLM 捍卫旧架构、压住更好的新想法(ADR 当时对、今天未必)。所以:① ADR 不进默认上下文;② 过期 ADR 自动加大字"历史·不代表现行"banner;③ 退役一篇 ADR 是廉价的(`status: superseded` + 一行 `superseded_note`,不必写整篇 superseding ADR)。ADR 机制本身已**轻量化**(ADR-0023:必填只剩 id/title/status/date + 一句话 decision/why,去掉总误报的 supersede 双向 CI)。

**另:handbook**(`docs/handbook*`,未建)= "怎么用 / 怎么操作"(How-to);设计文档**不装**操作手册、**不装**决策辩论。

### README ↔ 设计文档:局部操作面 vs 系统解释(ADR-0030)

散落各目录的 **README** 和本目录(design)不是"留哪个"的竞品——它们在**两条正交轴**上:README 由**位置**定义(进某目录第一眼读的),design 由**内容类型+受众**定义(系统架构当前状态)。分工:

| | README(每目录) | 设计文档(本目录) |
|---|---|---|
| 是什么 | 该目录/组件的**局部操作面** | 系统级**架构解释**(唯一真相源) |
| 答 | 这是什么 · 怎么跑/开发 · 里面有啥 | 系统怎么设计 / 为什么(by concern) |
| Diátaxis | reference + how-to | explanation |
| 架构真相 | **不复述,持指针** | **拥有** |

**铁律(单一真相,DRY-for-docs)**:一个事实只活一处。README 涉及架构真相时**不复述、改持指针**——顶部一行 `🧭 架构/现状见 docs/design/<chapter>` + 机读标记 `<!-- design-ref: <stem> -->`;design 章节**不写** how-to(那是 README 的活)。`validate-adr.py` 校验带标记的 README 其指向章节存在(指针不悬空,opt-in)。**判据**:一句话"不管从哪个目录进来都成立、讲系统怎么塑造"→ design;"怎么操作/开发**这个**目录、有啥"→ README。

## 命根子:别让真相源变质

- **代码锚点(file:line)**:每章引代码位置,让"当前状态"可追到地面真相。
- **`last_reconciled`**:每章标上次和代码对齐的日期;旧结论过时**就地更新并标日期**。
- 漂移的设计文档比没有更糟(假信心)——这两条焊死。

---
*维护:每理清一条新功能/设计取舍 → 更新对应章节;每 accept 一篇带 `design_refs` 的 ADR → 更新它指向的章节(CI 守)。*
