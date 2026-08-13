---
id: "0031"
title: "workflow 引擎 build-vs-buy:留薄声明层 workflow.py 编排 profile,不上 n8n/外部引擎(约束驱动)"
status: superseded
date: 2026-06-18
decision: "为'workflow 自动叫起 profile'保留自建薄声明层 workflow.py(ADR-0019:骑原生 kanban parents、FK 到 roster、cron 触发、webui 看板即其 UI),不把 n8n 或任何外部 workflow 引擎(Temporal/Prefect/Windmill…)提拔为 profile 编排器。n8n 仅可作【可选、headless、UI 不露面】的边缘 SaaS 集成适配器(webhook→建卡),非大脑。Temporal 这类 durable execution 引擎设为 tripwire:仅当出现长跑/有状态/跨小时-天 durable 重试+补偿(saga)需求时再评估。"
why: "约束集决定结论:① 不新增用户交互 UI(已有 webui/CC/Codex/飞书/notebook 五处);② kanban 单底座 + board 单写者(ADR-0009/0010);③ glue-only。任何外部 workflow 引擎都强行带来三样违约:自己的 UI(n8n 编辑器嵌入=付费 Embed/OEM License + 自建租户治理;Temporal/Prefect 各自带控制台=第 6 个 UI)、自己的并行执行+调度+状态库(与 kanban 争底座)、要么旁路要么再桥回 kanban。而 workflow.py 的运行态【就是 kanban 卡】,webui 已经画(DAG fork 自 board.edges),已满足全部三条。n8n 还逆 grain:其 AI Agent 节点想自己当 agent runtime(LangChain),不是去 spawn 你的 Hermes profile。"
design_refs: []
deciders: [founder, architect]
tags: [workflow, orchestration, build-vs-buy, glue-only, n8n, single-source-of-truth]
depends_on: ["0019"]
related_to: ["0009", "0010"]
superseded_by: "0116"
agent: architect
model: claude-opus-4-8
session: "2026-06-18 workflow 引擎选型(n8n vs 自建 vs 纯引擎)"
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0116](0116-workflow-retired-into-team-skill-sedimentation.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0031. workflow 引擎 build-vs-buy(留薄声明层,不上外部引擎)

> **一句话(Y-statement)**:在"已有 n8n 框架 + 自建轻量 workflow.py,二者都能跑"、且系统有三条硬约束(不新增 UI / kanban 单底座 / glue-only)的背景下,面对"该用哪个来自动叫起 profile"的问题,我们决定**保留 workflow.py 作 profile 编排器、不提拔 n8n 或任何外部 workflow 引擎**,放弃"上 n8n 当编排器"和"上 Temporal/Prefect 等纯引擎",以达成编排复用 kanban 底座 + webui 既有看板 UI、零新增服务/交互层,接受"放弃外部引擎的可视化编辑器与生态连接器(留作边缘可选)"的代价。

## 为什么 / 取舍

**约束集合恰好排斥外部引擎**——不是"自研更好",是外部引擎每个都在硬约束上结构性失分:

| 标准(本系统硬约束) | workflow.py(ADR-0019) | n8n 当编排器 | Temporal/Prefect 等纯引擎 |
|---|---|---|---|
| 不新增 UI(必须在 webui 内) | ✅ 运行态=kanban 卡,webui 已画 DAG | ❌ 嵌入=付费 Embed/OEM License+自建治理;headless=丢掉其全部价值 | ❌ 各自带控制台=第 6 个 UI |
| kanban 单底座(board 单写者) | ✅ 骑原生 `parents`,只是又一个卡源 | ❌ 自带执行+调度+状态库,并行 kanban | ❌ 各自 durable 引擎+状态存储 |
| glue-only / 能用起来 | ✅ 一脚本+FK roster,已 wired | ⚠️ 多一常驻服务+DB;且 AI 节点想自己当 runtime,逆 grain | ⚠️ 写 SDK worker、跑 worker 集群,重 |

业界坐标([Future AGI 2026](https://futureagi.com/blog/best-ai-agent-orchestration-platforms-2026/) · [AgentMarketCap: LangGraph vs Temporal](https://agentmarketcap.ai/blog/2026/04/08/langgraph-vs-temporal-long-running-agent-workflows-2026)):n8n/Temporal/Prefect = "workflow-first" 引擎(agent 当 durable task);LangGraph/OpenAI Agents SDK = "code-first"。**workflow.py 就是一个极薄的 workflow-first 引擎,只是执行设施复用 Hermes kanban、UI 复用 webui** —— 别人买整套平台,这里 80 行脚本骑既有底座拿到同样的"声明式 DAG + cron + 自动派活"。

n8n 实证([n8n OEM/embed docs](https://docs.n8n.io/embed/white-labelling/) · [ZenML: LangGraph vs n8n](https://www.zenml.io/blog/langgraph-vs-n8n)):嵌入界面需商业 Embed License + 自建租户/身份/治理;headless 用则只剩一个重执行引擎+DB,做 kanban+cron 已做的事;其 AI Agent 节点基于 LangChain 自当 runtime。

## 后果

- **保留** workflow.py 作 profile 编排器(现状见 `docs/design/workflow.md`)。
- **n8n 降级为边缘可选**:仅当有外部 SaaS 事件摄取需求时,headless 跑、UI 不 surface、`HTTP Request` 调 brain-mcp 建卡(=又一个卡源,`card-sources.md`),然后退场;无此需求则不上。
- **Temporal tripwire(本 ADR 主动留的复查条件)**:出现长跑/有状态/跨小时-天 durable 重试 + 补偿(saga)+ 定时器 + exactly-once 需求(kanban+parents 撑不住)时,再评估 durable execution 引擎。**现在不需要,别提前上。**
- **结论对薄 DAG 库同理(澄清,非平台专属)**:即便是 headless、可嵌入的纯 DAG 库(daglib / Hamilton / Conveyor 等,非 Airflow/Prefect 那种带 server+UI 的平台),也不集成——因为"纯 DAG 控制面"这个功能 kanban(`task_links`/`parents`)已提供,且更整合(webui 可视 + dispatcher spawn + 持久态 + 人闸);外部库只给单进程拓扑排序,还需把这些全桥回 kanban = 更多活、更少整合、多一底座。判据见 `docs/design/workflow.md`「为什么不集成纯 DAG 插件」。
- 代价:放弃外部引擎的可视化编辑器与 400+ 连接器生态(只在边缘按需取用)。
- 改了设计章节(=`design_refs`):新建 `docs/design/workflow.md`。

> 注:这是**决策档案**,不是现状参考。workflow 层**现在**怎么设计的看 `docs/design/workflow.md`;本文过期会被加历史 banner。
