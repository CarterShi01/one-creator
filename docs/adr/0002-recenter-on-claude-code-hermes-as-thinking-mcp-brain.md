---
id: "0002"
title: "中心移到 Claude Code;Hermes 变成在非 Anthropic LLM 上思考的 MCP 大脑"
status: superseded
superseded_note: "CC-中心被 ADR-0009 反转为 Hermes-中心(过切已纠);其衍生的 plan/think/HITL 层也已删。现状见 docs/design/system-model。"
date: 2026-06-10
deciders: [founder, architect]
consulted: [dev, security]
informed: [qa, pm]
tags: [architecture, cost, billing, mcp, claude-code, hermes, governance]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-10 重构会话(brain→CC 中心 + 6-15 计费)"
trigger: "Anthropic 2026-06-15 计费改版 + 把系统中心从 Hermes 移到 CC 的需求"
supersedes: null
superseded_by: "0009"
depends_on: ["0001"]
related_to: []
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0009](0009-hermes-centric-orchestration-external-hands-as-async-subagents.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0002. 中心移到 Claude Code;Hermes 变成在非 Anthropic LLM 上思考的 MCP 大脑

> **Y-statement**:在 Anthropic 2026-06-15 把程序化用量(`claude -p`/Agent-SDK)从订阅池切出、单独按量计费(Max5x $100 / 20x $200,烧完即停)的背景下,面对"系统原本以 Hermes 为中心、靠 `hermes -p`→`claude -p` 派 headless worker,现在这条路变贵又踩封号史"的问题,我们决定**把中心移到交互式 Claude Code,把 Hermes 降格成一个"会思考"的 MCP 大脑——但它在自己的非 Anthropic LLM(现 Tencent LKEAP,可换)上思考**,周边能力(notebook/team/kanban/eval/远程拓扑)统一以 MCP 工具暴露给 CC;分阶段推进(Phase A 文件 brief/result → Phase B Hermes-as-MCP)。放弃"维持 brain-center 派 headless CC 舰队"和"把 Max 订阅当自动化后端"两条路;以达成**成本最优(想-便宜 / 做-flat)、免封号、贴合"执行层随时可换"的使命、且不丢已有的与手无关资产**,接受**flat Max 上无法跑无人值守的 CC 执行舰队**这一代价。

## Context and Problem Statement

one-creator 原模型(见 `AAAAA_文档.md`、`docs/super-team-map.md`):**一个常驻 Hermes 大脑 + 5 条正交轴**,CC 只是轴④(一只可换的手)。运行时靠 kanban dispatcher 每 60s 派 `hermes -p <role> … chat`,worker 经 `engines.yaml` 的 `claude -p` 落地。

2026-06-15 计费改版(已核实,见 Links)把账本劈成两半:
- **交互式**(终端里的 Claude Code、聊天、Cowork)→ 仍走订阅,**flat、不受影响**。
- **程序化**(`claude -p`、Agent-SDK、CC GitHub Actions)→ 走独立月度信用池,按 API 价、**烧完硬停、不滚存、不回落**。

这击中系统要害:**dispatcher 派的每个 `claude -p` worker 都掉进计量池**。叠加历史教训 `oauth-haiku-shim-caused-account-ban`(用订阅 OAuth 当自动化后端→封号),"brain-center 派 headless CC 舰队"既贵又危险。本会话已先行止血:退役 shim(留复盘,见 `external/router/oauth-haiku-shim/README.md`)、给 `claude -p` 加默认关闭的成本门(`team/scripts/cc-headless-guard.sh` + `cc.sh`)。

本 ADR 记录由此引出的**结构性方向决策**。

## Decision Drivers

- **成本最优(6-15 后)**:routine 推理绝不掉进 `claude -p` 计量池。
- **只用 Max、不用 API 的偏好**:flat 路径必须是"交互式 CC"。
- **免封号**:订阅 OAuth 永不当自动化后端(踩过坑)。
- **贴合使命**:`CLAUDE.md:8-9`"执行层随时可换"——中心移到 CC 是架构本意,非背叛。
- **保住护城河**:与手无关的资产(联邦记忆、roster、HITL 7 硬门、ADR、notebook plain-md+git)必须原样保留。
- **不打破现有规范**:Hermes 的脑本来就在 LKEAP(非 Anthropic),与 Max/6-15 计费域无关。

## 关键认知:三个推理引擎(决定一切的计费物理)

| 引擎 | 计费 | 6-15 / 封号暴露 |
|---|---|---|
| **① Hermes 大脑 → 自有 LLM(LKEAP,可换)** | 便宜、独立池、**非 Anthropic** | **零** |
| **② 交互式 Claude Code → flat Max 订阅** | 月费内 flat | 不受 6-15 影响 |
| **③ headless `claude -p` / Agent-SDK** | 按 API 价、$100/$200 封顶、烧完硬停 | 受 6-15;绕计量才有封号风险 |

> **铁律**:思考没问题,但只能跑在 ① 或 ②,**永不跑 ③**(routine)。
> Hermes-as-MCP **可以是真思考者**——因为它在 ① 上思考(LKEAP),不在 CC 的 Anthropic 路径上。
> 第三方范式(如 `claude-task-master`)的陷阱:其默认推理 provider = `claude-code`(走③);**我们用 Hermes/LKEAP 替换它的"动脑"层**,只借它的存储/协调骨架。

## Considered Options

| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A · 文件 brief/result(Hermes 经文件指挥 CC,手动 loop + CC 侧 HITL)** | 80% 已建成(chat-graph 技能 + 审批钩子 + 信封已 canonical);改造=几天;可回退 | 中心其实仍是 Hermes(写 brief);非字面"CC 为中心" | 全自动 loop 会退化成 ③;须保持交互式 |
| **B · Hermes-as-MCP(CC 为中心,webui 控 CC)** | 字面满足"中心回到 CC";有先例(mem0/OpenMemory 记忆-MCP、task-master 任务-MCP);外围拓扑反而更干净 | 净新工作:给 Hermes 加 memory/kanban/skills MCP 工具、stdio→HTTP、反转 spawn、改 webui;几周 | webui 若程序化驱动 CC-on-Max = 封号红线 |
| **C · 维持现状(brain-center 派 headless 舰队)** | 不动 | 每 worker 掉进 ③ 计量池、烧完硬停 | 贵 + 踩封号史 |
| **D · 全量切 API key** | 无计费陷阱、可全自动 | 违"只用 Max"偏好;真花钱 | 不符当前约束 |

## Decision Outcome

**选 A → B 分阶段**,不是二选一:

1. **Phase 1(现在,几天):上 A。** 复用 chat-graph(`chat-graph-task` 技能 + `cg-approval-hook.mjs` CC 侧 HITL + brief/result 信封),写薄的(半)手动 loop,**CC 保持交互式(②)**。立即把 ③ 的贵账关掉,零风险验证文件契约。
2. **Phase 2(B-lite):** 给 Hermes 加 `memory_/kanban_/skills_` 三组 MCP 工具(先 stdio,CC 本地 `claude mcp add` 挂);**Hermes 在 ① 上思考**(拆解/蒸馏/路由/评估推理),CC 在 ② 上执行。
3. **Phase 3(B 全量):** webui 泛化成 CC 控制台(PTY/terminal),Hermes 彻底变服务。

**贯穿不变量**:**想-便宜(①Hermes/LKEAP)+ 做-flat(②交互式 CC)+ 永不 ③**;同时是成本最优与封号免疫。

### 周边功能在本模型下的归属(全部可撑)

| 周边 | MCP 形态 | 推理跑哪 | flat Max 撑? |
|---|---|---|---|
| notebook manager | 图书管理员 MCP(读/搜/写/存蒸馏) | 蒸馏在①或② | ✅ |
| team manager(roster 23×11) | 读 yaml 查询 MCP(纯数据) | — | ✅ |
| kanban controller pipeline | 卡片/状态/依赖/所有权 = MCP | 拆解在①;执行②逐张拉卡 | ✅(传送带)/ ❌(无人 swarm) |
| team evaluation | 暴露 eval 结果;模型段路由① | ① | ✅ |
| 外围拓扑(连机/库) | a-browser/a-win/a-cu、lark/gh **本就是 MCP** | 工具手不调 Anthropic;推理是 CC② | ✅✅ 更干净 |

## Consequences

- **好**:routine 成本回到"想-便宜 + 做-flat";免封号;外围拓扑变干净(CC 直接 `claude mcp add` 远程手);护城河资产(roster/HITL/ADR/记忆/notebook)原样保留;贴合"执行层随时可换"。
- **坏 / 代价**:**flat Max 上没有无人值守的 CC 执行舰队**——大脑可 7×24 廉价思考(①),但"手"的执行要么你在环里(②),要么掉进③计量池。吞吐受"你在环里"限制。Phase B 需要净新工程(MCP 工具/传输/webui 改造)。
- **后续动作**:
  - 维持成本门:`team/scripts/cc.sh` 默认关、`engines.yaml` invoke 经 guard。
  - Phase 1:把 chat-graph 的 brain 侧扫描-派发 loop 落进本 repo(手动/半手动)。
  - Phase 2:实现 `hermes mcp serve` 的 `memory_/kanban_/skills_` 工具(现仅消息桥),传输上 streamable-HTTP。
  - 评估系统(`team/eval/`)模型段确保路由①,不走②/③。
  - 若未来要"无人值守执行",显式预算③信用池或切 API(选项 D),并 `cc.sh on/off/lock` 管控——不得绕计量(回封号红线)。

## Links

- **决策依据(本仓)**:`docs/research/team-eval-system-research.md`(评估体系)、`AAAAA_文档.md`、`docs/super-team-map.md`、`docs/hitl-governance.md`、`team/HANDS.md`、`team/engines.yaml`、`external/router/oauth-haiku-shim/README.md`(封号复盘)、`team/scripts/{cc.sh,cc-headless-guard.sh}`。
- **6-15 计费(已核实)**:[TechTimes](https://www.techtimes.com/articles/317625/20260602/anthropic-ends-subscription-subsidy-agents-june-15-credit-pool-replaces-flat-rate-access.htm) · [Zed 博客](https://zed.dev/blog/anthropic-subscription-changes) · [codersera 指南](https://codersera.com/blog/anthropic-june-2026-billing-change-claude-code/) · [The New Stack](https://thenewstack.io/anthropic-agent-sdk-credits/)
- **MCP / Agent SDK 架构(锚点)**:[Anthropic: Introducing MCP](https://www.anthropic.com/news/model-context-protocol) · [Building agents with the Claude Agent SDK](https://www.anthropic.com/engineering/building-agents-with-the-claude-agent-sdk)
- **Direction B 先例**:[mem0/OpenMemory 记忆-MCP](https://mem0.ai/openmemory) · [claude-task-master 任务-MCP](https://github.com/eyaltoledano/claude-task-master)（其 `claude-code` provider 走③,故只借存储骨架）
- **反向声音(诚实留档)**:[Cognition: Don't Build Multi-Agents](https://cognition.ai/blog/dont-build-multi-agents)
- 依赖 ADR:0001(本项目采用 ADR-as-code)
- Kanban: （本决策在重构会话直接拍板,无对应卡)
