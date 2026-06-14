---
doc: design-index
title: "OC 系统模型 — 总览(章节地图)"
adrs: ["0009", "0016"]
last_reconciled: "2026-06-15"
---

# OC 系统模型 · 总览

> **OC 当前状态的设计总览(单一真相源)。** 细节在分章节;本页只给一页心智模型 + 章节地图。
> "为什么这么决定"的历史在 ADR(过期的已标 banner);"实际怎么跑"以代码为准(各章引 file:line)。
> 文档体系 + ADR↔章节机制见 [`README.md`](README.md)。

## OC 是什么(定义 + 远景)

> **OC 是一人公司的 AI 操作系统:一层薄 glue,把"脑—兵团—手"缝成一个能复利放大、永不锁死的运转系统。**
> **它把"一个人"放大成"一家会自我进化、永不锁死的公司"** —— 脑是可移植的中枢,手是可换的兵团,OC 只是那道让它们协作的薄缝。

三层结构:

- **脑**(原生 Hermes,跑便宜可换的非-Anthropic LLM):持有**可移植记忆** + **一支 super-team**(`roster` → 原生 profile)+ **看板编排** + **自学习/自进化闭环**。= 思考 / 记忆 / 编排,**落脑**。
- **手**(可换、可叠、跨机的执行层):执行 / 交互 / 并当强推理脑。**= 落手**。
  - 引擎:CC(现行)· Codex(`engines.yaml` planned)· 未来 X;`roster.hand` 决定每角色坐哪只手。
  - 四层万能手:官方通道 / 浏览器(a-browser)/ Windows UIA(a-win)/ computer-use(a-cu)。
  - 跨机:Ubuntu(CC,设计权威)+ Windows(Codex+四层 MCP,执行)+ Mac + iPhone,同一私 tailnet,**git 当总线**。
- **缝**(OC 真正持有的那点 glue):`bridge` 占位 worker / `persona` 闸 / `roster`+`gen-profiles` 物化 / `reflux` 回流 / 多项目 resolver。把脑和**任意一只手**接起来,用原生 kanban 当 source-agnostic 管道。

组织原则:

- **控制面落脑 / 交互面落手**(见 [`control-plane.md`](control-plane.md))。
- **一脑、N 项目、N 可换手、记忆复利、系统自进化**:一个 Hermes 实例 + 每项目一个 workspace + 两层记忆(全局跟你走 / 每项目隔离);经验经 `reflux` 复利累积;`oc-revolution` 让系统提案自己的架构演进。
- **铁律 = "能借就借、只缝不造"**:Hermes / CC / Codex 已有的绝不重造 —— **OC 的价值在于拒绝造什么**(不造→不锁死→能力可无限放大而不被具体技术绑架)。

> 现状 vs 远景:**现行主路** = 单 CC 手 + 原生 Hermes + bridge;**蓝图/在建** = Codex 及四层手多引擎(engines.yaml DRAFT)、super-team ~75 角色(现 23×11)、自进化稳态运行(reflux 设计闭合·未证实)。第一个真产品 = **monge-ai**(传统蒙文,内蒙中老年,语音优先)。

## 一页心智模型

- **OC = 一个原生 Hermes 实例 + 一层薄 glue。** 选非派卡 profile = 日常自主 LLM loop;选派卡 profile(orchestrator)= 拆卡进 kanban。
- **卡有 4 个源头**(OC chat / CC 意图通道 / workflow / 手动),**任一都喂同一个 source-agnostic 执行后端**。
- **执行后端按 assignee 的 `hand` 分叉**:`hand=none` → 内部 LLM worker(原生,OC 几乎休眠);`hand≠none` → **bridge 占位进程 + 人在 CC 执行**(OC 自加,日常主路)。
- **控制面落脑 / 交互面落手**:大脑是 board 控制结构唯一写者(`plan_commit`),CC 是主座舱。
- **源头②借用 CC 的大脑拆卡**:自造拆解器(think_tools/plan_request)已删,系统只剩原生一个拆解器;Hermes kanban 对②退化成"管道+状态机的壳"。
- **全部 HITL 治理拦截已移除**(1.0 未跑通前过早):真闸 = 执行时人在 CC + CC permission。
- **学习回流(reflux v2)**:记忆按项目共享、skill 按职责私有回流回脑;设计闭合、运行未证实。

## 章节地图

| 章节 | 内容 | 主 ADR |
|---|---|---|
| [`execution-model.md`](execution-model.md) | 两运行模式 · 2.a 内部 worker · 2.b bridge · source-agnostic 后端 · 取消 | 0009 · 0010 |
| [`card-sources.md`](card-sources.md) | 卡 4 源头 · ②借 CC 大脑拆卡 · ①↔②等价性 · profile/project 两维对齐 | 0020(superseded) · 0019 · 0004 |
| [`control-plane.md`](control-plane.md) | persona 两实例 · plan_commit 单写者 · 五条铁律 · 已移除的 HITL/think_tools | 0011 · 0008 · 0009 · 0020(superseded) |
| [`learning-loop.md`](learning-loop.md) | reflux v2 · 记忆/skill 分层 · 诚实边界 | 0021 · 0005 |

## 还没成章的层(待建)
multi-project(`project.py`/registry/sync,ADR 0004)· team-roster(`team/`,ADR 0007)· workflow 定义层(`workflows/`,ADR 0019)· deploy/触达(happy relay/derper/飞书,ADR 0018)。这些目前散在代码 + ADR + 记忆,尚未提炼成设计章节。

## 姊妹文档
- `docs/oc-cc-bridge-mechanism-choice.md`:bridge 占位 vs 自拉选型 + 卡/profile/skill-mcp 三平面(深挖)。
- `docs/oc-1n-modeling/reflux-v2-design.md`:reflux v2 设计。

---
*历史 / 变更记录不进本设计文档:决策史在 ADR(`docs/adr/`),代码演化在 git。本文只述当前状态。*
