---
doc: design
title: "OC 系统模型 — 执行模型 / 控制面 / 学习回流(当前状态)"
adrs: ["0002", "0009", "0010", "0011", "0016", "0018", "0019", "0020", "0021"]
last_reconciled: "2026-06-15"
---

# OC 系统设计文档 · 系统模型

> **这是 OC 当前状态的设计文档(单一真相源),不是历史记录。** 描述系统**现在**怎么设计的(模型 + 取舍 + 代码锚点);
> "为什么这么决定"的历史在对应 ADR(见 frontmatter `adrs:`);"实际怎么跑"以代码为准(本文引 file:line)。
> 见 `docs/design/README.md`(文档体系 + ADR↔设计文档机制)。相关:`docs/oc-cc-bridge-mechanism-choice.md`(bridge 选型深挖)。
>
> ⚠️ 体例迁移中:本文由一次"系统核对/审计"种子而来,部分章节仍带核对叙事(§1 "创始人认知" 等);
> 逐步重构为纯当前状态参考(Phase 1)。代码锚点行号针对 2026-06 工作树,`last_reconciled` 是上次对齐日。

---

## 0. 一页结论

- **创始人的三模式认知骨架正确**:模式 1(非派卡 profile = 自主 LLM loop)和模式 2.a(卡被内部 profile 消费 = 原生 spawn)**都是原生**;模式 2.b(卡被外部手 profile 命中 = 桥)**是 OC 自加**。"双层大脑"比喻准确。
- **源头 vs 执行后端解耦(§2.5)**:2.b 是 **source-agnostic 的执行后端**,不是"从 OC chat 发起的端到端流"。卡有 4 个源头(① OC chat / ② CC 意图通道 / ③ workflow·cron / ④ 手动建卡),**任一都喂同一个 bridge 后端**。ADR 0020 加的是源头②(CC 座舱 + 落板前预览审批),**没动 2.b、也没删源头①**;①↔② 下游等价、上游不等价。
- **唯一重大失真**:2.b 的"执行经验蒸馏回写 profile context + 自进化 skill"是**愿景,非现状**(memory 回流半实现;skill 自进化是已知 GAP,ADR 0021:122 明确"当前判定:不会")。→ 此项另有 session 在处理,本文不展开。
- **2.a 在 OC 当前几乎休眠**:roster 里除 3 个 orchestrator(hand:none)外叶子角色全 hand:claude-code + `claude -p` 被 lock,故绝大多数卡走 2.b 桥。
- **B 控制面(think/plan/persona + 意图通道)真实存在且在跑**,但内部有腐烂,且压着一个**未合的 ADR 冲突(0016 ↔ 0020)**。
- **B 控制面去留**(2026-06-15 终态):persona + `plan_commit` + stage_plan = **脊柱,保留**;`route_task`(死代码)、**全部 HITL 治理拦截(§9.2)**、**`think_tools` + `plan_request`(§2.6,自造拆解器→改借 CC 的 Opus)** 均已删。系统只剩原生一个拆解器。

---

## 1. 三个运行模式(创始人认知 + 核对)

### 模式 1 — 非派卡 profile(如 default):自主 LLM loop
- **认知**:选非派卡 profile 时,系统就是一个独立自主、自带 skill/mcp 的 LLM loop;自己 tool-call、调 skill 处理本地事务、天然进化 skill、管理 memory。
- **核对**:✅ **正确,且是原生 Hermes**。skill 以 `<available_skills>` 注入正在跑的 agent 系统提示(`vendor .../agent/prompt_builder.py:1270`),模型当工具直接调;mcp 同理。memory/skill 学习是原生闭环。
- **退化语义**:此模式下系统就是"日常 Hermes"——不建 kanban、跑本地小任务。创始人这一描述准确。

### 模式 2 — 派卡 profile(如 cto):编排模式
- **认知**:选派卡 profile 进入另一种模式,拆卡、kanban 出 graph。
- **核对**:✅ 基本正确。**精度修正**:这不是一个全局"系统模式开关",而是 **profile 的角色 + prompt 决定它是否拆卡**(orchestrator 模式 prompt:`prompt_builder.py:238` "Do NOT execute the work yourself; your job is routing")。同一个 Hermes,换 profile 即换行为。
- 拆卡的路由面 = **只有 profile 的 name+description**(`vendor .../kanban_decompose.py:227` `_build_roster`),OC 用 `gen-profiles` 把 roster 角色描述物化进 `profile.yaml` 喂它(详见 bridge 选型 doc §9)。

