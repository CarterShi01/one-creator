---
id: "0053"
title: "用量遥测:三层收敛(leaf-mcp→gateway / role→board / skill→per-hand OTel adapter)+ OTel 对齐 + 中立 event"
status: accepted
date: 2026-07-01
decision: "把 OC 用量计数(popcon,ADR 0051)的【采集机制】定成【三层收敛 + OTel 对齐 + 中立 event + per-platform adapter】,取代原 E11 的『CC PostToolUse hook + agentgateway 日志折叠』(那是 CC 专属 + 重造 CC 原生 OTel)。三层各有天然汇聚点:① **leaf 服务 mcp → agentgateway**(`agentgateway_mcp_requests_total`,单一汇聚、所有手过它;**通用型 mcp(serena/github/notion…)+ 系统 mcp(tags:[system] team-ops/workflow-ops)= 正当特例**:直连/stdio、不经 gateway、且本就不靠 usage 排序——与 tier 咬合);② **profile/role → brain-mcp/board**(派工单写者,ADR 0009/0010;已 live 经 `checkup --usage`);③ **in-hand skill(本质不可收敛)→ 各手薄 adapter**:CC=原生 OTel(tool_decision/tool_result 带 skill+tool 名)· Hermes 原生=脑内进程直接观测(它就是脑,**内部不经 brain-mcp**——brain-mcp 是『手→脑』对外包装)· Codex=OTel-logs(`codex exec` 有 logs 无 metrics,issue #12913)。**中立 event schema = `oc_usage {name,kind,hand,outcome,ts}`(对齐 OTel GenAI `gen_ai.tool.name`/`agent.name`)**,三源都映成它;**加一个新平台 = 加一个 skill-adapter,台账/排序器(oc_usage/resource_pk)零改**。CC/Codex/agentgateway 全原生发 OTel → **消费而非重造**。"
why: "平台中立的真义 = 【能收敛的收敛,不能收敛的用中立 event + adapter 联邦】,**不是给每个平台写 hook**。原 E11 的 CC-hook 方案两错:① CC 专属(Codex 无 hook、Hermes 是脑本身),不可移植——正撞创始人『不锁死 + 适配 cc/codex/未来平台』;② 重造 CC 已原生发的 OTel(tool_decision 事件本就带 skill/mcp 工具名)。深挖 live 拓扑得出三层各有天然汇聚:leaf-mcp 在 L2→L3 的 agentgateway(它此刻就在发 `mcp_requests_total`)、role 在 board 单写者、skill 只在手内(gateway/brain 都看不到,不可收敛)。业界标准 = OpenTelemetry GenAI 语义约定(`execute_tool` span + `gen_ai.tool.name`;LangChain/CrewAI/AutoGen 原生发、Datadog/Honeycomb 原生收);CC 原生 OTel、agentgateway 原生 OTLP+Prometheus、Codex 原生 OTel(但 exec 模式无 metrics)→ 对齐它、收它。**通用型/系统 mcp 直连是正当特例不是缺陷**:它们是 universal/tier-0/OC 自有控制件,本就不靠 usage 排序 → 『绕开 gateway 的那一类』正好 ==『不用 usage 排的那一类』,和 tier 完美咬合。"
design_refs: ["resource-model", "resource-model-execution-plan"]
depends_on: ["0051", "0044", "0047", "0009"]
related_to: ["0010", "0034", "0048", "0052"]
deciders: [founder, architect]
tags: [usage, telemetry, popcon, opentelemetry, agentgateway, platform-neutral, adapter, multi-platform, glue-only]
agent: architect
model: claude-opus-4-8
session: "2026-07-01 用量遥测重设计(业界对齐 OTel + 平台中立:cc/codex/hermes 三平台)——推翻 E11 的 CC-hook"
---

# 0053. 用量遥测:三层收敛 + OTel 对齐 + 中立 event

> 决议来自 [`resource-model.md`](../design/resource-model.md) §11 + [`resource-model-execution-plan.md`](../design/resource-model-execution-plan.md) E11(重设计)。精化 ADR 0051(usage/popcon)的**采集**机制。

## 一句话(Y-statement)

