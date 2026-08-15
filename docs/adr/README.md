# 决策记录(ADR)索引

> ★自动生成★(`project/documents/ops/gen-adr-index.py`),勿手编。新决策从 `adr-template.md` 起。

| # | 决策 | 状态 | 日期 | Deciders | 演化 |
|---|---|---|---|---|---|
| [0001](0001-record-architecture-decisions.md) | 用 ADR-as-code 记录本项目的架构决策 | ✅ accepted | 2026-06-09 | founder, architect |  |
| [0002](0002-recenter-on-claude-code-hermes-as-thinking-mcp-brain.md) | 中心移到 Claude Code;Hermes 变成在非 Anthropic LLM 上思考的 MCP 大脑 | ↩️ superseded | 2026-06-10 | founder, architect | → 0009 |
| [0003](0003-brain-mcp-exposure-tailnet-now-oauth-public-later.md) | brain-mcp 暴露与鉴权:现 tailnet-only,OAuth-public 为未来并存的第二模式 | ✅ accepted | 2026-06-10 | founder, architect |  |
| [0004](0004-project-centric-consistency-scope-axis.md) | 项目为核心的一致性:project = 唯一 scope 轴,roots 自动 + 显式覆盖 | ✅ accepted | 2026-06-10 | founder, architect |  |
| [0005](0005-oc-positioning-pluggable-personal-context-and-boundaries.md) | OC 定位:可插拔个人上下文层 + 三层归属边界;workspace 保留为 OC 自进化工作区(暂休眠) | ✅ accepted | 2026-06-10 | founder, architect |  |
| [0006](0006-leverage-loop-planning-entries-and-execution-feedback.md) | 杠杆环:plan 双入口(在场=CC/Max,离场=可插拔①/Opus-API)+ 主厨边做边写的看板回流 | ↩️ superseded | 2026-06-10 | founder, architect | → 0009 |
| [0007](0007-team-redesign-unified-capability-model-and-oc-connector.md) | team 从 0 重设计:统一 capability 模型(声明/发现/物化三层)+ OC 双身份(积攒者+链接者) | ↩️ superseded | 2026-06-10 | founder, architect | → 0016 |
| [0008](0008-nested-react-loops-inner-outer-boundary-and-control-plane-single-writer.md) | 动态系统的内外双环:内/外环边界契约 + 控制平面单写者(OC 独占外环)+ dispatcher 劈半 | ✅ accepted | 2026-06-11 | founder, architect |  |
| [0009](0009-hermes-centric-orchestration-external-hands-as-async-subagents.md) | 回到 Hermes 为中心:chat 即编排环、外部手=异步 subagent、MCP 退化为薄手层(修正 ADR 0002 过切) | ↩️ superseded | 2026-06-11 | founder, architect | → 0077 |
| [0010](0010-run-id-scoped-consistency-and-cancel-channel-for-external-hands.md) | 外部手的 run-id 作用域一致性 + cooperative cancel 通道(嫁接 Hermes 已解的 run-id 守卫) | ✅ accepted | 2026-06-11 | founder, architect |  |
| [0011](0011-hand-surface-narrowing-enforcement-and-semantic-overlap-boundary.md) | 在 CC/外部手上重建 Hermes 的三道执行收窄(窄能力·失明·一卡一作用域)= 把 0009 薄手从政策落成机制;及语义重叠不可机制根治的边界 | ↩️ superseded | 2026-06-11 | founder, architect | → 0091 |
| [0012](0012-team-boundary-by-deliverable-ownership-not-capability.md) | team 边界按『交付物所有权(owns/does_not)』切,不按能力 —— 让 OC 能切出不相交的卡 | ↩️ superseded | 2026-06-11 | founder, architect | → 0016 |
| [0013](0013-subagent-as-per-card-narrowing-unit-and-daily-operating-path.md) | subagent = CC 上 per-卡收窄单元(工具按 owns 最小授权,含内置工具)+ 日常操作路径(flat Max:driver CC + /work + role-subagent + hook 回写;并行用 in-session/Agent-Teams,避开 tmux+headless=③) | ✅ accepted | 2026-06-11 | founder, architect |  |
| [0014](0014-team-abstraction-simplification-catalog-assignment-split.md) | team 抽象简化:卸自治工厂遗骸 + 目录/分配分离(对齐一个脑·人驱动手·按 profile 打包) | ↩️ superseded | 2026-06-11 | founder, architect | → 0016 |
| [0015](0015-team-directory-reorg-and-role-flattening.md) | team 目录重组 + role 扁平化(catalog/roles/docs 分层 + 物化时生成样板,学 oh-my-codex) | ✅ accepted | 2026-06-11 | founder, architect |  |
| [0016](0016-radical-realignment-to-native-hermes.md) | 彻底对齐原生 Hermes:删自造 team/eval 抽象,角色=原生 profile,路由/评测/优化全交原生,唯一 OC 增量=external_bridge work | ✅ accepted | 2026-06-11 | founder, architect | 取代 ['0007', '0012', '0014'] |
| [0017](0017-team-ops-design-time-roster-governance.md) | team-ops = 设计时 roster 治理元层(测行为 vs 改设计:与 eval 正交,消费不重算) | ✅ accepted | 2026-06-12 | founder, architect |  |
| [0018](0018-mobile-cc-feishu-notify-vs-interactive-remote-drive.md) | 移动端操作 CC:飞书做免费通知+审批,交互式远程做编码驱动 | ✅ accepted | 2026-06-13 | founder, architect |  |
| [0019](0019-workflow-definition-declarative-orchestration-layer.md) | 工作流定义:OC 的声明式可复用编排模板层(workflow.yaml + 原生 swarm 泛化) | ↩️ superseded | 2026-06-13 | founder, architect | → 0116 |
| [0020](0020-interaction-plane-on-hand-control-plane-on-brain.md) | 交互面落手 / 控制面落脑:手(CC)升为主座舱、大脑 webui 降为仪表盘+审批;新增 plan_request/plan_commit 意图通道 + consult 咨询面 | ↩️ superseded | 2026-06-13 | founder, architect |  |
| [0021](0021-learning-plane-reflux-to-brain.md) | 学习面回流回脑:嘴在手上时,把记忆/skill/用户模型的喂养闭合回大脑(可移植),不让思维资产锁进 CC | ✅ accepted | 2026-06-13 | founder, architect |  |
| [0022](0022-design-doc-as-living-single-source-of-truth.md) | 设计文档作为当前状态单一真相源 + ADR↔章节双向 provenance(docs/design/) | ✅ accepted | 2026-06-15 | founder, architect |  |
| [0023](0023-adr-lightweight-archive-not-context.md) | ADR 轻量化 + 去锚定:ADR 降为按需查的决策档案,现状归设计文档 | ✅ accepted | 2026-06-15 |  |  |
| [0024](0024-skills-mcp-agents-federated-per-project-capability-bundle.md) | 能力三面(skill/MCP/agents)联邦分层:项目层落 hermes-home/projects/<slug>/,build 时统一激活,profile 守正交 | ↩️ superseded | 2026-06-15 | founder, architect | → 0039 |
| [0025](0025-team-management-as-chat-driven-agent-ops-profile.md) | 团队管理 = 对话式 agent-ops profile(team-ops 全生命链路的唯一入口) | ✅ accepted | 2026-06-16 | founder, architect |  |
| [0026](0026-design-docs-first-class-in-records-standard.md) | 设计文档纳入记录标准成第一类:install 同时 scaffold docs/design/ + schema/CI(决策 diff 与设计 integral 一对) | ✅ accepted | 2026-06-18 | founder, architect |  |
| [0027](0027-research-docs-as-fourth-tier-deanchored-archive.md) | 调研档 = 文档体系第四类:去锚定,归 docs/research/ | ✅ accepted | 2026-06-18 | founder, architect |  |
| [0028](0028-research-docs-machine-enforced-de-anchoring.md) | 调研档去锚定上机器牙:research-doc schema + banner-presence lint(L1→L3,补全 ADR-0027) | ✅ accepted | 2026-06-18 | founder, architect |  |
| [0029](0029-brain-mcp-three-layer-intent-api-vertical-slicing.md) | brain-mcp 严格三层 + 纵切意图 API:30 铺平工具 → 12 意图工具,两 persona 条件注册焊死失明 | ✅ accepted | 2026-06-18 | founder, architect |  |
| [0030](0030-readme-vs-design-doc-governance.md) | README ↔ 设计文档 治理:README=局部操作面(reference+how-to+指针)/ design=系统解释;单一真相 + 顶部指针约定 + 指针完整性校验 | ✅ accepted | 2026-06-18 | founder, architect |  |
| [0031](0031-workflow-engine-build-vs-buy.md) | workflow 引擎 build-vs-buy:留薄声明层 workflow.py 编排 profile,不上 n8n/外部引擎(约束驱动) | ↩️ superseded | 2026-06-18 | founder, architect | → 0116 |
| [0032](0032-deliberation-plane-thin-council-primitive-not-autogen.md) | 议事面缺口:新增薄 council/deliberate 原语(真 profile 经 brain-mcp 状态机轮流议事),偷 AutoGen 的 speaker-selection + termination,不接 AutoGen 框架 | 🟡 proposed | 2026-06-19 | founder, architect |  |
| [0033](0033-narrow-hermes-internal-coupling-before-facade.md) | 先收窄对 Hermes 内部接口的强耦合(消私有面 + 转公开 CLI),避不开的再用 facade + 契约测试兜底 | ✅ accepted | 2026-06-19 | founder, architect |  |
| [0034](0034-team-meta-model-v2-neutral-apex-axes-labels-selectors.md) | team 元模型 v2 —— 中立顶点 + 2 硬轴 + 标签 + selector 绑定 + A2A 名片 | ✅ accepted | 2026-06-20 |  |  |
| [0035](0035-team-interaction-planes-and-advisor-retire.md) | team 交互三面理顺 + advisor 退役(/team 顶层=咨询;拆卡=/team cto) | ✅ accepted | 2026-06-20 | founder, architect |  |
| [0036](0036-team-substrate-compiler-symmetric-base-manifest-ir-ruler.md) | team 底座对称 + 两线汇流 Manifest IR + ruler 前置/projector 兜底(team 编译器三段式) | ✅ accepted | 2026-06-21 | founder, architect |  |
| [0037](0037-team-interaction-planes-brain-resource-manager-consult-discuss-split.md) | 大脑=L2手资源管理器 · /team 面↔大脑 profile 两侧对齐(chief-consultant 拆 team-consult/team-discuss · /team <profile>) | ✅ accepted | 2026-06-21 | founder, architect |  |
| [0038](0038-team-work-command-split-hire-expose-profile-local-squad.md) | 手侧两命令切分:/team(队伍)↔/work(看板/卡)· 拆卡迁入 /work plan(软分派/硬落卡)· 资源开关统一 enable/disable · 装全本地库 + 手侧本地开关 | 🟡 proposed | 2026-06-22 | founder, architect |  |
| [0039](0039-per-project-assets-centralized-brain-slug-anchor.md) | 每项目资产中心化:脑侧 projects/<slug>/ 权威 + 统一 .oc/ slug 锚 + 手侧物化(扛跨机 + 非 git) | 🟡 proposed | 2026-06-22 | founder, architect |  |
| [0040](0040-anchor-driven-onboarding-and-oc-init-two-verb.md) | 锚驱动的项目接入与隔离 + oc-init 两动词模型(接入 / --fresh) | ✅ accepted | 2026-06-22 | founder, architect |  |
| [0041](0041-oc-local-cache-and-readonly-team-consultation-not-blind.md) | .oc/ = 项目本地 OC 缓存(锚 + team/squad 视图)+ 只读团队咨询不受失明约束 | ✅ accepted | 2026-06-22 | founder, architect |  |
| [0042](0042-im-inbound-sensing-langbot-dumb-pipe-frontdoor.md) | IM 入站感知层:LangBot 当哑管前门(多 IM 入站归一化 → 落卡),复用 oc-revolution 分析 | ↩️ superseded | 2026-06-22 | founder, architect | → 0044 |
| [0043](0043-im-inbound-routing-capability-mesh.md) | IM 入站路由 + 能力网格:消息→认证分级→(固定流|现场规划)→受限资源执行(薄路由器,复用既有引擎) | ↩️ superseded | 2026-06-23 | founder, architect | → 0044 |
| [0044](0044-external-info-interaction-two-planes-hub-and-mcp-gateway.md) | 外部信息交互:A/B 双线 + 信息交互官枢纽 + 单 MCP gateway(三客户端共指,L1/L2/L3) | ✅ accepted | 2026-06-23 | founder, architect | 取代 ['0042', '0043'] |
| [0045](0045-capability-kind-two-families-hand-fused-materializer.md) | 能力 kind 二族(标准件/个性化)+ hand-fused 命名 + (kind×hand) 物化器 | ✅ accepted | 2026-06-24 | founder, architect |  |
| [0046](0046-reverse-projection-gated-skill-promote.md) | 能力反向投射 + 有门 skill-promote(手商店 → 中心抽象) | ✅ accepted | 2026-06-24 | founder, architect |  |
| [0047](0047-resource-three-layers-profile-self-contained-distribution.md) | 资源三层模型(底座/资源/profile)+ profile 自包含分发 + gateway per-profile 工具收窄 | ✅ accepted | 2026-06-24 | founder, architect |  |
| [0048](0048-two-usage-modes-strictness-follows-autonomy.md) | 两使用模式 — 严格度随自治度(A严/B松)+ squad↔roster 边界 + B→A 上匝道 | ✅ accepted | 2026-06-24 | founder, architect |  |
| [0049](0049-idp-standards-layer-and-records-rename.md) | 认下 IDP 标准层 + adr/ 正名 records/ + 补 product 根 + CI 只守形 | ✅ accepted | 2026-06-25 | founder, architect |  |
| [0050](0050-enable-unification-two-stage-materialize-and-runtime-gate.md) | enable 统一:全局物化(阶段一)+ 运行期门(阶段二)+ squad 单写,策略内核 hand-neutral | ✅ accepted | 2026-06-27 | founder, architect |  |
| [0051](0051-resource-governance-two-fields-tier-priority-usage-popcon.md) | 资源治理双字段:声明 tier(Priority)+ 实测 usage(popcon);tier-0 = profile-less 共享货架 | ✅ accepted | 2026-06-30 | founder, architect |  |
| [0052](0052-external-learning-source-provenance-registry-and-subagent-eval-gate.md) | 外部学习源溯源(provenance)+ 学习源注册表 + 入册前 subagent 评估门(扩 0046) | ✅ accepted | 2026-06-30 | founder, architect |  |
| [0053](0053-usage-telemetry-three-tier-convergence-otel-neutral-event.md) | 用量遥测:三层收敛(leaf-mcp→gateway / role→board / skill→per-hand OTel adapter)+ OTel 对齐 + 中立 event | ✅ accepted | 2026-07-01 | founder, architect |  |
| [0054](0054-workflow-v2-two-layer-orchestration-over-kanban-agent-runner.md) | workflow v2 二层架构:业务编排层(v2 图)骑执行层(kanban)+ agent runner 委派,不造第二异步引擎 | ↩️ superseded | 2026-07-01 | founder, architect | → 0116 |
| [0055](0055-install-plane-client-server-distribution-and-materialize-engine-api.md) | 安装/分发平面:脑=编译器+分发服务器(bundle over HTTP,git 退役运输队)+ materialize 引擎库化(api 唯一门)+ oc 客户端动词 | ✅ accepted | 2026-07-02 | founder, architect |  |
| [0056](0056-learning-loop-observability-funnel-report-heartbeat.md) | 学习环可观测性:漏斗账本(经 api 门骑 oc_usage)+ 学习周报 + 宿主独立心跳 + 借原生 usage/curator | ✅ accepted | 2026-07-02 | founder, architect |  |
| [0057](0057-doc-lifecycle-status-canon-generated-index-toplevel-docs.md) | 文档生命周期:status 受控字段 + canon 唯一仲裁 + 索引生成化 + 顶层 docs 纳管(runbook 升一等 kind;ADR 子系统零改动) | ✅ accepted | 2026-07-03 | founder, architect |  |
| [0058](0058-system-topology-infra-bucket-doctor-scripts-dissolve.md) | 系统拓扑 as-code:infra/ 桶 + system.yaml 五层清单 + doctor 漂移体检 + 解散 scripts/ 抽屉 | ✅ accepted | 2026-07-03 | founder, architect |  |
| [0059](0059-usage-telemetry-federated-read-face-single-sweep-dormant-prune.md) | 用量遥测:一信封 + 合流点探头 + 联邦读面(role 自看板/资源自账本)+ 单采集入口 + 休眠修剪机制 | ✅ accepted | 2026-07-03 | founder, architect |  |
| [0060](0060-agentgateway-in-hand-data-path-per-profile-route.md) | agentgateway 接进手的数据路径:per-profile 路由物化(兑现 0047 收窄) | ✅ accepted | 2026-07-03 | founder, architect |  |
| [0061](0061-records-work-plane-two-planes-one-protocol.md) | records 第二平面:工作面(workdocs)—— 两面一协议 + 文种注册表 + per-division 文种包 + miner 机制推广到 records/reference | ✅ accepted | 2026-07-04 | founder, architect |  |
| [0062](0062-opc-cockpit-boundary-truth-source-bandwidth-cross-domain-sensing.md) | OPC Cockpit 定稿边界:无源真相源归底层 · 带宽第一为纯设计原则 · 跨信任域单向 push 感知 | ✅ accepted | 2026-07-24 | founder, architect |  |
| [0063](0063-opc-cockpit-bidirectional-bus-public-llm-bot-bounded-bus-history.md) | OPC Cockpit 升级为双向操作面:team/memory 经中立 bus 双向 · bot 只用数据+公网 LLM · bus 历史恒有界 | ✅ accepted | 2026-07-25 | founder, architect |  |
| [0064](0064-public-team-resource-service-materialization-out-governance-in-brain.md) | 公网 team 资源服务:物化产物出私域、治理留大脑 · 一机两独立服务同仓 · 全量 bundle + 应用层准入 | ✅ accepted | 2026-07-25 | founder, architect |  |
| [0065](0065-cockpit-four-channel-ia-messages-projects-team-infra.md) | Cockpit 四频道信息架构:消息(注意力投影)· 项目(一切皆 code 的归属)· 团队(经验能力)· 基础设施(资源能力) | ✅ accepted | 2026-07-25 | founder, architect |  |
| [0066](0066-public-work-plane-exposure-tiering-append-only-reflow-dual-stack.md) | 公网工作面:逐项目 exposure 分级 · 正文出私域但快照仍 metadata-only · append-only 回流做成构造保证 · 只出物化产物 · 手双栈接入 | 🟡 proposed | 2026-07-25 | founder, architect |  |
| [0068](0068-infra-capability-registry-five-buckets-mechanism-domains.md) | Infra 能力注册表:五桶产能视角(category/domain)extends system.yaml,双读面永不合并 | ✅ accepted | 2026-07-26 | founder, architect |  |
| [0069](0069-project-declaration-layer-three-tier-separation.md) | 项目声明层:project/core/ as-code + 三层分离(声明 / 运行态 / 物化)—— hermes-home/projects 降级为 Hermes 这只手的物化落点 | 🟡 proposed | 2026-07-26 | founder, architect |  |
| [0070](0070-kanban-control-state-bidirectional-git-bus-optimistic-concurrency.md) | 看板控制态纳入公网双向范围:机制仍用 git bus,以乐观并发换低延迟,拒绝出站长连接 | 🟡 proposed | 2026-07-26 | founder, architect |  |
| [0071](0071-capability-parity-public-equals-private-function-scope.md) | 功能面对等:公网与私域功能 scope 完全一致,只有数据 scope 由 exposure 分级 —— 推翻 0063 裁决 E 的『双向范围只限 memory/team』与『公网不许凭空建项目』 | ✅ accepted | 2026-07-26 | founder, architect |  |
| [0072](0072-cross-domain-tunnel-replaces-bus-as-primary-path.md) | 跨域主路换成 tailnet 隧道:读写都直连私域 brain-mcp · bus 退出主路 · team-service 退役 · dumper 换入口续用 | ✅ accepted | 2026-07-26 | founder, architect |  |
| [0073](0073-goal-layer-fifth-channel-attention-budget-truth-source.md) | 目标层:第五频道 · 注意力配额的真相源 · 焦点顶条降为派生投影 · budget 任何工具不可写 | ✅ accepted | 2026-07-26 | founder, architect |  |
| [0074](0074-project-governance-loop-project-learner-three-layer-mismatch.md) | project 治理闭环:project-learner 与三层失配诊断 · 机械发现+LLM解释 · cron 降级为哨兵 · 只产建议是能力闸 | ✅ accepted | 2026-07-26 | founder, architect |  |
| [0075](0075-cockpit-bot-synchronous-profile-ask-capability-gate.md) | 座舱 bot 同步直调 hermes profile(profile_ask):能力闸取代 prompt 纪律 · bot 是编译器不是执行器 · 修订 0063 的理由 | ↩️ superseded | 2026-07-26 | founder, architect | → 0079 |
| [0076](0076-area-goal-two-horizons-content-domains-gap-cards.md) | 领域层:Area 与 Goal 拆成两个海拔 · 七内容域各带一等对象 · 频道内部是 gap 卡片 · 概念层收口成 canon | ✅ accepted | 2026-07-27 | founder, architect |  |
| [0077](0077-a2a-task-plane-peer-agents-brain-mcp-control-kernel.md) | Task Plane:A2A Task 为标准工作对象 · Brain MCP 承载控制入口 · Hermes 从永久主脑拆成平级 Agent/可选协调者/Kanban backend | ↩️ superseded | 2026-07-28 | founder, architect | → 0081 |
| [0078](0078-cockpit-local-semantic-catalog-runtime-context-and-action-registry.md) | Cockpit 本地语义目录：构建时联邦导出 · 运行时正文按权读取 · 动作绑定确定性 Registry | ↩️ superseded | 2026-07-29 | founder, architect | → 0079 |
| [0079](0079-cockpit-bot-scoped-function-orchestrator-and-semantic-projection.md) | Cockpit Bot 终态：Panel 按轮编译 Function · Brain MCP Bot Surface 裁决 · Semantic 归投影层 | ↩️ superseded | 2026-07-29 | founder, architect | → 0088 |
| [0080](0080-context-plane-first-class-carriers-registry.md) | Context 立为一级模块:承载注册表 carriers.yaml · records 收编为 carrier · 横切面不是第六域 | ✅ accepted | 2026-07-30 | founder, architect |  |
| [0081](0081-workitem-business-context-hermes-single-task-authority.md) | WorkItem 业务层 + Hermes 单一 Task authority + A2A 按需边界 | ✅ accepted | 2026-07-30 | founder, architect | 取代 0077 |
| [0082](0082-reach-tiering-open-controlled-uncontrolled-surfaces.md) | 穿透分级 —— 按写入内容可控性定二级系统通道:公网自治面 / 私域可控面 / 私域不可控面;档位挂在面上;UI 不可切协议可切 | ✅ accepted | 2026-07-31 | founder, architect |  |
| [0083](0083-board-capability-projection-into-cockpit.md) | 看板切能力 —— Cockpit 原生承接 Hermes 看板的读模型与写动作闭集;修订 ADR 0079 的 Panel 面边界 | ✅ accepted | 2026-07-31 | founder, architect |  |
| [0084](0084-hand-surface-workitem-intake.md) | 手面开 WorkItem intake —— create/get/list 进打工面,update/accept/cancel 仍座舱;`/work` 收拢为「活的事」域前门 | ✅ accepted | 2026-08-01 | founder, architect |  |
| [0085](0085-context-three-layer-attribution-a2a-mcp-lifecycle.md) | Context 归位三层:A2A 管传 · MCP 管读 · OC 只留「溢出即写下来 + 关单即汇总留长期」;承载注册表退役,context_read 改 MCP Resources | ✅ accepted | 2026-08-01 | founder, architect |  |
| [0086](0086-context-registry-merge-persistence-tiers.md) | Context 注册表合一:持久度三档(卡内/单期/长期)× archive|curated 取代 direction/lifecycle/plane;carriers.yaml 与 genres.yaml 合并,harvest 闭集从注册表派生 | ✅ accepted | 2026-08-02 | founder, architect |  |
| [0087](0087-runs-board-sliced-by-workitem.md) | 运行页看板按 WorkItem 切分 —— 修订 ADR 0083 §6 的层次分派 | ✅ accepted | 2026-08-02 | founder |  |
| [0088](0088-cockpit-bot-single-relay-surface-oc-cockpit-profile-retire-panel-orchestrator.md) | 座舱 Bot 终态:退役 Panel 本地编排器 · 唯一入口=行动面单会话面 · 固定对齐 `oc-cockpit` profile · 写权限只在确定性写路 | ✅ accepted | 2026-08-03 | founder, architect | 取代 ['0079'] |
| [0089](0089-pluggable-planner-fifth-axis-hand-surface-team-commit.md) | 规划权是第五根正交轴 —— `team_commit` 进手面,`planner_ref` 落点,拆卡契约显式化 | ✅ accepted | 2026-08-04 | founder, architect |  |
| [0090](0090-notebook-read-only-page-in-cockpit.md) | notebook 在座舱有自己的页面 —— 只读浏览面,推翻「它没有页面」;`recall_notebook` 进 Panel 面但 founder-only | ✅ accepted | 2026-08-04 | founder, architect |  |
| [0091](0091-authentication-as-the-only-authorization-boundary.md) | 认证是唯一的权限边界 —— 退役 hand/orchestrator 双面与 partner 分级;能力无差别、数据按归属隔离 | ✅ accepted | 2026-08-05 | founder, architect | 取代 0011 |
| [0092](0092-ocgo-pull-runner-first-party-cli-declarative-escalation.md) | ocgo runner —— 手侧 pull runner:第一方 CLI 驱动 · 声明式升级门 · 装是无条件的、开是两道合取 | ↩️ superseded | 2026-08-05 | founder, architect | → 0094 |
| [0093](0093-command-surface-v2-do-next-two-faces.md) | 命令面 v2 —— `/do` × `/next` 取代 `/team` × `/work`;按方向切而非按域切;CLI 与座舱是一套设计 | 🟡 proposed | 2026-08-05 | founder, architect | 取代 0038 |
| [0094](0094-runner-acp-first-kanban-glue.md) | Runner 改为 ACP-first —— Hermes 先行,Kanban 保持任务真相,/do 启动执行,/next 统一注意力队列 | 🟡 proposed | 2026-08-06 | founder, architect | 取代 0092 |
| [0095](0095-context-compiler-ask-result-front-and-back-end.md) | 上下文编译器补齐编译列 —— /ask(人→agent 意图保真)与 /result(agent→人 理解翻译),关注点台账落 WorkItem | ✅ accepted | 2026-08-06 | founder, architect |  |
| [0096](0096-work-context-out-of-project-repo-git-bus-and-derived-index.md) | 过程文件迁出项目 repo —— `work://` 手侧之家 · git 即总线 · 跨机推送判据可算 · 索引派生并钉住 manifest revision | ✅ accepted | 2026-08-06 | founder, architect |  |
| [0097](0097-runtime-truth-in-sqlite-storage-and-backup-formats-split.md) | 运行期真相源迁 SQLite —— 存储格式与备份格式分离 | ✅ accepted | 2026-08-06 | founder |  |
| [0098](0098-memory-centralization-position-is-a-constant.md) | Memory 中心化 —— 位置是常量,ADR 0096 的跨机那半退役 | ✅ accepted | 2026-08-07 | founder |  |
| [0099](0099-brain-mcp-domain-restructure.md) | brain-mcp 目录按域重组 | ✅ accepted | 2026-08-08 | founder |  |
| [0100](0100-context-layers-subject-axis-root-branch-compact-promote.md) | 上下文分层改按主体(subject)组织:C0–C3 四层 + 根/枝索引树 + harvest 拆成 compact/promote;tier 降为 (subject, medium) 的派生值 | ✅ accepted | 2026-08-08 | founder |  |
| [0101](0101-context-as-first-class-citizen-component-decomposition.md) | Context 收成一级公民:总-分-分的 component 分解;一级公民收窄到 6 个;domain 元规范独立,capability/disclosure/memory/execution 四个顶层删除 | ✅ accepted | 2026-08-08 | founder |  |
| [0102](0102-architecture-as-queryable-system-model.md) | 系统全景模型立成一级公民 architecture/:六轴机读化 + 图 schema(开放词汇)+ 三个查询动词;system-architect 是第 7 个 meta role | ✅ accepted | 2026-08-09 | founder |  |
| [0103](0103-citizen-as-object-model-and-manifest-reflection.md) | 一级公民收成对象:model.py 数据接口 + manager.py 操作接口,MCP 面与 manifest 全部由反射派生;goal 打样 | ✅ accepted | 2026-08-09 | founder |  |
| [0104](0104-infra-write-model-profile-direct-edit-without-contract.md) | Infra 的写刻意无 typed mutation:profile 直编 as-code,manifest 显式记账,`manager.tasks` 删掉 `mutate` | ✅ accepted | 2026-08-10 | founder |  |
| [0105](0105-context-is-a-citizen-its-declaration-data-is-misplaced.md) | Context 是一级公民,不是元规范:它填不满骨架第一段是因为声明数据放错了地方(在 domain.yaml,不在 core/) | ✅ accepted | 2026-08-10 | founder |  |
| [0106](0106-project-lifecycle-status-axis-and-closed-set-discipline.md) | Project 补 `status` 退场轴,并把「闭集只收活的」定成三个公民共用的一条纪律 | ✅ accepted | 2026-08-10 | founder |  |
| [0107](0107-manager-tasks-is-an-orphan-field-delete-it-and-widen-the-orphan-gate.md) | `manager.tasks` 是孤儿字段:删掉它,并把孤儿闸扩到 `domain-manifest.schema.json` | ✅ accepted | 2026-08-10 | founder |  |
| [0108](0108-workitem-schema-stays-the-reason-it-was-kept-is-gone-two-others-are-not.md) | `workitem.schema.json` 留着:当初留它的理由没了,另外两个还在 | ✅ accepted | 2026-08-11 | founder |  |
| [0109](0109-project-intent-is-project-internal-normative-graph.md) | Project Intent 是 Project 内部的一等规范图，Goal 仍是业务上游 | ✅ accepted | 2026-08-11 | founder |  |
| [0110](0110-backlog-markdown-carrier-ocdb-sequencing-card-mailbox.md) | 看板不是采购件:Backlog.md 当 markdown 承载层、oc.db 升格为权威定序、第 2 层按「边」切成一张卡上的四条通信边 | 🟡 proposed | 2026-08-11 | founder |  |
| [0111](0111-deliberation-synchronous-and-folded-into-ask.md) | 议事同步化并收归 /ask 的视角维:卡与异步退役,座舱专属边界按「是否占用队外注意力」重划 | ✅ accepted | 2026-08-11 | founder, architect |  |
| [0112](0112-hermes-kanban-retired-and-card-priority-dropped.md) | Hermes kanban 彻底退役(cron/gateway 两件保留),卡级 priority 一并退掉 | ✅ accepted | 2026-08-11 | founder, architect |  |
| [0113](0113-storage-custody-root-central-desk-and-managed-hermes-home.md) | Storage 独立成一级托管模块：统一根、Central Desk 与受管 Hermes Home | ✅ accepted | 2026-08-11 | founder |  |
| [0114](0114-reflection-mode-per-domain.md) | 反射模式按域选:有写口的域反射成 typed 工具,零写口 + 图结构 + 类型多的域反射成一个 query + 可查询的 ontology 元数据 | 🟡 proposed | 2026-08-11 | founder, architect |  |
| [0115](0115-context-protocol-and-central-object-db.md) | Context 降为 Domain Protocol，结构化业务对象统一进入中心 Object DB | ✅ accepted | 2026-08-14 | founder |  |
| [0116](0116-workflow-retired-into-team-skill-sedimentation.md) | workflow 从一级目录退役,降为 /learn 的一种沉淀 method;编排是角色能力不是系统能力 | ✅ accepted | 2026-08-14 | founder | 取代 ['0019', '0031', '0054'] |
| [0117](0117-domain-brain-agent-profile-distribution-compilation-boundaries.md) | Agent 接口采用双投影编译链：Brain MCP 与 Agent Profile 平级，Distribution 只消费两份发布物 | ✅ accepted | 2026-08-15 | founder, architect |  |