#### 2.a — 卡被内部 profile 消费(执行体 = Hermes 自己)
- **认知**:内部 spawn 进程自己运行,不涉及外部执行手。
- **核对**:✅ **正确,且原生**(`_default_spawn` 起 `hermes -p <profile> chat`)。
- **现状补充**:⚠️ **OC 当前几乎休眠**——roster 叶子角色全 hand:claude-code(只 cto/chief-of-staff/chief-consultant 是 hand:none),加 `claude -p` 被 `cc.sh lock`,所以这条原生自治 worker 路日常基本不触发。在、是备用,非主路。

#### 2.b — 卡被外部执行手 profile 命中(OC 自加)
- **认知**:飞书发消息叫创始人去对应手消费 task → 手完成卡 → 执行过程蒸馏回写 profile context → 定期学习、自进化 skill。
- **核对**(逐条):
  - ✅ 飞书一卡一次,bridge spawn 时发(`bridge.py:174-182` → `lark_notify.notify_card`)。
  - ✅ 手经 MCP `signal(done/blocked/failed)` 写 `task_events`(OUTBOX,ADR 0008),bridge 读到后**由 bridge 原生 complete/block**(run-id 守卫)。手不直接改卡。
  - ✅ fake spawn:bridge 是非 LLM 占位进程,120s 心跳撑开 run(`bridge.py:96-98`),7 天沉默兜底 auto-block(`bridge.py:42-45`)。
  - ✅ 取消两半:脑侧 `archive`+SIGKILL(够本地 bridge)+ 手侧 `kanban_check` 轮询自停(够远程手)。
  - 🔴 **"蒸馏回写 profile context + 自进化 skill" = 失真**:见 §3。

---

## 2. 双层大脑(2.b 下的形态)

创始人比喻:2.b 时像双层大脑——**第一层=思维/战略/调度兵团**,**第二层=执行(CC/Codex 等)**。

- ✅ 比喻准确,对应 ADR 0020"控制面落脑 / 交互面落手"。
- **补全**:思维层不只是"脑在想",它由 **B 控制面**物化(§4):`think_tools`(脑真推理)+ `plan_tools`(脑单写 board 结构)+ `persona`(谁能做控制动作的闸)+ `plan_request/plan_commit`(手发起→脑落卡的缝)。创始人原认知里漏了这层代码。

---

## 2.5 卡的"源头" vs 通用"执行后端"—— 解耦(2026-06-15 追加,关键澄清)

> 最易混的一点:**2.b 不是"一条从 OC chat 发起的端到端流",它是 source-agnostic 的执行后端。** "卡怎么产生(源头)"和"卡产生后怎么被执行(后端)"是两层,别粘一起。ADR 0020 改的是**源头**那层(加了 CC 这个源头),**没动 2.b 后端**,也**没删 OC chat 源头**。

### 卡的 4 个源头(任一都喂同一个后端)

| 源头 | 谁发起 / 怎么拆 | 审批在哪 | 落卡单写者 |
|---|---|---|---|
| ① **OC chat**(webui) | Hermes 自己(orchestrator profile 在它的 run 里原生 decompose) | 板上/事后(卡先落,webui 里看到再审) | Hermes |
| ② **CC 意图通道**(ADR 0020) | 手 `plan_request` → `think_tools.decompose_goal`(脑①草拆)→ **返草案,板上无卡** | **写之前、在 CC 里**(预览阶段否决/改) | `plan_commit`→`stage_plan`(:8932 脑) |
| ③ **workflow / cron**(ADR 0019) | 声明式 DAG 模板实例化 | 模板设计时 | dispatcher / 脚本 |
| ④ **手动建卡** | 人 / 脚本直接 `kanban_create` | 无 / 自负 | 调用方 |

### 通用执行后端(卡一旦在板上,4 个源头之后完全相同)

```
卡落板(assignee=role)
   → dispatcher(60s)促 ready(parents done)
   → assignee 的 hand≠none ⟹ 起 bridge 占位进程(非 LLM)        ← 这就是 2.b
   → bridge 发飞书:"🔔 有卡,去 CC @<role> 处理"
   → 人在 CC 里 /work 拉卡 → 起收窄 subagent → 干 → kanban_complete
   → 手经 MCP signal(done) → bridge 原生 complete(run-id 守卫)
   → dispatcher 促下一张 …… 走完 DAG
```
(assignee 的 hand=none ⟹ 内部 LLM worker 自跑 = 模式 2.a,原生;OC 当前几乎只用 bridge 这条。)

