---
id: "0084"
title: "手面开 WorkItem intake —— create/get/list 进打工面,update/accept/cancel 仍座舱;`/work` 收拢为「活的事」域前门"
status: accepted
date: 2026-08-01
deciders: [founder, architect]
tags: [workitem, hand-surface, blindness, mode-b, command-surface, intake, persona, single-writer]
decision: "把 WorkItem 的 **intake 三件**(`workitem_create` / `workitem_get` / `workitem_list`)从 cockpit-only 放开进 `HAND_SURFACE`(12 → 15),**`workitem_update` / `workitem_accept` / `workitem_cancel` 继续座舱专属**;判据不是『读 vs 写』而是『**intake vs 变更**』—— 失明(ADR 0011)护的是 worker 干**某张卡**时的收窄(窄能力/一卡一作用域/board 钉死),而 intake 发生在领卡**之前/之外**,不在那条执行路径上,叠加 ADR 0048『严格度随自治度』:Mode B 是人闭环,该松。②【实现】新增常量 `HAND_WORKITEM_INTENTS` 并入手面,不往 `HAND_SURFACE` 字面量里塞裸串;`server.py` 的 workitem 注册闸键从 `BOT_WORKITEM_INTENTS`(只含 create,语义已不准)改为 `WORKITEM_INTENTS`,否则新工具在 wire 上注册不上去。③【命令】**不新增 `/workitem`**,收拢进 `/work` 作为「活的事」的域前门 —— 遵 `team/core/commands/README.md`『`/brain` 是第 4 也是最后一个命令』与 `/team` 的域前门先例;`/work` 新增 `new`(起草并建)与 `items`(列/下钻)两段,`accept` 不收(涉 Artifact Index 与业务判断)。④【纪律】开 wire **必须**配套加强 `work.md` 的 subagent 收窄壳,从『不自建卡』扩为『**也不自建 WorkItem**』—— wire 给能力、壳给纪律,沿用 ADR 0038 既定模式。⑤【守边界】原断言 `WORKITEM.isdisjoint(HAND)` 被本 ADR 作废,**必须**以『手面恰好只有 intake 三件、且 `{update,accept,cancel} ∩ HAND == ∅`』的新断言替代,不得只删不补。"
why: "创始人 90% 的实际工作时间在 CC/Codex 里,按 ADR 0048 那就是 **Mode B**(人驱动、人闭环、约束该松)。而走完一次正常开发流程要碰的五个管理域里,**WorkItem 的频次最高**(天/多次,其余是周/月/近乎零),它却恰恰是手面**一个工具都拿不到**的那一个 —— 显式成本 × 频次 = 摩擦总量,这一格的乘积最大。核实后发现缺口不在实现:六个 MCP 工具早已在 `workitem_api.py` 全部实现、`server.py` 已注册、selftest 齐备,`COCKPIT_SURFACE` 也早就含全部六个;真正挡住的只是 `HAND_SURFACE` 的面定义。故本 ADR 不写一行业务代码,只重判一条边界。为什么不能照抄 ADR 0041:0041 把只读三件(team_surface/roster/resources)放开时,论证是『只读咨询不在执行路径上』,并**明确保留**『写/编排仍 cockpit-only』;本 ADR 放开的 `workitem_create` 是**写**,0041 的论证不覆盖,必须另立判据 —— 这个判据就是 intake vs 变更。代价是真实且已核实的:`create_with_root()` = `create()` + `bind_root()`,**开 create 给手面 = 手能直接在 Hermes 看板上造出一张 root Card**,不是纯业务声明。接受它的理由有三:(a) ADR 0009 单写者不破 —— brain-mcp 仍是唯一写者,变的是『谁能请求』而非『谁能写』;(b) `request_id` 幂等键已在契约里,重复请求去重;(c) 真正危险的是**改既有工作的范围与验收**,那正是 update/accept/cancel,继续挡住。至于被派工的 subagent 不该自建 WorkItem —— 那是纪律问题不是能力问题,wire 上无法区分『创始人在 CC 里手工开发』与『被 spawn 的 worker』(同一个手面),故只能靠临场收窄壳挡,这正是 ADR 0038 已确立的分工。"
design_refs: ["command-surface", "workitem-execution"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0081", "0048", "0041", "0011", "0009"]
related_to: ["0038", "0034", "0065", "0083"]
kanban: ""
---

# 0084. 手面开 WorkItem intake

> **一句话(Y-statement)**:在"创始人 90% 时间在手里(Mode B)、而频次最高的 WorkItem 恰恰手面零可见"
> 的 context 下,面对"怎么让日常会话能建 WorkItem 而不把失明边界拆掉"的题,我们决定
> **按『intake vs 变更』而非『读 vs 写』切,放开 create/get/list 三件、继续挡住 update/accept/cancel**,
> 放弃"全部六件进手面"与"新增 `/workitem` 命令",以达成**零业务代码 · 命令面不膨胀 · 危险动作仍不可表达**,
> 接受**手能凭空在看板造出一张 root Card**与**必须以新断言替换被作废的旧断言**。

## Context

### 1. 摩擦落在哪一格

按 ADR 0065「一切皆项目」,一次正常开发流程要碰五个管理域。把它们按**频次 × 是否携带人的判断**排开:

| 域 | 频次 | 需要人判断 | 该怎么获取 |
|---|---|---|---|
| Infra | ~0 | 是 | 显式,无摩擦可言 |
| Team | 偶尔 | 是(装备判断) | toggle,已经对了 |
| Goal / Area | 月 | **是** | **必须保持显式** —— ADR 0076 的注意力配额,意义就在稀缺 |
| Project | 月/周 | 是(身份) | 显式,已接受 |
| **WorkItem** | **天 / 多次** | 否 | **唯一需要动的一格** |

**显式成本 × 频次 = 摩擦总量**,这一格的乘积最大。Goal 那一格反而要顶住:让建 goal 变便宜
= 亲手拆掉 attention 配额,那是另一个方向的退化。

### 2. 缺口不在实现,在面定义(已逐条核实)

| 层 | 状态 |
|---|---|
| MCP 实现 | ✅ 六件全实现(`brain-mcp/intent/control/workitem_api.py`),`server.py:108` 已注册,selftest 齐备 |
| 座舱面 | ✅ `COCKPIT_ONLY` 含 `WORKITEM_INTENTS` 全六件 |
| **手面** | ❌ `HAND_SURFACE` **零件**(`gate/persona.py`) |
| 命令 | ❌ 四个命令无一包住 workitem;`/work plan` 是 **Card** 层不是 WorkItem 层 |

`surface_for(principal, role)` 早已是 principal 感知的,故**创始人以 `role=cockpit` 连时六件本就可用**;
本 ADR 要裁的是另一个问题:**被派工的 worker 手该看到什么**。

### 3. 为什么 ADR 0041 的论证不能照抄

0041 把只读三件放开进手面,论证是「失明护的是执行路径,只读咨询不在其内」,并**明确保留**
「写/编排(team_commit/team_discuss)仍 cockpit-only」。本 ADR 放开的 `workitem_create` **是写**,
0041 的论证不覆盖它 —— 必须另立判据。

## 决策

### 1. 判据:intake vs 变更(不是读 vs 写)

失明(ADR 0011)护的是 **worker 干某张卡时的收窄**:窄能力 / 一卡一作用域 / board 钉死 / 不能写。
**intake 发生在领卡之前或之外**,根本不在那条路径上;叠加 ADR 0048「严格度随自治度」——
Mode B 是人闭环,严格度本就该降。

| 类别 | 工具 | 手面 |
|---|---|---|
| **intake**(把一件新事登记进系统) | `workitem_create` · `workitem_get` · `workitem_list` | ✅ 放开 |
| **变更**(改既有工作的范围/验收/生死) | `workitem_update` · `workitem_accept` · `workitem_cancel` | ❌ 座舱专属 |

真正危险的从来不是「多了一件要做的事」,而是**改既有工作的范围与验收** —— 那是 accept/update/cancel。

### 2. 实现:新增常量,不塞裸串

```python
# gate/persona.py
HAND_WORKITEM_INTENTS = frozenset({"workitem_create", "workitem_get", "workitem_list"})
```
并入 `HAND_SURFACE`,**12 → 15**。`INTENTS` / `BOT_SURFACE` / `COCKPIT_SURFACE` 三者的**取值全不变**
(新增项是 `WORKITEM_INTENTS` 的子集,`COCKPIT = HAND | … | WORKITEM` 的并集恒等),
故 `inventory.json` 的 `brain_tools` 无需重生成。

### 3. 注册闸必须同改(否则工具上不了 wire)

`server.py` 的 workitem 注册条件键在 `BOT_WORKITEM_INTENTS`(只含 create),语义已不准:

```python
if PERSONA.BOT_WORKITEM_INTENTS & _surface:   # → 改为
if PERSONA.WORKITEM_INTENTS & _surface:
```

`tests/selftest_layering.py` 的探针有**同形**判断,必须同改,否则「hand 注册集 == HAND_SURFACE」红。

### 4. 命令收拢进 `/work`,不新增

遵 `team/core/commands/README.md`「`/brain` 是第 4 也是最后一个命令」,并照 `/team`
「域统一前门」先例:`/work` = 「活的事」的前门。新增两段:

- **`/work new <目标>`** — 从会话上下文起草 6 个必填字段 → **摊开给人看 → 显式点头才 create**
  (沿用 `/work plan`「绝不因为带了参数就自动落」范式)。**手动建 ≠ 手动填。**
- **`/work items`** — `workitem_list` 列当前项目,`workitem_get` 下钻

`accept` **不收**:涉 Artifact Index 与业务验收判断,留座舱。

### 5. wire 给能力,壳给纪律

wire 上无法区分「创始人在 CC 里手工开发」与「被 spawn 的 worker」—— 同一个手面。故开 wire
**必须**配套把 `work.md` 的 subagent 收窄壳从「不自建卡」扩为「**也不自建 WorkItem**」。
这不是补丁,是 ADR 0038 已确立的分工(profile 是纯 spec,收窄壳临场注入)。**两者必须同一个 commit。**

### 6. 旧断言作废,必须补新的

`WORKITEM.isdisjoint(HAND)` 被本 ADR 作废。**不得只删不补** —— 必须以
「手面恰好只有 intake 三件」+「`{update,accept,cancel} ∩ HAND == ∅`」替代。
少了这条,以后谁顺手把 `accept` 加进手面就没有任何东西会拦。

## Consequences

**好的**

- 日常会话一句 `/work new` 即可登记一件事,**零业务代码**(只改面定义 + 命令本体)
- 命令面不膨胀,维持四命令
- 危险动作(改范围/验收/取消)在手面**结构性不可表达**,不靠白名单挡
- 被派工 worker 也能 `workitem_get/list`,知道自己在为哪个业务改变干活

**代价 / 已接受**

- ⚠️ **手能凭空在看板造出 root Card**:`create_with_root()` = `create()` + `bind_root()`,
  不是纯业务声明。缓解 = `request_id` 幂等去重 + 收窄壳 + 变更三件仍座舱;
  兜底 = ADR 0009 单写者不破(brain-mcp 仍是唯一写者,变的是谁能**请求**)
- 失明边界从「WorkItem 零可见」退到「**intake 可见、变更不可见**」。这是一次真实的边界收缩,
  不是措辞调整
- `docs/design/command-surface.md` §5 不变量 1 的措辞须改精确:禁的是**重建 Task runtime / 编辑 DAG**,
  不禁业务层 intake

## 明确不做

- ❌ `workitem_update` / `workitem_accept` / `workitem_cancel` 进手面
- ❌ 新增 `/workitem` 命令(命令面维持四个)
- ❌ 给 worker 编辑 DAG / 依赖边的能力
- ❌ 恢复第二套 Task CLI —— `/work` 仍不持任何 Task 运行状态
- ❌ 自动创建 WorkItem(本 ADR 只解决「能不能手动建」;是否推断归属是另一个题)
