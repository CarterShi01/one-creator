---
doc: research-index
title: "docs/research/ — 深度背景层(调研快照 + 设计深挖)· 非现行真相源"
last_reconciled: "2026-11-24"
adrs: ["0027"]
---

# docs/research/ — 深度背景层(★非现行真相源★)

> 🛑 **这里不是现状。** 系统**当前怎么设计的**看 [`../design/`](../design/)(单一真相源);**当年为什么这么定**看 [`../adr/`](../adr/)。
> 本目录是**深度背景**:一次性**调研快照** + 几篇**设计深挖** —— 只在你要追溯「怎么来的 / 更深的论证」时翻。
> **别把这里的结论当 live 约束**(过期结论会锚定思考,拽你捍卫旧架构)。机制见 ADR-0027 + [`../design/README.md`](../design/README.md) 的「四层真相」。

## 为什么单独围栏(ADR-0027)
OC 文档原本只分三类(代码 / `design/` 现状 / `adr/` 决策),但 `docs/` 顶层长期散落大量 team/能力/编排的**调研文档** —— 它们既非现状也非决策,却以"看起来像现状"的姿态**锚定**未来思考。2026-06-18 把它们统一收进这里 + 加历史 banner,补上 ADR 0023 给 ADR 做过的同款去锚定纪律。**调研档=第四类、无权威性、住 `docs/research/`。**

## 怎么读
- 想知道**现状** → 别来这里,去 [`../design/`](../design/)。
- 想知道某结论**怎么调研出来的 / 完整论证** → 来这里对应主题。
- 每篇顶部都有 banner:`⚠️ 历史调研档`(快照,可能已被 ADR 取代)或 `📐 设计深挖`(现行设计的完整稿)。

## 目录(按主题)

### 角色机制 / 团队设计调研
- [`role-team.md`](role-team.md) — 角色团队两轮 deep-research(profile/Kanban/delegate/SOUL 四机制 + 三铁律);结论已入 design/system-model · team-roster。
- [`hermes-team-research.md`](hermes-team-research.md) — 基于 Hermes 打天团的 findings(oh-my-hermes 等可照搬配置)。
- [`hermes-team-playbook.md`](hermes-team-playbook.md) — monge-ai 天团落地 step-by-step 配方(oh-my-hermes 改造)。

### Agent 协作 / 执行内核调研
- [`oc-commercial-core-capability-and-slimming-research-2026-11-05.md`](oc-commercial-core-capability-and-slimming-research-2026-11-05.md) — 面向商业化终局的大瘦身调研：把 OC 定位为“业务事实 + Agent 外环控制大脑”，按 v3.0.0 自动化实证和四组件商业路线区分不可删的产品能力与可替换框架；给出 Hermes/AgentGateway/OpenViking/Kanboard/Prefect/Omnigent 等裁决、Agent Pull 控制合同、迁移顺序和发布门（2026-11-05，待 ADR）。
- [`agent-neutral-kanban-initial-research.md`](agent-neutral-kanban-initial-research.md) — Hermes/CC/Codex/Runner 平级目标的现状审计、Hermes Kanban 代码量、薄壳边界与 Veritas Kanban / Backlog.md 等开源候选初筛（2026-08-10 初步档案，未形成迁移决策）。
- [`agent-neutral-kanban-selection.md`](agent-neutral-kanban-selection.md) — **接续上篇**：补齐 13 个候选的 star/活跃度/维护者集中度实测，把判据从"谁的运行内核最全"改成"谁的边界物最好"（按使命推导），指出上篇一处代价高估（`oc.db` 的 `work_lease` 已在生产）与两处判据不一致 → **建议 Backlog.md + `oc.db` 定序，反转上篇的 Veritas 首选**（2026-08-10，待 ADR）。
- [`workitem-context-layer-redesign.md`](workitem-context-layer-redesign.md) — 📐 **设计深挖**：把选型的新变量（Backlog.md 的 SECTION 定界符）带回上下文分层本身，重画三层（项目长期文档 / WorkItem 内通信 / 项目上浮记忆）并**从零重设计第 2 层**——按「边」切不按「文种」切，四条边 = 一张卡的四个 SECTION，`spec`/`plan`/`tasks` 三个文种判死、`report` 拆两半；新机制 `FINDING` 沿 DAG 编译成下游 `INHERITED`；关单 = 层 2 → 层 1/层 3 的分流器（2026-08-11，待 ADR；实施见 [`briefs/workitem-context-layer-redesign-spec-and-plan.md`](../briefs/workitem-context-layer-redesign-spec-and-plan.md)）。
- [`agent-coordination-landscape-2026-08.md`](agent-coordination-landscape-2026-08.md) — **协调层开源全景（15 仓实测）**：按四类（agent orchestrator / 确定性调度器 / 持久化执行引擎 / 协议实现）扫一遍，结论是**没有可嵌的协调件**——所有 orchestrator 都要当主语，`oc.db` 已经是那个部件；Bernstein 独立收敛到「协调环里不能有模型」是**架构验证而非可采用件**（9 watchers / 5 个月 / 剔 bot 后 91% 单人）；A2A TaskStore 经源码级核对判定**不适配**（纯 CRUD、无 claim/CAS/状态迁移校验），只白拿它的 8 态词汇表 → **创始人拍板自建**（2026-08-11）。