### 源头 ① vs ② 的等价性(回答"它俩等价么")

- **下游完全等价**:落进板的卡结构 + dispatch→bridge→执行→完成,①②③④ 全一样。
- **上游不等价**(①↔②):谁拆(Hermes / 脑①草拆返草案)、审批在哪(板上事后 / CC 写前)、几个窗口(webui→CC 两座 / CC 一座)、**能否落板前否决**(①不能,卡已落;②能,预览阶段板上无卡)。
- **ADR 0020 的净增量** = 源头②给你一个"**碰板之前先在自己座舱审一道**"的闸,并把发起+执行收进一个 CC 座。**目标"CC 能当源头"✅;"源头只能从 CC"❌ 没强制(也不必——①对快速丢粗想法仍更顺手)。**
- **待补**:源头②的完整 happy-path(commit→bridge→执行→完成贯通)没有一条贯通 e2e;ADR 0020 在线验收那条记忆里仍标"待 host 容器验"。

---

## 2.6 重大区分:源头② = 借用 CC 的大脑拆卡,Hermes kanban 只借一个壳(2026-06-15 定)

> **决定**:删掉自造的便宜①拆解器(`think_tools.decompose_goal` + `plan_request`),源头②的"拆卡"**直接交给 CC 里的 Opus**——你在座舱里和 Opus 把活想清楚,`plan_commit` 把定稿落卡。**系统里只剩一个代码层面的自动拆解器 = 原生 `kanban_decompose`(①用、②懒得自己拆丢 triage 卡时也用它)。** 不是让两个拆解器趋同,而是让自造那个消失。

### 心智模型:Hermes kanban 被"借壳"

| | 谁拆(规划脑) | 大脑(Hermes/brain-mcp)的角色 |
|---|---|---|
| **① OC chat** | **Hermes**(orchestrator profile 跑 LLM 拆)或原生 aux decomposer | 规划者 + 写者 |
| **② CC** | **Opus(你的 CC,就着你的 repo 上下文)** | **只是单写者**——`plan_commit→stage_plan→decompose_triage_task`,照你定稿往板上写,不动脑 |

→ 对②而言,**Hermes 提供的是 kanban 这套数据结构 + 生命周期(claim/run-id/dispatch/bridge/取消),不提供"拆活的脑子"**。拆活的脑子是 Opus。**等于把规划智能挪到 CC,Hermes kanban 退化成一根"管道 + 状态机"的壳。**

### 两条底层调用链(并排)

```
①  你→Hermes(大脑LLM拆)→ kanban_create / 原生 kanban_decompose
                                   └→ decompose_triage_task → 板 → dispatcher → bridge → 执行
②  你+Opus 在 CC 对话里拆 → plan_commit(subtasks) → stage_plan(大脑只单写)
                                   └→ decompose_triage_task → 板 → dispatcher → bridge → 执行
```
最后一段 `decompose_triage_task→板→dispatcher→bridge→执行` 完全相同;只差最上面"谁拆 + 怎么进系统"。

### 两个维度必须对齐(已确认 + 已补齐)

OC 和 CC 两端拆出来的卡,必须落到**同一套 profile** 和**同一个 project**,否则两源头貌合神离:

1. **Team 阵容(profile/角色)对齐**:
   - 真相源 = `team/roster.yaml` → `gen-profiles` 生成 → 已装 Hermes profiles(`hermes-home/profiles/`)。①的原生 decompose 看 `list_profiles()`;②的 Opus 经 `roster_query`/`consult`(读 roster.yaml)知道有谁。**构造同源。**
   - ✅ **已补齐落点校验**:`stage_plan` 现在**复用①完全相同的 valid-set + 改写逻辑**(`kanban_decompose._build_roster` / `_normalize_assignee_choice` / `_resolve_default_assignee`)——Opus 拼错或写了"装没装"的角色 → 自动改写成 `default_assignee`,**和①一模一样,不再搁死**(否则非真 profile 的卡会被 dispatcher 判 `nonspawnable` 永不 bridge)。
   - ⚠️ **漂移防线**:改 `roster.yaml` 后必须重跑 `install-team`,否则已装 profiles 落后于 roster.yaml,两端 valid-set 脱节。