在 _OC 的 usage count(ADR 0051)必须适配 cc/codex/hermes 三平台、且未来平台零改_ 的语境下,面对 _原 E11『CC PostToolUse hook』既 CC-专属又重造 CC 原生 OTel_,我们决定 _按【三层收敛(leaf-mcp→gateway · role→board · skill→per-hand OTel adapter)+ OTel 对齐 + 中立 event】采集_,放弃 _per-平台 hook / 假设单一万能汇聚点_,以达成 _平台中立(加平台=+1 adapter)+ 业界 OTel 对齐(消费不重造)+ 与 tier 咬合(通用/系统 mcp 不排)_,接受 _采集器是新工件 + Codex exec 无 metrics 靠 logs 派生 + leaf-mcp 真流量收敛依赖 0044/0047 统一部署进度_。

## 为什么 / 取舍

**三层,各有天然汇聚点(能收敛的收敛):**

| 层级 | 数什么 | 收敛点 | 平台差异 |
|---|---|---|---|
| **MCP·leaf 服务** | lark/playwright/a-* 的调用 | **agentgateway**(`mcp_requests_total`;L2→L3,ADR 0044/0047) | 无(过 gateway 的都数到) |
| **MCP·通用/系统** | serena/github/team-ops… | (**正当特例**:直连/stdio) | universal/tier-0 → **不排 usage** |
| **profile/role** | 角色被派工/spawn | **brain-mcp/board**(单写者,ADR 0009/0010) | 无;已 live `checkup --usage` |
| **skill**(不可收敛) | in-hand 激活 | **各手 adapter** | CC=原生 OTel · Hermes=脑内 · Codex=OTel-logs |

**取舍:**
- **为什么不 per-平台 hook**:CC-hook 不可移植(Codex 无 hook / Hermes 是脑)+ 重造 CC 原生 OTel。中立 = 收敛点中立 + 少数联邦点用 adapter 映成**一个中立 event**。
- **为什么对齐 OTel**:业界标准(GenAI semconv);CC/Codex/agentgateway 都原生发 → 收即可。**brain-mcp 是对外包装,Hermes 内部不经它**(它就是脑)。
- **通用/系统 mcp 绕 gateway = 特性不是 bug**:它们 universal/tier-0,不靠 usage 排 → 绕开的那类正好是不排的那类(咬合 tier)。
- **Codex 短板诚实**:`codex exec` 有 logs 无 metrics(issue #12913)→ skill/mcp count 靠 logs 派生,较费,排 CC/Hermes 之后。

## 后果

- **好**:① 平台中立(加平台=+1 skill-adapter,`oc_usage`/`resource_pk` 零改);② 对齐业界 OTel(消费不重造);③ cc/codex/hermes 三平台覆盖;④ 与 tier 咬合(通用/系统不排 usage);⑤ `oc_usage` 中立 schema 本就对(review 已验),不动。
- **代价**:① 采集器新工件 = agentgateway scraper + 3 个 skill-adapter(role 层已在 board);② Codex exec 无 metrics → 靠 OTel-logs 派生,排后;③ leaf-mcp 真流量收敛到 gateway 依赖 ADR 0044/0047 统一部署进度(未满前该部分由各手 OTel 兜)。
- **改了哪些设计章节**:`resource-model-execution-plan.md` E11(写方重设计,取代 CC-hook)· `resource-model-deploy-runbook.md` E11 段(替换 CC PostToolUse hook + 日志折叠)· ADR 0051(其 usage 采集据本 ADR)。

## 关联
- design:[`resource-model.md`](../design/resource-model.md) §11 · [`resource-model-execution-plan.md`](../design/resource-model-execution-plan.md) E11。
- ADR:0051(usage/popcon = 本 ADR 精化其采集)· 0044(agentgateway=leaf-mcp 汇聚)· 0047(substrate/资源分层;通用/系统=substrate-ish)· 0009/0010(board 单写者=role 汇聚)· 0048(两模式)· 0052(external-source)。
- 代码锚点:`team/materialize/resolve/oc_usage.py`(中立 event/台账,不改)· `team/team-ops/recommend/resource_pk.py`(排序,不改)· `team/team-ops/checkup.py`(role 层 `--usage`,已 live)· `external/gateway/agentgateway/`(`:15020` `mcp_requests_total` scraper=新)· per-hand skill-adapter(CC OTel 收 / Hermes 脑内 / Codex logs=新)。