### 能力模型 / 路由演进
- [`skill-ecosystem-and-management-research.md`](skill-ecosystem-and-management-research.md) — OSS skill 生态 + 能力管理实践调研(建议已收敛进 ADR 0024)。
- [`pattern-management.md`](pattern-management.md) — 基于**已废弃**的 oc-pattern 独立仓(能力现改走 profile-distribution)。
- [`learning-routing-eval-evolution.md`](learning-routing-eval-evolution.md) — 路由/评测演进的纠错记录(darwinian-evolver 非路由优化器)。
- [`learning-hermes-execution-model.md`](learning-hermes-execution-model.md) — 学习 Hermes 执行模型的回顾(「组织图≠指挥链」依据)。

### Hand 交互 / 渐进式披露
- [`post-migration-progressive-disclosure-audit.md`](post-migration-progressive-disclosure-audit.md) — Distribution / Agent Profile / Team 大迁移后的披露面回归审计：恢复“短入口 + 按需正文 + 按接收者分通道”旧原则，复核迁移提交链与既有 `ResolvedProfile → InstallationPlan` 分层，定位 operations/entrypoint/lifecycle 语义未穿透，结论是补完统一 logical disclosure 的 `plan → render → adapter`，不新增平行 Disclosure 层（2026-08-16；ADR 0117 已修订，P1/P2 与三端 cold/base adapter 已落地；provider-aware receipt 第一阶段与五条 deterministic golden journey 已落地；同会话精确刷新与 live journey 仍待实施）。

### 常驻 Agent / Connector 接入

- [`agent-wake-ladder-and-coverage-2026-11-09.md`](agent-wake-ladder-and-coverage-2026-11-09.md) — 反向连接的通用解法：Agent 经 MCP 领任务 + 六级唤醒阶梯（MCP Events / 厂商触发接口 / 渠道 @ / 会话内驻留 / 定时心跳 / 人一键唤醒）；国内外 Code、Personal、办公 Agent 的逐家覆盖结论与可信度；接入与派活的产品设计和体验指标；记录创始人 2026-11-09 彻底下掉 Omnigent 的方向、代码影响面、八步删除顺序与删除前的验证实验（未经真机验证；落地设计见 `briefs/agent-pull-wake-detailed-design.md`）。
- [`agent-connection-protocol-positioning-2026-11-09.md`](agent-connection-protocol-positioning-2026-11-09.md) — 双向连接的协议定位：正向 MCP、反向会话控制对应 ACP、A2A 留给远端对等 Agent；Omnigent 是 ACP 的能力超集而非协议超集；核实当前 5 个 Agent 走厂商 SDK、ACP 未实际启用、A2A 已不在代码里；附 Prefect / Omnigent 的 Apache-2.0 商用风险（2026-11-09 快照；反向路线已被上一篇取代）。
- [`agent-control-tools-2026-11-24/report.md`](agent-control-tools-2026-11-24/report.md) — 统一操控编码 Agent 的开源工具调研（T3 Code、Paseo 等二十余个）、ACP 协议生态现状、常驻型 Agent 怎么接外部系统、OC 自动化现状与摩擦点；核实 OC 托管并未使用 ACP；结论：托管与中控是两种模式，托管引擎应换成 ACP，中控继续走 MCP 拉取。六份带来源的笔记在同目录 `notes/`（2026-11-24 快照，未经真机验证；设计见 `briefs/automation-two-lines-design.md`）。

- [`resident-agent-first-product-direction-2026-10-27.md`](resident-agent-first-product-direction-2026-10-27.md) — Muse、Grok Bot 等常驻 Agent 作为日常入口、OC 作为共享工作大脑的方向备忘；只记录迁移前提，不据此实施或退休 Hermes。
- [`muse-connector-platform-approval-readiness-2026-10-28.md`](muse-connector-platform-approval-readiness-2026-10-28.md) — Muse 支持 MCP 但公开分发走 Connector 审核；区分 Connector/MCP，核实主体与三阶段安全审核门槛、非排他/非背书边界、OC 当前准备度、窄 V1 范围和产品成熟后的重启条件；本轮明确延后。

### 知识文件与笔记