2. **Project(board)对齐**:②的 `plan_commit` 走 `P.resolve(ctx, project, board)`(`project.py`:CC roots/cwd → slug → board),落到解析出的板。与①对齐靠既有两侧机制(CC 的 `project.py` 与 Hermes resolver 须对同目录算同 slug,杠杆 = 项目根 `.oc-project` marker = board slug;见 `project-identity-two-sided-alignment`)。

### 实现状态

- ✅ **profile 落点校验对齐**(`stage_plan` 已补 + selftest 验证:非法 assignee→default)。
- ✅ **project 落点**:`plan_commit` 既有 `P.resolve`,机制在。
- ✅ **删 `think_tools` + `plan_request`**(2026-06-15 完成):整删 `think_tools.py` + `selftest_think.py` + server 的 `plan_request` 工具 + persona HAND_SURFACE 去 plan_request + selftest/e2e(CC02/CC08 退役、CC10 改)+ oc-cc.sh + 文档全同步;全 15 selftest 绿。删后②的"拆"= Opus 对话,要自动拆=丢 triage 卡走原生 `kanban_decompose`。
- ✅ **0016↔0020 合账**:自造推理层(think_tools)已整体退役 → 系统只剩原生一个拆解器,0016"删自造推理"与 0020"②从 CC 发起"不再对撞(②靠 Opus 拆 + plan_commit 单写,非自造代码拆解器)。

---

## 3. 2.b 的学习回流:reflux v2 已闭合 skill 自进化(2026-06-14 更新)

> ⚠️ 本节原结论"skill 自进化 = GAP"**已过时**。reflux v2(master `95d7a85`→`2563ce4`)接通了它。见下表与复核结论 `docs/oc-1n-modeling/reflux-v2-design.md`。

| 维度 | reflux v1(原审计) | reflux v2(现状) |
|---|---|---|
| 执行过程蒸馏回写 | ⚠️ hook 提醒手动 `reflux_deposit`(非自动捕获) | 不变(入口仍是自由量裁,见下"软肋") |
| 回写到哪 | 项目级记忆 `hermes-home/.../projects/<slug>/memory.md`(scope=project) | 不变;deposit 加 `[slug][role]` 标签供分组 |
| 定期 memory 学习 | ✅ 有(:8642 伪造 primary turn,审计判 reinvented-wheel) | ✅ 改干净:删 :8642 |
| **自进化 skill** | 🔴 GAP,未实现 | ✅ **接通**:`team/scripts/oc-reflux-reflect.py` 每周 cron,在每个角色 profile 下跑文档化 `AIAgent(skip_memory=False)`,原生 `skill_manage` 把该角色学习沉淀成**该角色自己的 skill**,curator 治理。**零 vendor patch** |

**净判断(批判性)**:**设计层面已彻底**(端到端闭合 / 无人值守 / 零 patch / 记忆按项目共享·skill 按职责私有);**运行层面未证实**(只手测一次,未跑完真实周期,无 skill 质量/去重门);**本质边界**:自进化 ⊆ deposit 纪律(入口靠手自愿上交一句话结论,非自动深度蒸馏执行痕迹)。剩余软肋三条:① deposit 自由量裁 ② 真实周期未验 ③ 无质量门。

---

## 4. B 控制面深挖(创始人原认知漏掉的层)

### 4.1 它不是一次加的:三模块三来源

| 模块 | 来自 | 加入(git) | 干什么 |
|---|---|---|---|
| `think_tools.py` | ADR 0002 slice 3 | `fb9e8fc`(早) | brain-mcp 第一次真"思考":prompt 发给**便宜引擎①**(LKEAP via `cli-proxy-api:8317`,非 Anthropic)做结构化推理——`decompose_goal`/`route_task`。**纯推理写 NOTHING**;`_guard_engine_one` 拒 Anthropic/claude*,**永不碰计量③** |
| `plan_tools.py` | ADR 0002/0006 #1 | `6cf36e8`(早) | 薄 glue 套原生 `kanban_decompose` 外,补原生缺的安全外壳:① dispatcher 硬门(`dispatch_in_gateway:true` 时拒落卡)② 引擎①软警告 ③ HITL sticky-block 覆盖。`stage_plan` = **全系统唯一写 board 结构处** |
| `persona.py` | ADR 0011 #2 | `5393c7f` | MCP 工具面的闸:`HAND_SURFACE` vs `ORCHESTRATOR_ONLY`,靠 `OC_MCP_PERSONA` env 切。这是"手失明"的执行机制 |

