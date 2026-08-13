---
id: "0019"
title: "工作流定义:OC 的声明式可复用编排模板层(workflow.yaml + 原生 swarm 泛化)"
status: superseded
date: 2026-06-13
design_refs: ["card-sources"]
deciders: [founder, architect]
consulted: [dev, pm]
informed: [qa]
tags: [architecture, workflow, orchestration, kanban, as-code, glue-only]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-13 10 路 subagent 调研工作流定义抽象与面板"
trigger: "founder 发现系统缺『工作流定义』抽象+面板,要求 10 路 subagent glue-only 调研"
supersedes: null
superseded_by: "0116"
depends_on: ["0009", "0016"]
related_to: ["0013"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0116](0116-workflow-retired-into-team-skill-sedimentation.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0019. 工作流定义:OC 的声明式可复用编排模板层

## Context and Problem Statement

OC(one-creator)的 as-code 脊柱目前只有两端,中间断了一节:

- **设计时(声明,as-code 真相源)**:`team/core/roster.yaml`(谁)· `skill/mcp`(怎么做单步)· `cron`(何时触发)。
- **运行时(实例,一次性)**:`kanban task + task_links`(这一次跑什么 DAG),由 `kanban_decompose` 现场 LLM 生成、跑完即弃。

创始人感知到一个缺口:**一个【声明式、可保存、可复用】的"工作流定义"抽象**——把"一类反复发生的多步活儿"固化成可版本化的蓝图,区别于 `decompose` 的 per-goal 现场生成。他在 hermes-studio 与其他个人开源项目里见过这一环节,但不清楚:① 它在 OC 属哪层抽象、怎么用;② glue-only 下如何在现有系统上建;③ 最终怎么用起来。

铁证两条,证明这条断层真实存在:

- `vendor/hermes-studio/src/types/workflow.ts` 的 `Workflow{tasks[],edges[]}` 是**声明式存盘 DAG**(设计时,可复用);`vendor/hermes-agent/hermes_cli/kanban_decompose.py` 是 **LLM 现场生 DAG**(运行时,即弃)。二者**形状同构、时态相反**——这正是缺口。
- 原生 `vendor/hermes-agent/hermes_cli/kanban_db.py:1013` 的 `task_runs.step_key` 列注释自陈:"v2 of the kanban schema will use step_key to drive per-stage workflow routing; in v1 the column is nullable and unused"。**原生承认这层该有、但只留了槽没接线。**

本 ADR 决断:工作流定义在 OC 属哪层、复用谁建、怎么用起来。

## Decision Drivers

- **glue-only**:极大复用开源/原生,只写让流程跑通的薄 glue;任何"自研一个引擎/服务"的冲动先停下找现成件。
- **Hermes-中心**:Hermes 是唯一编排者(decompose/dispatcher/cron 已全包);外部手 = report-only 异步 subagent。任何想"自己当大脑、自己 spawn agent、自己持久化任务状态"的候选 = 反模式。
- **kanban 单写者**:board 是任务真相的唯一写者。工作流定义只能**声明**,展开后仍由大脑经 `create_task` 写卡;定义文件本身不持有任务状态。
- **as-code**:声明真相源是 git 里的文件(对齐 `roster.yaml`/ADR),可 PR、可 validator、冲突即编译失败。
- **一致性不变式**:引用漂移(role↔roster、skills↔已声明能力、parents↔环)必须写成 CI 规则、漂移即红(对齐创始人硬偏好 `consistency-invariants-as-ci-rules`)。
- **最低一次性成本 + 最低维护负担**:不引新服务、不引新 DB、不维护移植层。

## Considered Options

口径对齐:**OC 缺的不是"又一个 orchestrator"**(Hermes 自己就是),缺的是**声明式、可保存、可复用的"工作流模板"层**。因此评判标尺不是"谁引擎最强",而是"谁能 glue-only 当一层无状态的『模板定义 + 触发』、绝不抢 Hermes 编排权和 kanban 写权"。

| 选项 | 抽象/复用什么 | 契合 Hermes-中心 + 单写者 | as-code 友好 | 一次性+维护成本 | 硬伤 |
|---|---|---|---|---|---|
| **C1 复用 studio Visual Workflow Builder** | 整套 DAG 画布 + **前端拓扑调度引擎** | ✗ 低 | ✗ 落盘 `.runtime/workflows.json` 非 git-first | 高 | **前端当编排器**(浏览器持 DAG 状态/推进)= OC 已退役的 CC-中心模式;强依赖 webui 不存在的 crew/SSE/BFF 路由,组件无法移植;studio 当前因 agent 拆 server 而"暗" |
| **C2 复用 n8n** | iPaaS 可视画布 + webhook 触发(已 profile-gated) | ◔ 是"手"不抢编排,但走**确定性 SaaS 节点** | ✗ 可视为主、非 git-as-code | 低(沉没成本≈0) | **走错类**:n8n 是 B 类 iPaaS,节点是无脑确定性动作,**不做需 LLM 判断的跨角色 agent 协作 DAG**;填的是"CC 不常驻/不监听事件"的洞,与本缺口正交 |
| **C3 复用外部 OSS 库**(Kestra/Windmill/Temporal/LangGraph 等) | 引一个新声明式/durable orchestrator | ✗ 引擎想当编排/状态权威 = 双写者 | ◑ Kestra/Windmill 的 YAML flow 最干净 | 高(新服务+DB+法务+学习) | Temporal/LangGraph/CrewAI **抢权或与 decompose 同生态位 = 重复造轮子**;Kestra/Windmill 是 n8n 那格(确定性步骤)的治理升级版,**执行内核原生已 100% 具备**,再引一个 runtime 是净负担 |
| **C4 纯 as-code `workflow.yaml` + 原生 decompose/swarm**(推荐) | 一份 `workflow.yaml`(节点+依赖边+每节点 role/skills)+ ~120 行 instantiate 函数,泛化 `kanban_swarm.py` 展开成 kanban task-DAG | ✓ 满分:展成 kanban task+task_links,board 仍唯一写者,大脑唯一编排 | ✓ 满分:与 roster.yaml/ADR 同构,直接套 git/PR/validator | ✓ 最低:无新服务/DB/引擎,~120 行 glue | 无编辑器(但 webui kanban 已可视化实例化后 DAG) |

加权判断(契合主轴 ×3 / as-code ×3 / 成本+维护 ×2 优先):**C4 ≫ C2 > C3 > C1**。

## ⚠️ 前置发现:原生【已在建】工作流执行底座(2026-06-13 深核上游,改变本决策的前提)

`git fetch` 上游 `NousResearch/hermes-agent`(最新 v2026.6.5)发现:**OC 的 hermes-agent pin 落后上游 11,434 个 commit**,而上游**已经把工作流接进 kanban 内核**:

- **`tasks.workflow_template_id` + `current_step_key` 成了真列**(`kanban_db.py:769/1009` + migration `:1648` + CLI `--workflow-template-id` 过滤 `kanban.py:408`)。当年只留槽的 `step_key`(本 ADR Context 引的"v2 per-stage workflow routing")**已落地接线**。任务现在能按工作流模板分组、按步骤路由。
- → **原生方向板上钉钉:会原生支持"工作流模板化的任务 + 分阶段路由"。**

但**定义/编辑层原生还没有**(同样核实):无 `workflow_templates` 表、无 yaml loader、无"创建/保存可复用工作流"的 CLI;`workflow_template_id` 仅由 dashboard plugin_api 作为参数接收,decompose/swarm 不写这俩列;原生 kanban dashboard(`plugins/kanban/dashboard/dist/index.js`,manifest 自述"拖拽协作板")字符串里零 workflow/designer。**web 传的 "AI Workflow Designer with DAG" 经源码核实不实(DeepWiki 臆测),勿信。**

**净结论:原生在落地工作流的【执行/追踪底座(列)】,但【声明式定义/编辑层】还没有。** 这正是 OC 该补的那半——但**必须骑原生的列、不能造平行抽象**(否则即 0016 退役的反模式)。

## Decision Outcome

**选 C4(native-aligned 修正版)—— as-code `workflow.yaml` 定义层 + instantiate 实例化,但实例化的卡【set 原生 `workflow_template_id` + `current_step_key`】,骑原生执行/追踪/路由底座;不再用 OC 自己的 blackboard 锚。前提:先升 hermes-agent pin(落后 11434,本就必须升)→ 重估升后原生给了什么 → 只补原生缺的"声明式定义层"那一薄缝。**

> **修正要点(因上游已动)**:① 原 C4 的"泛化 `kanban_swarm.py` blackboard 锚"改为"实例化时写原生 `workflow_template_id`/`current_step_key`"——OC 的工作流模板天然骑原生 per-stage routing,未来原生再补编排也平滑对接。② **不急着建**:先升 pin、重估(升后原生可能连定义层/designer 都给了,那 OC 连这薄缝都省);若届时原生仍只有列、没有 as-code 定义层,OC 才补 `workflow.yaml` + instantiate(那是原生留给生态的口子)。③ 其余(属哪层、glue-only、怎么用、与 CC workflow 关系、面板)不变——只是底座从"OC 自维护 blackboard"换成"原生 workflow 列"。

**① 属哪层抽象(精确定位句):**

> **workflow = 一份可保存、可复用、声明式的【角色 × 步骤顺序 × 依赖边 × 触发】编排模板;它先于任何一次运行而存在,被 cron/事件/手动触发时,实例化展开成一张 kanban task DAG(节点→card 引用 roster 角色与 skill,依赖→task_links),由 Hermes 单写者执行。**

它**不是第五个并列层**,而是把已有四层串起来的**编排层 / orchestration layer**,独占的维度是"步骤间的顺序与依赖"——team(只管归属、无序)、skill(只管单步、无序)、cron(只管单点触发、无序)、decompose(有序但 per-goal 现场生、即弃)都不提供。

```
team/core/roster.yaml   = 谁(角色×能力×边界)
skill/mcp          = 怎么做(单步原子)
cron               = 何时(触发)
        ▼  ▼  ▼
   【workflow ← 缺的编排层:把"谁×顺序×触发"固化成可复用蓝图】
        ▼  ▼  ▼
kanban task + task_links = 这一次跑什么(runtime DAG)
```

一句对照判据:**workflow 回答"这类活儿固定怎么走"(模板/设计时/可复用);decompose 回答"这一个 goal 这次怎么拆"(实例/运行时/即弃)。二者同执行内核、互补不替代——固定拓扑走 `workflow.yaml`,新颖不定留给 decompose。** workflow ≈「存盘版的 decompose」≈「`kanban_swarm.py` 去硬编码后的数据驱动版」。

**workflow ⊃ 引用上游四层,不替代任何一层:** 节点 `role` 外键引用 roster 角色、`skills` 外键引用能力层、依赖边展开成 task_links、cron 触发实例化。它是编排消费者,不抢任何一层的权——尤其不抢 kanban 单写者(展开后由大脑写 board,yaml 文件本身不持有任务状态)。

**② glue-only 如何在现有系统上构建(分 4 阶段):**

底层实证(决定 glue 怎么写):`kanban_swarm.py` 的 `create_swarm(conn, *, goal, workers, verifier_assignee, synthesizer_assignee)` 已是"代码硬编码的固定 DAG 模板"——它把 root→并行 workers→verifier→synthesizer 用纯 `kb.create_task(..., parents=[...], skills=[...])` 写进 kernel,共享态走 root 卡的 `[swarm:blackboard]` JSON 注释(零新表)。**OC 的 instantiate 函数 = `create_swarm` 去掉"固定 3 段拓扑",改为"读 yaml 的任意 DAG、按 parents 拓扑建卡"。** 完全在 glue-only 边界内(消费 kernel,不重写)。

- **阶段 0 — schema 冻结(0 代码)**:借 studio `workflow.ts` 的 `{tasks,edges}` 最小形状 + roster as-code 范式,产出 `workflows/SCHEMA.md` + 样例 yaml(节点用内联 `parents` 表达边,直映 `create_task(parents=)`)。验收:能表达"线性 + fan-out + HITL 闸 + 末端确定性动作"四种形状。
- **阶段 1 — instantiate 引擎(~120 行核心 glue)**:新写 `workflows/scripts/workflow.py`(workflow 自成功能域,引擎随域走,对齐 `idp-standards/records/scripts/`),含 `load`(读 yaml + 渲染 `{{inputs}}`)、`validate`(role∈roster / skills∈能力 / parents 无环且存在,漂移即非零退出)、`instantiate`(拓扑序循环 `kb.create_task(...parents=已建父卡id, skills=, assignee=role_to_profile(role))`,HITL 节点注入"完成前须人确认",末尾 `post_blackboard_update` 写审计锚 `{name,version,inputs}`)。验收:跑一次 → board 出现 N 卡 + 依赖边,根节点 ready、其余 todo。
- **阶段 2 — install + validator 进治理链**:新建顶层 `workflows/`(全局复用,跟你走)+ 项目专属放 `oc-hands-workspace/<proj>/workflows/`(随 repo,冲突项目层优先);`install-workflow.sh`(选择性合并,不碰运行态)+ CI 钩子把 `workflow.py validate --all` 接进现有 validator(与 roster owns↔description、ADR status↔superseded_by 同一不变式范式)。验收:把某 role 改成 roster 不存在的名字 → CI 红。
- **阶段 3 — 触发面(0 引擎,纯配置)**:复用原生 cron(`script`/`context_from`/`no_agent` 链)+ webhook 订阅,**不写调度器**。三种触发:手动(`workflow.py instantiate <yaml>`)、定时(`hermes cron create --no-agent --script "...workflow.py instantiate <yaml>"`)、事件(webhook 命中即跑同一 instantiate)。验收:cron 到点自动建出 DAG,dispatcher 下一 tick 自动认领根节点。

**不做的事(已定):** 不引外部引擎(C3,抢权/同位)· 不抄 studio 前端调度(C1,逆 board-单写者)· 不碰 decompose(互补路径)· 不写可视化编辑器(后置)。

**③ 最终怎么用起来(真实场景端到端):**

场景 **「每周竞品调研 → 出报告 → 飞书发布」**:

```yaml
# workflows/weekly-competitor-research.yaml
name: weekly-competitor-research
version: 1
trigger: { type: cron, expr: "17 8 * * 1" }      # 周一 08:17,避开整点
inputs: { competitors: ["对手A", "对手B"] }
tasks:
  - id: research
    role: market-researcher                        # 外键 → roster.yaml
    skills: [deep-research]                         # 外键 → 已声明能力
    prompt: "调研 {{competitors}} 本周动态:定价/功能/营销,逐条带来源链接。"
  - id: draft
    role: content-writer
    parents: [research]                            # 依赖边 → task_links
    prompt: "整理成竞品周报(摘要+逐对手+威胁评级)。"
  - id: review
    role: editor
    parents: [draft]
    gate: human                                    # HITL 闸(对齐 L6 七类硬门)
    prompt: "审稿:事实/语气/合规,过则放行。"
  - id: publish
    role: chief-of-staff
    parents: [review]
    skills: [lark-im]                              # 飞书 MCP 手
    prompt: "把终稿推到飞书『竞品情报』群。"
```

1. **定义+保存**:跨项目复用 → 放顶层 `workflows/weekly-competitor-research.yaml`,`git commit` —— 即 as-code 真相源,可 PR/review/validator。
2. **注册触发**:`hermes cron create --schedule "17 8 * * 1" --no-agent --script "python /workspace/one-creator/workflows/scripts/workflow.py instantiate /workspace/one-creator/workflows/weekly-competitor-research.yaml"`(`--no-agent` = 纯脚本建卡,不烧 token)。
3. **实例化成 DAG**(周一 08:17 自动 / 或手动):instantiate 循环 `create_task(parents=)`,board 长出 `research → draft → review → publish`;root 审计卡 blackboard 记 `{name,version:1,inputs}`。此刻 `research`=ready,其余=todo(被 task_link gate 住)。**board 仍是唯一写者。**
4. **各角色执行**(原生 dispatcher 驱动):dispatcher 扫到 ready 的 `research` → 按 `assignee` spawn 最小权限 subagent(带 `deep-research`)→ done 后 `recompute_ready` 自动放行 `draft` → `content-writer` 接力 → `review` 命中 `gate:human` 卡在"等创始人 YES"(对外发布不自动放行)→ 创始人在 webui kanban 点通过 → `publish` 由 `chief-of-staff` 用 `lark-im` 发飞书。(末端确定性动作亦可改交 n8n webhook 跑——n8n 守"确定性集成"格,正交并存。)
5. **看状态**:全在现有 webui kanban —— 卡的列位置即 DAG 实时进度,卡间 parent 关系即依赖边,root 卡 blackboard 即"哪份 yaml/哪版/什么参数"审计锚。**改流程永远编辑 git 里的 yaml → PR → validator → 下次触发即新拓扑,不在运行态改。**

**面板归属(as-code 真相 / 面板视图):** 真相源永远是 `workflow.yaml`(git diff 审阅),面板是**只读视图**。

★**运行态 DAG 可视化:零成本,已具备**(2026-06 核实)。OC 的 hermes-webui fork(`oc-deploy` 分支)**自建**了 `static/kanban-graph.js`(commit `93b2b61f`+):看板主头 Board⇄Graph 切换,把卡渲染成节点、`board.edges`(=`task_links`)渲染成有向依赖边、dagre 布局成 DAG,并叠**实时角色/handoff 层**(`@assignee` 标签、running 卡脉冲、活跃 handoff 边行军蚂蚁)。它从**通用 `board.edges`** 建边、不关心卡是谁建的——所以 **workflow.yaml 实例化出的卡+`task_links` 就是它直接渲染的对象**:一个跑起来的 workflow,现成的图就当 DAG 画出来 + 显示哪个角色在干。**正因为它与原生看板一一对应,而实例化的 workflow 落在同一块板上,故零改动可复用。**

⚠️ **这是 OC 独有的 fork 能力,非 webui 通用资产**:`git fetch` upstream `nesquena/hermes-webui`(领先 OC pin 217 commit、最新 v0.51.371)核实——**官方至今无任何 DAG/依赖图/workflow 视图**(零 cytoscape/dagre/graph);它只活在 OC fork 的 `oc-deploy`,属自维护分叉(rebase 时须带着走,见 `webui-fork-branch-topology`)。(注:某些聚合站(DeepWiki)曾称官方有 "AI Workflow Designer with DAG"——经源码核实**不实**,勿被带偏。)

**唯一缺口 = yaml 模板预览(实例化【之前】看蓝图),低优先、可不做**(git diff 即审阅)。若要做:webui 已 vendored `cytoscape/dagre/js-yaml`,fork `kanban-graph.js` 渲染 yaml 的 `{tasks,edges}` + 抄 `team.js:85` 的 `jsyaml.load` + 在 `panels.js:251` 加 `'workflows'` nav 项 + "触发"按钮调 brain-mcp 展开。**编辑永远走 git,不在面板里写** —— 零双写者、不逆 Hermes-中心。否决 studio builder 本体(逆主轴、只白嫖 schema)与 n8n UI(守自己 iPaaS 格)。

## 与 CC workflow 的关系(分层共存 · 卡为隔膜 · OC 主导)

CC 无"保存式工作流定义";CC 的"workflow" = **会话内编排原语**(subagent/Task、harness 的 Workflow 工具、agent-teams、harness 生成的 `.claude/agents`),本质是**一只 CC 手干活时内部怎么调度自己的子代理**。本 ADR 的 OC workflow 与之**按粒度分层、不竞争同一份活**:

| | **OC workflow**(`workflow.yaml` → kanban DAG) | **CC workflow**(手内 subagent/Workflow) |
|---|---|---|
| 粒度 | **宏观**:跨角色、跨卡的团队编排 | **微观**:一张卡内、一只手内 |
| 管什么 | 谁 × 顺序 × 触发(团队怎么协作) | 这一个角色怎么把它这张卡干好 |
| 写 board | **是**(经大脑,单写者) | **绝不**(手内私事) |
| 持久 | 持久(kanban 真相) | 临时(卡跑完即弃) |
| 地位 | **★主导/权威** | **从属/被包含** |

**精确关系:卡 = 两层之间的隔膜/契约。** OC workflow 定义节点间 DAG;当某节点是派给 CC 手的卡时,那只手**内部**可任意用 subagent/harness 把**它这一张卡**干好,但只能经**卡**报回。这是 [[harness 那轮]]"团队在一只手内(微观)vs 脑编排的团队(宏观)"同一切分的延续。

**硬不变式(承 ADR 0009/0016:Hermes 唯一编排者 · board 唯一写者):**
- ✅ **允许**:CC 手在一张卡内 fan-out 子代理啃这张卡。
- ❌ **禁止**:CC workflow 写 board / 跨角色协调 / spawn 一支"团队" —— 那是 CC 抢编排权 = 已退役的 CC-中心反模式(0002 过切,0009 修正)。
- **边界情形**:手干着发现需要后续卡/别的角色 → **不**起 CC-私有 workflow,而是经 brain-mcp `kanban_create` 把卡写回**同一 board**(= 手参与 OC workflow,单写者不破)。

**决策规则(怎么用)**:
- 一类反复发生、跨角色的多步活儿 → **OC `workflow.yaml`**(宏观,主导)。
- 一张卡内、一个角色把自己这步干好 → 随 **CC 手内部** subagent/Workflow/harness 发挥(微观,从属)。
- 确定性对外集成(发飞书/抓数据) → **n8n**(正交第三格,谁也不抢)。

**随 CC 演进仍成立的 durable 原则**:CC 以后会加更多 workflow 能力,但只要守"Hermes 单编排者 + board 单写者",这些新能力**永远只服务微观层**(让一只手更强),**永不上升为宏观编排器**——一旦让 CC-定义的 workflow 协调角色/写 board,整套 Hermes-中心架构即塌。**卡这层隔膜是机制保证:大脑递卡、手报卡,跨卡的事永远归大脑。**

## Consequences

**好的:**

- 补上"声明式、可保存、可复用"的 agent 工作流定义缺口,且**不动 Hermes 唯一编排者 / kanban 唯一写者**主轴。
- 执行内核 100% 复用原生(DAG 存储/拓扑 gating/并行 fan-out/状态机/blackboard/workspace 继承),`kanban_swarm.py` 已是活体范本——只写 ~120 行 glue,无新服务/DB/引擎。
- `workflow.yaml` 与 `roster.yaml`/ADR 同治理链,引用漂移即 CI 红——延续 OC "声明契约↔现实一致写成 CI 规则"的命脉。
- 三格不抢地盘:`workflow.yaml` 守"可复用 agent 编排模板" · decompose 守"新颖动态拆解" · n8n(或将来 Kestra)守"确定性集成"。
- 正好坐进上游预留的 `step_key` v2 槽位,未来原生若接线 per-stage routing,OC 的 yaml 模板可平滑对接。

**坏的 / 代价:**

- 无可视化编辑器:建/改流程靠手写 yaml + git(创始人单人公司、yaml 量小,代价可接受;webui kanban 已可视化实例化后 DAG)。
- `role_to_profile` 映射依赖 roster 角色名稳定;角色重命名需同步改 yaml(validator 会兜住漏改→红)。
- HITL `gate:human` 与原生 governance_check 的精确接线尚需实现期确认(见下"不确定处")。

**★前置动作(因上游已动,先于实现):**

- **升 hermes-agent pin(硬前提)**:OC 落后上游 11,434 commit;不升就拿不到 `workflow_template_id`/`current_step_key` 列,只能退回 OC 自维护 blackboard(= 与原生打架)。升级本身独立必要(安全+功能)。
- **升后重估**:升完先核原生到时给了什么——若原生已补"定义层/designer"(它跑得飞快),OC 连 `workflow.yaml`+instantiate 都可省,直接复用原生;若原生仍只有列、没有 as-code 定义层,OC 才补那薄缝。**别在升 pin + 重估前动手建。**

**后续 / 不确定处(诚实标注):**

- **`step_key`/`workflow_template_id` 的原生写入语义**:已确认是真列 + 由 dashboard plugin_api 接收;但"原生如何推进 step_key、是否有阶段路由逻辑"需读升级后的 kanban_db/dispatcher 定夹(决定 OC instantiate 该怎么 set 它们)。
- **`gate:human` 的落地机制未最终核实**:governance_check 与 task_link gating 的精确耦合点(dispatcher 识别 flag,还是建阻塞卡等人 complete)需实现期对照源码。
- **`inputs` 模板渲染的安全边界**:`{{...}}` 注入 prompt 需防注入/转义。
- **hermes-agent dashboard 的 designer 不确定**:`plugins/kanban/dashboard/dist/index.js` 是编译产物(源不在 repo),只能 grep 字符串(无 workflow/designer);OC 不跑此 dashboard 故低相关,但 100% 确认需找其独立构建源。
- **后续可选**:只读 workflow 模板预览面板(运行态 DAG 已由 OC fork 自建 kanban-graph 免费覆盖)· n8n 激活后由末端节点触发确定性对外动作 · 跨项目模板库版本/复用约定。

## 实现状态(2026-06-13 落地,升 pin 后)

前置已满足:hermes-agent 已升 v2026.6.5(`4ac17fc`),`workflow_template_id`/`current_step_key` 两列实测到位。
**升后重估结论**(3 路 subagent 深核源码):原生仍**只有列、无定义层**——无 `workflow_templates` 表、
无 yaml loader、无 create-workflow CLI;两列是 v2 前向兼容(只存/只过滤、`dispatcher`/`recompute_ready`
暂不据此路由,`kanban_db.py:1006` 自陈)。→ OC 补"声明式定义层"那薄缝成立,按 C4 落地:

- **目录归属(按功能域,非按文件类型)**:workflow 是独立功能域(编排层),整域装在 `workflows/`——
  模板 `*.yaml` + `SCHEMA.md` 在域根,引擎/测试/install 在 `workflows/scripts/`(对齐 `adr/` 域自持
  `idp-standards/records/scripts/`,**不寄 team/scripts**:那是 team 域)。测试 `selftest_workflow.py` 跟被测对象走、同放
  `workflows/scripts/`(与 brain-mcp selftest 测 brain-mcp 模块同理),不寄 brain-mcp。CI yml 因 GitHub
  Actions 硬性要求留 `.github/workflows/`。**好处:整域一个目录,社区出方案即一键删,无残留。**
- **引擎** `workflows/scripts/workflow.py`(~360 行,含 validate/show/instantiate/list):进程内直连 `kanban_db`,
  拓扑序 `create_task(parents=…)` 展开 DAG;步骤顺序骑原生 `parents`(task_links),**不造调度器**;
  携带 workflow 身份写原生 `workflow_template_id`/`current_step_key` 两列;建一张审计 anchor 卡(建后立即
  done,评论 `[workflow:anchor]` 记 `{name,version,run_id,inputs,steps}`)。
- **HITL 人闸机制(本 ADR 原"未最终核实"处,现已定夹)**:`gate: human` = 卡 `initial_status="blocked"`
  **+ 补发 sticky `"blocked"` 事件**(`_append_event`)。关键:`create_task(initial_status="blocked")` 只发
  `"created"` 事件→**不 sticky**→`recompute_ready` 会在父卡完成后自动 blocked→ready 放行(绕过人);必须补
  sticky 事件,`_has_sticky_block`(`kanban_db.py`)才认、`recompute_ready` 才跳过。创始人在 webui 点
  Unblock(交角色跑)或直接 Complete 放行,下游才继续。**selftest 实测:父全 done 后人闸仍 blocked,
  unblock 后才 ready → done → 下游放行。**
- **schema + 样例**:`workflows/SCHEMA.md`(四形状) + `workflows/weekly-competitor-research.yaml`(真 roster 角色/技能)。
- **治理链**:`.github/workflows/workflow-validate.yml` 把 `workflow.py validate --all` 接进 CI——改 workflow 坏 role /
  改 roster 角色名漂移即红(双向不变式,对齐 `consistency-invariants-as-ci-rules`)。
- **项目级三段式**:`workflows/install-workflow.sh`(引擎留 one-creator,项目只存 yaml 数据)。
- **回归**:`workflows/scripts/selftest_workflow.py` **25/25 全过**(validate 漂移门 + instantiate DAG/边/状态/v2 列 + 人闸 sticky + 完整放行流),离线无 spend。
- **触发/可视化 零自建**:cron `--no-agent --script` 触发链原生具备;运行态 DAG 由 OC fork `kanban-graph.js`
  从通用 `board.edges` 渲染、对卡来源无感,实例化卡零改动可视化(均已源码核实)。

**仍留**:① yaml 模板预览面板(实例化前看蓝图)—— 低优先,git diff 即审阅。② `gate: human` 目前是
"人先放行再跑"(park-before-run);"agent 先跑出结果再等人审"(run-then-approve)留待后续(需手内 skill 自 block)。

## Links

- 范本(待泛化):`vendor/hermes-agent/hermes_cli/kanban_swarm.py`(`create_swarm` / `SwarmWorkerSpec` / blackboard / `parse_worker_arg`)
- 写入原语:`vendor/hermes-agent/hermes_cli/kanban_db.py`(`create_task(parents=,skills=)` L986 · `step_key` v2 预留槽 L1013 · decompose_triage_task/cycle-check L4263/L4322)
- 对照面(runtime 动态 DAG,非 def):`vendor/hermes-agent/hermes_cli/kanban_decompose.py`
- 触发面(cron 任务链):`vendor/hermes-agent/cron/jobs.py`(`create_job`:`context_from`/`script`/`skills`/`no_agent`)· `vendor/hermes-agent/hermes-already-has-routines.md`
- schema 灵感(只取 `{tasks,edges}` 形状,不取 UI):`vendor/hermes-studio/src/types/workflow.ts`
- 面板复用件(只读视图,可选叠加):`vendor/hermes-webui/static/kanban-graph.js`(fork 源)· `static/team.js:85`(`jsyaml.load` 读 yaml)· `static/panels.js:251`(nav 注册)· `static/vendor/`(cytoscape/dagre/js-yaml 全 vendored)
- 并存格(不混):`docker-compose.yml`(L388–412,n8n = 确定性集成 B 类)
- 新建落点:`workflows/`(yaml 模板 + SCHEMA.md)· `workflows/scripts/workflow.py`(loader/validate/instantiate)· `install-workflow.sh`
- 相关 ADR/记忆:`architecture-hermes-centric-pivot`(Hermes-中心、board 单写者)· `consistency-invariants-as-ci-rules`(引用漂移=CI 红)· `card-must-carry-role-for-subagent-routing`(每卡带 role)· `adr-as-code-standard`(声明→install→runtime 三段式)
