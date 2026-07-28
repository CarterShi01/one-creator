---
doc: design
title: "Hermes Card 的源头 — Task 进入 Kanban backend 后的 4 个发起面"
status: current
adrs: ["0020", "0019", "0004", "0077"]
last_reconciled: "2026-07-28"
---

# Hermes Card 的源头

> **边界更正(ADR 0077):**系统级 Task 由 A2A Message/Brain MCP Task API 创建;本文只回答
> “Task 选择 Hermes Kanban backend 后,内部 Card 怎么产生”。Hermes vendor 内部仍叫 Task,
> OC adapter 出口统一称 HermesCard,避免两个 task_id 混淆。
>
> 当前状态。"Card 怎么产生"(本文)和"Card 产生后怎么执行"([`execution-model.md`](execution-model.md))是两层。
> 卡有 4 个源头,**任一都喂同一个执行后端**。决策史:ADR 0020(交互/控制面拆,已 superseded;其 plan_request 部分已退役)、0019(workflow)、0004(project)。

## 0. 先问:这要不要成为 Task、要不要进入 Hermes backend?

**Task 与 Hermes Card 都不是默认动作。** 简单即时交互可只返回 Message;需要跟踪才建 Task。
Task 只有需要 Hermes 的 DAG/dispatcher/run-id 时才绑定 Kanban backend。看板/bridge 有协调成本
(落卡→调度→bridge 占位→回写),它换来的是**异步 / 依赖图 / Hermes 调度**:

| 活的性质 | 怎么干 |
|---|---|
| **单人 · 当场 · 一气呵成**(坐在 CC 里现在就做完) | **不上板**,plain CC 直接做(最丝滑)。重型协调路径别拿去干轻活 |
| **跨时间但自己做** | 建 self Task,不必上 Hermes 板 |
| **跨手 / 跨人但无需协调** | 建 peer-delegated Task,不必上 Hermes 板 |
| **需要 Hermes 拆解/DAG/dispatcher** | Task 绑定 Hermes backend,生成 Card(s) |

→ 现行兼容入口仍是 `/work plan` + `team_commit`;Task Plane 上线后 `/work new/delegate`
走中立 Task,只有 `/work plan` 显式选 Hermes coordinator/backend 才落 Card。
对齐使命"只缝不造、glue-only":**拿看板去干同步活 = 付了协调税却没拿到异步红利**,是反模式。

## Hermes backend 现行 4 个 Card 源头

| 源头 | 谁拆(规划脑) | 落卡单写者 |
|---|---|---|
| ① **OC chat**(webui) | **Hermes** 自己(orchestrator profile 跑 LLM,或原生 aux `kanban_decompose`) | Hermes |
| ② **CC 意图通道** | **你 + Opus**(在 CC 座舱里,就着 repo 上下文拆) | `team_commit`→`stage_plan`(:8932 脑,单写者) |
| ③ **workflow / cron**(ADR 0019) | 声明式 DAG 模板实例化 | dispatcher / 脚本 |
| ④ **手动建卡** | 人 / 脚本直接 `kanban_create` | 调用方 |

**系统里只有一个代码层面的自动拆解器 = 原生 `kanban_decompose`**(①用;②想自动拆时丢一张 triage 卡也走它)。

## 源头② = 借用 CC 的大脑拆卡(Hermes kanban 只借壳)

**②不调任何代码拆解器**——你坐在 CC 的 Opus 里,和它在对话里把活拆好,`team_commit(subtasks)` 把定稿落卡。
(历史上曾有自造的便宜①拆解器 `think_tools.decompose_goal` + `plan_request` 预览工具,**已整删** —— 座舱里有最强脑,不需要更笨的预览器。)

| | 谁拆 | 大脑(brain-mcp)的角色 |
|---|---|---|
| ① OC chat | Hermes(原生 LLM/aux) | 规划者 + 写者 |
| ② CC | **Opus(你的 CC)** | **只是单写者** —— `team_commit→stage_plan→decompose_triage_task`,照定稿往板上写,不动脑 |

→ 对②,Hermes kanban 退化成**管道 + 状态机的壳**(claim/run-id/dispatch/bridge/取消),规划智能挪到 CC。

### 两条底层调用链
```
①  你→Hermes(LLM 拆)→ kanban_create / 原生 kanban_decompose ─┐
②  你+Opus 在 CC 拆 → team_commit → stage_plan(脑只单写) ────┴→ decompose_triage_task → 板 → 后端
```
最后一段 `decompose_triage_task→板→dispatcher→bridge→执行` 完全相同;只差最上面"谁拆"。

### ①↔② 等价性
- **下游完全等价**(同一落卡原语 + 同一执行后端)。
- **上游不等价**:谁拆(Hermes / 你+Opus)、大脑角色(规划者+写者 / 只写者)、几个窗口(webui→CC / CC 一座)、能否落板前改(②在对话里改,①卡已落只能板上改)。

## 两维对齐(profile + project,必须和①一致)

②拆出的卡必须落到**同一套 profile** 和**同一个 project**,否则两源头貌合神离:

1. **profile(assignee)对齐**:`stage_plan` 复用①**完全相同**的 valid-set + 改写逻辑(`vendor .../kanban_decompose._build_roster` / `_normalize_assignee_choice` / `_resolve_default_assignee`)—— Opus 拼错或写"装没装"的角色 → 自动改写成 `default_assignee`,和①一模一样,**不会带无效 assignee 落板搁死**(否则 dispatcher 判 `nonspawnable` 永不 bridge)。
   - 真相源链:`team/core/roster.yaml` →(`gen-profiles`)→ 已装 profiles(`hermes-home/profiles/`)。**漂移防线**:改 roster 后必须重跑 `install-team`,否则两端 valid-set 脱节。
2. **project(board)对齐**:`team_commit` 走 `P.resolve(ctx, project, board)`(`brain-mcp/registry/project.py:188`:CC roots/cwd→slug→board)。与①对齐靠两侧 resolver 对同目录算同 slug,杠杆 = 项目根 `.oc/project` marker = board slug(ADR 0004)。

## 待补
- 源头②完整 happy-path(commit→bridge→执行→完成)无贯通 e2e。

## 关联
- ADR 0020(意图通道起源,superseded:plan_request 退役、核心并入本章 + [`control-plane.md`](control-plane.md))· 0019(workflow 定义层)· 0004(project resolver)。
- ②借 CC 大脑这个 post-0020 精化目前只在 git(`b1b2399`)+ 本章,**尚无专属 ADR**(待补)。
- A2A Task 创建源、平级委派与 backend binding 见 [`task-plane.md`](task-plane.md)。