> 注:think/plan 先于 0020 存在(为 0002/0006 杠杆环造);中途 `7739ea7` 曾"删跑偏的编排面残留为 0011/0012 从 0 重建清场"——经历过推倒重来。

### 4.2 ADR 0020(2026-06-13)= "交互面落手 / 控制面落脑"那次决策

- **核心洞察**:权威模型(单写者/run-id/手失明,0009/0010/0011)**没错,不动**;错的是**人的座位放错**(厚对话在 webui,但工具/文件/最佳 UX 在 CC),且**手缺一条腿**(只有 claim/work/complete,没有"把目标交给脑拆解"的入口)。
- **0020 没重写控制面,只补了缺的结构件——意图通道**,把 think/plan/persona 缝成"手发起、脑落卡":
  ```
  plan_request(goal)  ──复用 think_tools.decompose_goal(①推理,写 NOTHING)→ 返草案,CC 里 founder 审/改
        │                ★ board 此刻无卡(交互面在手)
        ▼ 审过
  plan_commit(subtasks)──复用 plan_tools.stage_plan(原生 decompose 落卡 + dispatcher 硬门 + sticky-block)
                          ★ 唯一写 board 结构处,仍脑在脑进程内落(控制面在脑)
  consult(question)  ──只读决策面:roster 相关度 + 7 硬门 + 缺口提示,不落卡
  ```
- **persona 两实例守失明**:`plan_request`/`consult` ∈ HAND_SURFACE;`plan_commit` ∈ ORCHESTRATOR_ONLY(`persona.py:30`)。**founder 自己 CC 连 :8932 胖面=座舱**;打工手/远程手连 :8930 瘦面(能 plan_request 出草案,plan_commit 被拒)。0011 失明真意不破。
- 附带:HITL 门两分(就地小门走 CC permission 不上 board;升级门/plan_commit/7 硬门进 webui 队列)、webui 降仪表盘(分期)、日常入口 `oc-cc.sh founder|worker`。

### 4.3 完成度

| 验收项 | 状态 | 证据 |
|---|---|---|
| 意图通道代码(plan_request/plan_commit/consult) | ✅ 落地且注册 | `server.py:250-297`;`54e3621` |
| think/plan/persona 三模块 | ✅ 在,当前版本 | 三文件齐全 |
| 两实例真部署 | ✅ compose 里都有 | `brain-mcp`(:8930 瘦)+ `brain-mcp-orchestrator`(:8932 胖)`docker-compose.yml:314,353` |
| 入口脚本 | ✅ 在 | `team/scripts/oc-cc.sh` |
| 离线验收件 | ✅ 在 | `selftest_planreq.py`/`selftest_persona.py`/`selftest_think.py` |

---

## 5. B 控制面去留审计(还有用 / 该下掉)

| 件 | 判定 | 依据 |
|---|---|---|
| **`persona.py` + 两实例** | ✅ **留(脊柱)** | 0011 失明执行机制,未被 supersede,纯 surface 闸非自造推理,与 0016 零冲突。下掉=打工手能写 board 结构,破单写者 |
| **`plan_request → plan_commit` 通道** | ✅ **留形状** | "交互面落手/控制面落脑"的那道缝(手发起、脑单写者落卡)。架构本身,未被 supersede |
| **`plan_tools.stage_plan`** | ✅ **留** | 单写者落卡 + dispatcher 硬门,套原生 decompose 外,与 0016 兼容 |
| **`think_tools` + `plan_request`** | 🗑️ **已删(2026-06-15,§2.6)** | 借壳设计:②的拆解改交给 CC 的 Opus(座舱里有最强脑,不需要更笨的便宜①预览器);自造拆解器整删,系统只剩原生一个。合了 0016↔0020 账 |
| **`think_tools.route_task`** | ✅ **已删(2026-06-15)** | 生产零调用者;连同 `_ROUTE_SYS` + selftest 用例一并删,`think_route_task` 悬空引用已修。见 §9 |
| **`plan_tools` 的 governance_check 覆盖** | 🗑️ **已整体移除(2026-06-15 晚)** | 创始人决断:1.0 未跑通前过早,**直接删**(不加开关)。连同 dispatcher 硬门 / HARD_GATES / hitl_gate / SOUL 7 门注入一并删。真闸=执行时人在 CC + CC permission。见 §9.2 |