- [Cockpit 知识 Provider 调研](cockpit-knowledge-providers-2026-09-17.md) — 基于 master d7fa922a7 对比 OpenViking、RAGFlow 等候选；同日新增一期 Desk＋空间 Memory 的正文直接托管评估（第 9 节），Notebook 二期。区分自有 Storage、显式 Resource 正文与自动 Memory；未批准采用、迁移或部署（2026-09-17 快照）。
- [OpenViking 模型成本与代码落位](openviking-model-cost-and-placement-2026-09-17.md) — 固定 v0.4.20 核对 VLM 可省略、本地 embedding 默认、读写/检索的推理消耗；提出 Storage 共享 provider＋Memory/Workspace 各自 adapter，包含 TaskContext 高频写成本与模型故障门，未实施。
- [Desk 命名与共享正文目录](desk-memory-namespace-unification-2026-09-17.md) — 建议只将 Desk-owned Workspace 改名 Desk，保留项目执行 Workspace；一期 Desk＋Memory 共用 provider 和分支 namespace，业务/MCP/Cockpit 分开，Notebook 二期。包括权限与父摘要隔离、避免两次迁移的顺序；未实施。

### 评测体系
- [`team-eval-system-research.md`](team-eval-system-research.md) — team 评估体系深度调研(自造件已被 ADR 0016 删;**§4–7 的成本/记忆版本化/10pp 阈值仍是未落地开放债**)。

### 已退役的交付与测试路径

- [`oc-desktop-acquisition-test-lab-2026-11-07.md`](oc-desktop-acquisition-test-lab-2026-11-07.md) — 2026-11-07 的原生客户端获取与真机测试实验室设计快照；不代表当前候选已发布或平台门禁已通过。
- [`cockpit-one-command-release.md`](cockpit-one-command-release.md) — 已删除的 Cockpit/Gateway/Panel 一句话发布链历史 runbook；现行交付以 `docs/design/50-delivery/` 为准。
- [`tunnel-gateway-deployment-runbook.md`](tunnel-gateway-deployment-runbook.md) — 已删除的北京 Gateway/Panel Tailnet 部署历史 runbook；不能作为当前私有 Instance 部署步骤。

### 对象模型 / 一级公民建模
- [`palantir-ontology-and-oc-citizen-model.md`](palantir-ontology-and-oc-citizen-model.md) — Palantir Ontology/Foundry/AIP 两轮调研(架构 + 实现手法/类封装/命名)与 OC 一级公民的逐层对照;**结论:类比成立,缺 link type / interface / object set / 显式 dynamic 层**;附 8 条可借鉴(排序)、6 条明确不抄、3 处 OC 已领先。现行设计仍以 `design/citizen-object-model.md` 为准。
- [`citizen-line-audit-2026-08.md`](citizen-line-audit-2026-08.md) — **实现审计(2026-08-19 快照)**:把 Citizen 这条线从源码走一遍（基类 → 字段系统 → 建类期契约 → 两个反射器 → 写入漏斗 → MCP 面），每条结论跑过复现。落 12 条发现：闭集 enum 在两份出厂产物里为空、一个 team 校验器在缺依赖时降级成「通过」却守着写路径、三个 approval policy 都不是闸、bus applier 绕过审计、`exposure="hidden"` 两处两义；以及 7 条代码与自述漂移（含 `design/2-citizens/citizens.md` 少算 `activity`/`architecture` 两个公民）。

### Super-team 蓝图
- [`super-team-blueprint.md`](super-team-blueprint.md) — ~75 角色推导 + 每角色 3 个【免费·SOTA】组合(真相源已迁 `team/core/roster.yaml`)。

### 1:N 建模(一脑 N 手 + 记忆复利)
- [`oc-1n-modeling/`](oc-1n-modeling/) — 1:N 建模调研集:[README](oc-1n-modeling/README.md) · [Hermes 官方能力地图](oc-1n-modeling/hermes-official-capability-map.md) · [调研合成+评审](oc-1n-modeling/research-synthesis-and-review.md) · [OC vs Hermes 审计](oc-1n-modeling/oc-vs-hermes-audit.md)。
  - 📐 **设计深挖(现行)**:[reflux-v2-design.md](oc-1n-modeling/reflux-v2-design.md)(被 `design/learning-loop.md` 引)· [reflux-v2-changes-and-memory-map.md](oc-1n-modeling/reflux-v2-changes-and-memory-map.md)。

## 仍在 docs/ 顶层的「活参考」(不在这里,因为还在用)
区别:**活参考 = 你还在 shop 的菜单 / 仍成立的机制规范**,留 `docs/` 顶层(带「活参考」头);本目录 = 一次性快照。
历史参考清单:`team-hand-layer.md`(旧逐域插件配置)· `role-capability-and-decision-records.md`(旧 profile-distribution 决策)；现行 Team/Distribution 边界以 `docs/design/` canon 为准。
