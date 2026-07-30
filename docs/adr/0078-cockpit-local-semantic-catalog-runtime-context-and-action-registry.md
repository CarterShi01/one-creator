---
id: "0078"
title: "Cockpit 本地语义目录：构建时联邦导出 · 运行时正文按权读取 · 动作绑定确定性 Registry"
status: superseded
date: 2026-07-29
deciders: [founder, architect]
tags: [cockpit, bot, semantic-catalog, handbook, context, memory, artifact, ui-action, partner]
decision: "建立面向 Cockpit Bot 的 Semantic Catalog：one-creator 继续持有系统概念、后台 authority、权限与 trace 的当前真相，在构建/发布时导出带 revision+sha256 的消毒核心语义包；oc-cockpit 将该包与自身页面/UI Action 卡合并并烘入部署镜像，Panel 在本机确定性检索并调用本地 LLM，普通解释零运行时穿透核心机。实时快照、私域咨询、业务写入以及 Memory/runlog/Artifact 正文按需穿透；正文是正常业务数据，Founder 可按稳定引用读取，Cockpit Partner 仅可按授权项目/对象读取，且正文不进入静态 Catalog、审计或长期 BotRun 状态。自有页面只执行闭集语义 UI Action，业务写动作继续复用现有草案签名、authority validator 与 receipt；每个动作执行后必须重新观察 success predicate，不能信任模型自报成功。"
why: "现有 Bot 只有 metadata 快照，不知道系统名词、页面目的、能力状态和后台控制路径；把全部 design/README 直接塞进 prompt 既超过十万 token，又会混入历史与不适合当前接收者的细节。若每次静态解释都调用 Brain MCP，公网 Panel 对核心机故障和网络延迟产生不必要耦合。相反，把语义全文手抄进 oc-cockpit 又会形成第二真相源。构建时导出+版本锁同时满足权威归属与本地可用；动态正文与静态说明分面，使正常业务上下文可用而不把整库正文长期复制到公网机。最后，DOM 自由点击与 LLM 直接写 authority 都不可验证且脆弱；语义 Registry、现有 validator 和 read-back 把候选推理与确定性执行分开。"
design_refs: ["semantic-handbook"]
project: "one-creator"
supersedes: null
superseded_by: "0079"
depends_on: ["0062", "0063", "0066", "0072", "0075", "0077"]
related_to: ["0022", "0029", "0064", "0071"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0079](0079-cockpit-bot-scoped-function-orchestrator-and-semantic-projection.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0078. Cockpit 本地语义目录与运行时上下文

## Context

Cockpit 已有快照问答、具名 profile 咨询、声明草案、单卡派发、签名确认与回执，但这些路径彼此只知道自己的协议。Bot 无法稳定回答“这个概念是什么、这个页面为什么存在、这项能力是否已部署、应该去哪做、完成后怎样证明”。

现有说明分散在 current design、五域声明、README/runbook、TypeScript/Python contract 和可执行测试中。它们是完整素材，却不是可直接给每轮 LLM 的上下文：当前 44 篇 design 粗估超过 120k input tokens，且不同接收者不应看到同一分辨率。

同时需要区分两种数据：

1. **慢变系统语义**：概念、页面目的、动作契约、authority trace、实现/部署状态；
2. **动态业务正文**：Memory、runlog、Artifact，以及实时 Task/Project/Team/Infra 状态。

前者适合随 Cockpit 发布，后者必须按 principal 与对象 scope 实时读取。

## Decision

### 1. 联邦所有权，构建时汇合

`one-creator` 维护系统核心卡并导出 `cockpit-core.v1.json`；`oc-cockpit` 维护页面与 UI Action 卡。Cockpit 构建器校验核心包 revision/hash 后合并，生成本地 Runtime Catalog。运行时不读取 one-creator 工作树，也不为普通解释调用 Brain MCP。

### 2. Catalog 是接收者投影，不是业务真相

卡片只有四类：Concept、Surface、Action、Trace。每个事实必须有 `source_refs`，实现状态与部署状态分轴。卡片只保存摘要、关系、权限和引用；业务字段仍由 Goal/Project/Task/Team/Infra authority 持有。

### 3. 正文是运行时上下文源

Memory/runlog/Artifact 正文允许进入 Bot 当前任务，但必须满足：

- 调用方提供稳定语义引用，不接受任意宿主路径；
- Panel 先认证终端会话并委派 audience/Project refs；`context_read` 只存在于 Cockpit surface；
- 核心机把委派范围与进程 scope、Partner 项目的 `exposure=public` 及对象 authority 求交；
- Panel 再按 byte/token budget 定界；
- 只存在于本次模型请求和短期响应，不写入 Catalog、audit、BotRun 或浏览器持久历史；
- Partner 无权与不存在保持同一外观，避免引用枚举侧信道。

当前 Brain MCP 身份是进程级，不独立认证每个 Panel 登录用户；这条链明确把 Panel 视为终端认证边界，
而不是把 unsigned 参数伪称为端到端身份。若将来要抵抗 Panel 主机失陷，另立 ADR 引入签名 scope ticket
或 per-principal transport。

### 4. 推理与执行分离

LLM 只能提出闭集 `ActionCall`。自有页面由 Web UI Action Registry 执行导航、筛选、展开和选择；业务写入继续走 Panel 现有 compile/preview/sign/confirm，再由 Brain authority 二次校验并写 receipt。Catalog 的 Action Card 不能自行成为可执行代码。

### 5. 成功由 observation 证明

每个 Action 定义 `success_predicate`。执行后读取页面状态或 authority read-model，把 observation 送回纯 BotRun 状态机。未能证明即 `unknown/failed`，不能因点击或工具调用返回 `ok` 宣告成功。

### 6. 两种 Partner 身份不得混淆

本文的 Cockpit Partner 是 `Principal.kind=partner`，按授权项目裁剪且首版只读。`docs/partner-handbook.md` 的同机 CC partner 使用 founder 等权座舱面，是另一种 principal/surface。名字相同不产生权限映射。

## Consequences

### Positive

- 核心机不可达时，基础系统解释与页面指引仍可用；
- 静态语义不重复跨网读取，延迟和 token 可测可控；
- 正文仍可作为高价值上下文使用，而不在公网机长期复制整库；
- Founder/Partner 从构建阶段起就是两份构造式投影；
- 页面重构只需保持稳定 Action ID，模型不依赖 CSS selector；
- 业务写路径继续复用已验证的 validator/receipt，不造第二执行面。

### Cost

- 两仓发布增加核心包 export/import lock；
- 新增 Catalog 编译、覆盖率、漂移和权限测试；
- 动态正文需要统一稳定 ref 读面与字节预算；
- 页面动作需要显式 handler 和 success predicate，不能只靠链接。

### Explicit non-goals

- 不新增向量数据库、图数据库、agent runtime 或常驻同步 daemon；
- 不在运行时挂载/clone one-creator repo；
- 不把 Catalog 变成第五个业务 authority；
- 不允许任意 DOM selector、任意 URL、任意 JavaScript 或 LLM 直写；
- 不随本 ADR 扩大 Cockpit Partner 写权限。