---

## 6. 0016 ↔ 0020 未合账 → ✅ 已合(2026-06-15)

> ~~0020 和 0016 都是 `accepted`,谁都没 supersede 谁,而它们对撞。~~ **已解决。**

- **冲突**:0020(早)建了自造推理/规划层(think/plan/意图通道);0016(晚)纲领"自造推理一律删、用原生"。两套并存=未合账。
- **解法(走 §2.6 借壳设计)**:**删掉自造的 `think_tools` + `plan_request`**——不是"等原生出 dry-run 再替",而是认清**②在 CC 座舱里有 Opus,根本不需要一个代码拆解器**。系统只剩原生 `kanban_decompose` 一个拆解器,②靠 Opus 拆 + `plan_commit` 单写者落卡。**0016 的"删自造推理"与 0020 的"②从 CC 发起"由此不再对撞,反而统一。**

---

## 7. 建议的下一步(决定性版)

1. **立刻删**:`route_task`(死)+ 修 `plan_tools.py:27` 的 `think_route_task` 悬空引用。低风险纯清理。
2. **立刻决**:`plan_tools` 的 governance_check 覆盖——按 0016 删掉这层 keyword 预筛,门交给 CC permission + SOUL + report 'gate' 升级。现状是误导性伪门。
3. **借命标注**:`decompose_goal`——glue-only 正解 = **给原生 `decompose_task` 加 `stage=False` dry-run 参数并 upstream**(同 0001 handoff 补丁思路),plan_request 改吃原生后 `think_tools` 整体退役。
4. **留**:persona + 两实例 + plan_request/plan_commit 通道 + stage_plan(控制面落脑的脊柱)。
5. **元动作**:写 ADR(或 amend 0020)把 0016↔0020 对账结论钉死,消除隐性债。

---

## 9. 债务清理执行记录(2026-06-15)

同步到最新 master(`2563ce4`,含 reflux v2 + BUG-6 `_io` 修复)后,逐项清债。前几轮 agent 报的 "reflux 退回 v1 / 缺 `_io` / server 调已删 `REFLUX.replay`" 全是**分支落后造成的假象**,同步后消失。真实债项处理如下:

**✅ 已完成(代码已改、selftest 验证)**
1. **删死代码 `think_tools.route_task`**:连同其专用 `_ROUTE_SYS` 系统提示、`selftest_think.py` 的 route_task 用例 + `fake_route`/`fake_route_gate` helper 一并删;模块 docstring 去掉"route tasks"。`think_tools` 现仅 `decompose_goal` + `router_chat` 两个公开函数。`selftest_think` 15/15 绿。
2. **修 `think_route_task` 悬空引用**:`plan_tools.py` docstring 把"权威门是 think_route_task(不存在)"改成诚实表述——overlay 是 defense-in-depth 预筛,**权威门 = 各 role SOUL 的 7 硬门 + CC 原生 permission + `kanban_block`/`report(gate)` 升级**。
3. **厘清 governance_check 覆盖**:判定**保留功能**(0016 退役的是它作为 *MCP 手面工具*,不禁止作内部 helper;此处当廉价预筛合法),只修误导 docstring。非"半腐烂伪门",是有诚实标注的预筛。
4. **补 CI gate**(填覆盖洞——正是这洞让 reflux/route_task 漂移没被早抓):新增 `brain-mcp/run-selftests.sh`(vendor 自适应:有 vendor 跑全 15,无 vendor 跑 vendor-free 9 个=reflux/persona/think/planreq/memory/notebook/projector/projects/team)+ `.github/workflows/brain-mcp-selftest.yml`(改 `brain-mcp/**` 即触发)。本地无 vendor 跑 9/9 绿。

**🟡 保留/未动(有理由,非债)**
5. **`think_tools.decompose_goal` 借命留**:原生 `decompose_task` 仍无 dry-run(必须 triage、永远落卡),plan_request 的"只拆不落卡预览"还得靠它。glue-only 正解=给原生加 `stage=False` 并 upstream(同 0001 思路),属**未来 upstream 任务,本轮不可完成**。
6. **`team/reference/oh-my-hermes/`(1.8 MB)不删**:核实它是**活依赖**(`engines.yaml:3-4`,单引擎期实际就用它的 `choose-engine`+`implement-with-*` skill),非纯 bloat。建议日后转 git submodule(钉 commit、不背 1.8 MB),但贸然删会断引擎选择机制,**本轮不冒险动**。

**🔴 仍待决(需创始人/ADR 拍板,非机械可清)**
7. **0016 ↔ 0020 未合账**(§6):两个 accepted ADR 对撞,需写 amend/新 ADR 钉死对账结论。第 5 项(decompose_goal 去留)是它的具体抓手——原生有 dry-run 那天,think_tools 整体退役、0020 的自造推理层收敛回原生。

### 9.2 移除全部 HITL 治理拦截(2026-06-15 晚)

**决断(创始人)**:1.0 还没真正跑通,HITL 治理是**过早设计**——直接**删**(不加开关)。第一性理由:OC 现在**没有任何卡自动执行**(4 源头的卡最后都走人驱动 bridge),**人在 CC + CC 原生 permission 本来就是那道闸,且对所有源头天然统一**。再在落卡/dispatch 加板级闸=防一个还不存在的风险(自治执行),净负收益(keyword 误报 sticky-block 正经卡 = 摩擦)。

**已删(代码)**:
- `plan_tools.py`:`_classify`(7 门 sticky-block overlay)+ dispatcher "prepare-only" 硬门(`dispatcher_live` / `refused` / `allow_live_dispatcher`)。`stage_plan`/`prepare_goal` 现=纯落卡(留 engine-① 软警告,非阻断)。
- `team_tools.py`:`governance_check` + `HARD_GATES` + consult 的 `gate_risk`。
- `think_tools.py`:`HARD_GATES` + decompose_goal 的 `hitl_gate` 标记。
- `server.py`:plan_commit 的 `allow_live_dispatcher` 参数。
- `gen-profiles.py`:SOUL 注入的 7 硬门治理块(`GOVERNANCE_SOUL`)。

**保留(不是 HITL,机械不变量 / 真安全)**:`persona`(单写者/手失明,ADR 0011)· `cc.sh lock` / `cc-headless-guard`(**封号红线**,长得像拦截实则命根子)· bridge 的 block/7天 max-wait · `kanban_block` 原语(手自愿用)· tool-policy 收窄。
**有意未动(另一子系统)**:workflow `gate:human`(ADR 0019 工作流引擎,`weekly-competitor-research.yaml` 一个模板用着,opt-in,守对外发布)——和卡流 HITL 无关,要删是一行模板改,留着零成本。

**测试**:全 15 个 brain-mcp selftest 绿(含带 vendor 的落卡段 B 实跑:`stage_plan`→`decompose_triage_task` 落卡 staged=2、无 refused、无门控)。e2e KB04(测拒绝)/KB05(测透传)退役→合并为新 KB04(测直接落卡);CC01(成本闸)/CC03(persona)不受影响。

**触发再加**:引入自治①执行器(不走 bridge)那天,才把确定性闸前移到 dispatcher/板级(届时改 install-team PERM + dispatcher gate hook)。在那之前不加。

---

## 8. 元信息
- 日期:2026-06-14(§1–8)、2026-06-15 追加 §2.5(卡 4 源头解耦)+ §2.6(源头②借用 CC 大脑拆卡 / Hermes kanban 借壳 + profile/project 两维对齐)+ §9 债务清理 + §9.2 移除全部 HITL 治理拦截 + 同步 master
- 方法:4 路并行源码精读(external-hand 执行 / 学习回流 / Team 模块 / 全量改动面)+ vendor 原生交叉核对
- 关联 ADR:0002(三引擎 + plan/think 拆)、0009/0010(Hermes-centric + run-id)、0011(手失明 + persona)、0016(激进对齐原生)、0018(飞书通知/手机操控)、0019(工作流定义层)、0020(交互/控制面拆 + 意图通道)、0021(学习回流)
- 关键代码锚点:`brain-mcp/`(`bridge.py`、`think_tools.py:156/196`、`plan_tools.py:98/236`、`persona.py:21/35`、`server.py:250-297`、`reflux.py`、`memory_tools.py`)、`team/`(`roster.yaml`、`scripts/gen-profiles.py`、`scripts/gen-handoff-roles.py`、`bridge/cc/hooks/`)、`vendor .../hermes_cli/`(`kanban_decompose.py:227/271`、`kanban_db.py`、`agent/prompt_builder.py:238/1270`)
- 姊妹文档:`docs/oc-cc-bridge-mechanism-choice.md`(bridge 选型 + 卡/profile/skill-mcp 三平面)
