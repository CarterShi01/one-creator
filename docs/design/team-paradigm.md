---
doc: design
title: "team 精简范式 — 正交轴 · 资源(标准件/个性化) · 物化↔反向投射 · labels/axes/kind 三轴系"
canon_ref: team-abstraction
status: superseded
adrs: ["0113", "0112", "0110", "0024", "0034", "0036", "0038", "0039", "0044", "0021", "0009", "0011", "0045", "0046", "0052"]
last_reconciled: "2026-08-12"
---

> 📌 **命名换算(ADR 0099,2026-08-08)**:本章旧称的统一资源注册表 `resources.yaml` 已从 team 搬出、升级为**全局能力目录** `team/core/catalog.yaml`(122 条);schema 同步为 `team/core/catalog.schema.json`。语义一字未改 —— Team 从此只留 role/profile/binding。

# team 精简范式

> **历史文档，已由纯 Business Team + Agent Profile + Distribution v2 架构取代。** 当前 Team
> 范式见 [`team-meta-model.md`](team-meta-model.md)、[`team-core-protocol.md`](team-core-protocol.md)
> 与 [`team-layout.md`](team-layout.md)。下文的 command/hook kind 与 `team/materialize` 只记录历史。

> **本章状态:范式 + 现状校验 + 决议清单。** 三类内容分别标注:
> **【现状·已验真】** = 读码/实地核实(带 `file:line` 或证据);**【决议】** = 本轮拍定、待落地;**【待办/提议】** = 方向已定、实现未做。
> 起因:重新梳理 team 概念,把"资源怎么分类、怎么双向流动(物化↔反向投射)、labels/axes/kind 各在哪一层"收敛成一套最小范式,
> 并清掉让抽象变复杂的多余定义。机制骨架的单一真相源仍是 [`team-meta-model.md`](team-meta-model.md)(ADR 0034);
> 逐 kind 物化缺口诊断见 [`capability-materialization.md`](capability-materialization.md);本章是其上层的**统一范式**。

## 0. 一页结论

- **正交轴(5)**:`execution × 资源集合(squad) × project × hand × provider(LLM)`。其中**资源 resolve 的硬轴只有 `hand`/`project`**(+`tenant` 预留);`execution` 是工作层、`资源集合` 是 resolve 产物、`provider(LLM)` 是属性——三者不是 resolve 硬轴(§1)。
- **资源两族**:**标准件**(有跨 L2 标准协议,各家都遵守)= `skill · mcp · profile`;**个性化**(只活在某一 L2)= `cc-plugin · cc-command · cc-hook · cc-workflow · codex-agent`(hand 编进 kind 名);外加**引擎原生**异类 `toolset`(§2)。
- **能力双向流动,共用一套分类**:**物化**(team→手,安装到执行手)与**反向投射**(手商店→team,注册进中心)是同一张 `(资源性质 × hand)` 表的正反两向——**open-closed 在 hand 上成立、在 kind 上是缺口**(§4/§5)。
- **labels/axes/kind 是三个不同问题**:`labels`=坐标(在哪/给谁,role+resource 共用)·`axes`=哪些坐标是投影器分区的硬轴(marker,非第二存储)·`kind`=资源类型(是什么,resource 专有)。**kind 不是 label**;**硬轴显式必填、不继承**(§3)。
- **ROLE = identity(descriptor→A2A 卡) + bind(装备) + labels**;A2A AgentCard 现从 descriptor 渲染,**让 `descriptor.skills[]` 从 bind 派生** = 待办高杠杆步(§6)。
- **控制面(slash 命令)是 CC 糖,实质=brain-mcp 工具(标准件)+ 可移植 procedure**;Codex 无 slash,经 `mcp add --url` + skill/AGENTS.md 拿到等同语义(§7)。

---

## 1. 五正交轴(分清三个 strata)

**【现状 2026-07-04 复核】** 硬轴 = `hand/project`,由 `validate_roster` 常量 `HARD_AXES` 强制(roster 顶层已**不再**用 `axes:` 字段声明;`defaults` 只剩 `model`,硬轴每 role 显式必填——§3 决议 3 已落地为规则 4b)。硬轴/标签/selector 的 canonical 见 [`team-meta-model.md`](team-meta-model.md) §2-3,本节只保留**独有增量**:哪些候选轴不配当硬轴。

正交层里其实混了**三个不同层级**,别塞进同一个 `axes`:

| 成员 | 是什么 | 是 resolve 硬轴吗 |
|---|---|---|
| **hand** | 执行器壳(claude-code/codex/none=Hermes 原生) | ✅ 硬轴(改它资源 resolve 变:cc-plugin 只对 cc 存在、落点也变) |
| **project** | 作用域(`*`=全局 / `<slug>`=项目级) | ✅ 硬轴(改它投影 prune 变) |
| **provider(LLM)** | 背后的具体大模型(Opus/GPT/…) | ❌ **属性**,非硬轴(见下) |
| **execution** | Card/DAG/Lease/Run 工作底座 | ❌ 工作层,非资源 resolve 轴 |
| **资源集合(squad)** | 每项目启用的资源集 | ❌ resolve **产物**(`resolve_resources` 的输出),非原始轴 |

**provider(LLM)= 属性,不升硬轴。** 【决议】判据用 schema 自带的那把尺:`axes` = "被投影器分区的硬轴(**改它资源 resolve 变**)"。换个 LLM,同一 role 的 skill/mcp/plugin **一模一样**,只是执行质量/成本变 → **不改 resolve → 不是硬轴**。现状埋在 `role.model`/`defaults.model: tc-code`,保持**属性**即可;**只有出现"某能力依赖特定模型"时,才升为软 label(selector 可查),永不升硬轴。**

---

## 2. 资源:标准件 vs 个性化(+ 引擎原生异类)

**【现状 2026-07-04 复核】** kind 收敛已落地(canonical = [`resource-model.md`](resource-model.md) §10):`RESOURCE_KINDS = skill/mcp/cc-plugin`,`labels.yaml` 闭集另含一等 `command/hook`([`flat-artifact-kinds.md`](flat-artifact-kinds.md));**`toolset`/`cli` 已移出注册表**(引擎原生/底座二进制,非可分发资源)。本节保留的独有增量 = "标准化程度"这把分族尺。

**【决议】按"标准化程度"重组成两族 + 一异类:**

| 族 | 成员 | 判据 | hand×kind |
|---|---|---|---|
| **标准件** | `skill`(SKILL.md)· `mcp`(MCP 协议)· `profile`(A2A AgentCard;=agent/role) | 有跨 L2 标准协议,各家基本都遵守 | **正交**(`hand:'*'` 合法) |
| **个性化** | `cc-plugin`(落地);`cc-workflow · codex-plugin` 待真资源 | 只活在某一 L2 的专有机制,无跨平台标准 | **非正交**:hand 编进 kind 名(validate_roster 4c 机检);command/hook 落地为 hand-global 一等 kind(见 flat-artifact-kinds),不带 cc- 前缀 |
| **引擎原生(异类)** | `toolset` | 引擎内置工具面(terminal/file/web/kanban…),非"获取来的资源" | — 引擎内置,enable/disable |

**关键决议:**
- **个性化族 hand 编进 kind 名 = 结构性不变式**(沿用 [`capability-materialization.md`](capability-materialization.md) §2):`cc-plugin` 这名字本身钉死 `hand==cc`,`hand:'*'` 不可能再填错(该 bug 已随改名修死,4c 机检)。**正交与否按标准化程度逐 kind 自动判定,不是全局"彻底非正交"。**
- **个性化族至少含 cc-plugin / cc-command / cc-hook / cc-workflow**(hooks/slash 均 CC 专有:`team/materialize/compile/cc/hooks/` 存在,Codex `ambient:supported:false → 降级 AGENTS.md`)。OC 自带命令/hook 是常驻桥基线,对任何 OC 手默认全开;2026-08-06 已退役 `reflux-deposit` 学习提醒 hook,学习提醒交给平台原生 auto memory。
- **`toolset` 移出资源注册表【已落地】**:归引擎原生工具面(resource-model §10.2),`disabled_toolsets` 同类。

---

## 3. labels / axes / kind 是三个不同问题(别混)

**【现状·已验真】** role 与 resource 都把坐标放进同一个 `labels` 字典;selector 用同一个 `parse_selector/selector_match` 引擎扇 role(`roles_matching`)和 resource(`select_resources`)。`_resource_ctx` 原话:"资源 → selector ctx = **labels ∪ {name, kind}**"——**kind 是和 labels 并列(∪)的兄弟字段,不在 labels 里**;role **没有 kind**。

```
实体 = ROLE     : labels{hand,project,division,tier,autonomy} + descriptor + bind   ← 无 kind
实体 = RESOURCE : kind + labels{hand,project,division} + description(原 does) + 接线  ← 有 kind
                   ▲              ▲
               类型轴(是什么)    坐标轴(在哪/给谁)
```

| 概念 | 回答 | 在哪 | 性质 |
|---|---|---|---|
| **labels** | 在哪/给谁(坐标) | role + resource 共用 | 统一存储,一个 selector 引擎扇 |
| **axes** | 哪些坐标是投影器分区的硬轴 | 顶层 `axes:[hand,project]` | **marker,非第二存储**(judge:改它 resolve 变) |
| **kind** | 资源是什么类型 | resource 专有,sibling to labels | **类型轴**(查询时并进 ctx,故可写 `kind==skill`,但它不是 label) |

**【决议】三条:**
1. **kind 不当 label。** label 是坐标(role+resource 都有)、kind 是类型(resource 专有);合并会破坏 role/resource 的 label 对称、把"是什么"和"在哪"混成一类。kind 是承载"标准件/个性化 + 物化机制"声明的**唯一正确落点**。
2. **hand/project 也不从 labels 真分出去。** 现设计 = 统一 labels 袋 + `axes` marker,让一个 selector 引擎对称扇 role/resource——别破坏这个对称。"怪感"是命名/文档欠清,不是结构错。
3. **硬轴(hand/project)显式必填、绝不继承;软标签(division/tier/autonomy)可继承。**【决议·改现状】现状 role 的 hand/project 从 `defaults` **合成**(如 `architect` 无 hand→继承 claude-code)。**继承一个硬轴 = 漂移向量**(改 `defaults.hand` 全体静默换手,和 cc-plugin `hand:'*'` bug 同根)。且 resource 本就每条显式写 labels,role 该对称。→ **已落地**:defaults 不再填硬轴(只剩 `model`),`validate_roster` 规则 4b 强制每 role/resource 显式带 hand/project。

---

## 4. 物化(team → 手):三机制 + 双后端(现状 live)

**【现状·已验真】** 物化是 kind 特定的过程,且**双线并存、都在跑**:

- **ruler(已装 0.3.43 · Phase 3 已点亮 commit `fc535e5`)= equip/scope 线**:`emit_ruler` 产 `.ruler/`(`AGENTS.md`=rules+SOUL指针+路由串 · `ruler.toml`=mcp · skills)→ 真 `ruler apply` 落各手原生位。当前 conformance 用活跃 `one-creator` scope；Notebook capabilities 以 `project: "*"` 进入各活跃项目。
- **self = worker/profile 线 + 个性化补充**:`gen-profiles.py` 物化 Hermes profile;`cc/apply.sh` 出收窄 subagent;**plugin/hook/permission 经 `self_supplement`**。

**三种物化机制(由资源性质决定),配后端:**

| 资源 | 族 | 物化机制 | 后端(live) |
|---|---|---|---|
| skill | 标准件·内容 | 推内容(SKILL.md) | **ruler** |
| rules | 标准件·内容 | 推内容(CLAUDE.md/AGENTS.md) | **ruler** |
| mcp | 标准件·**服务** | **声明式共享**:指针→agentgateway `/mcp`(stdio 叶子=command+args,`d44577f`) | **ruler**(写 mcp 配置) |
| profile | 标准件·内容 | 推内容 | **CC→self**(subagent.md) · **Codex→ruler**(AGENTS.md=其 profile 机制) |
| cc-plugin/command/hook/workflow | 个性化 | 声明 + L2 侧装(`claude plugin install` / 写 .js / hooks) | **self**(self_supplement) |
| codex-agent | 个性化 | L2 手动 / AGENTS.md | **self** |
| toolset | 引擎原生 | enable/disable | 无物化(引擎内置) |

**【现状】缺口位置精确化**(纠正一处早期误判:skill/mcp 经 ruler/apply.sh **已生效**,不是缺口):真缺口只在 **`self_supplement` 那侧** —— `cc-plugin` 真装散在 `install-team` 批量(per-enable 没触发)、`cc-workflow` 完全没接(无 squad 槽)。详见 [`capability-materialization.md`](capability-materialization.md) §3-5 的 `(kind×hand)` 物化器表提议。

> **wrinkle:profile 是标准件却分手走不同后端** —— Codex 落点(AGENTS.md)=ruler 的 rules 输出 → 可走 ruler;CC 落点(per-subagent `.md`)≠ rules → 留 self。即"内容标准、容器不标准"。

---

## 5. 反向投射(手商店 → team):/learn 引擎 + 有门 promote + 三类落点

**核心:反向投射不是新系统,是物化的镜像** —— 同一张 `(资源性质 × hand)` 表的 inbound 方向。

**【现状·已验真】** `/learn` 已经是"从 context 抽象出一条 skill"的引擎:`learn_deposit` → 项目记忆 + 周 reflect 用原生 `skill_manage` 沉淀成 Storage `provider.hermes.home/profiles/<role>/skills/<n>.md`(角色私有运行态)。但它**不碰 roster 蓝图、不进路由/感知面**。

**【待办/提议】缺的唯一件 = 有门的 skill-promote `① → ②`**(镜像记忆 promote 的 `write_approval`):
- ① = `/learn`/导入产出的运行态私有 skill;② = roster `descriptor.skills[]`(as-code 蓝图,可感知)。
- 两个源喂同一引擎:**源 A** = 本次 session 学习(`/learn`);**源 B** = L2 商店里已有的成品对象(反向导入,跳过蒸馏)。
- promote **永远 HITL**,强制回答"角色归属",绝不自动灌路由(实测盲改 description 降分 80→75,瓶颈是角色设计重叠)。归 `team-builder`(原 agent-ops)摄取链。

**【决议】反向落点按三类分**(判据见 [`capability-materialization.md`](capability-materialization.md) §1:**装进我某 role 身份=装备;有独立 loop/入口、我去调用委派=peer**):

| store 对象 | 落点 | 感知共享 | 执行可移植 |
|---|---|---|---|
| **可投影原子**(skill/mcp,标准件)| 入册 `team/core/catalog.yaml` + 广告进归属 role 的 `descriptor.skills[]` | ✅ 自动 | ✅ 任何手可绑 |
| **手特化**(cc-plugin/cc-workflow,个性化)| 注册成 hand-fused kind | ✅ 自动 | ⚠️ 锁在该手 |
| **peer 产品/agent**(如 Codex 桌面独立产品)| 注册成独立 **A2A 名片 / MCP peer**,路由委派 | ✅ 自动 | — 它自己跑 |

> **不是"反向回流都打 codex-skill/codex-profile"**:codex 的 skill 就是标准 SKILL.md(`hands.yaml:106` "同 CC,无单独 codex-skills.yaml")→ 落标准 `skill`,别劈成手锁件;codex 的 profile 是 L2 不是 kind → role 或 peer。**只有真·L2 专有件才打手特化 kind。**

---

## 6. ROLE 的构成 + descriptor.skills[] 从 bind 派生

**【现状·已验真】** `ROLE = labels + descriptor(summary + skills[]) + bind(资源)`。A2A AgentCard = `render_agent_card(descriptor)`(**从 descriptor 渲染,不取 bind**);bind → `resolve_resources` → `resources.json`(角色携带的装备,**不自动进 A2A 卡**)。

**【已落地】`descriptor.skills[]` 从 bind⋈resources 派生**(`materialize/model/manifest.py:_a2a_skills_from_resources`;roster 不存 `skills:`,schema 明注派生不存——canonical 见 [`team-meta-model.md`](team-meta-model.md) §5,含 2026-07-03 代码核验)。这闭合了三件:A2A 卡真实反映装备;"ROLE = bind 拼成 A2A 标准"真正成立;资源 `description` 升级为 A2A `skill.description`(功能件)。

---

## 7. 控制面可移植:slash 命令是糖,实质是 MCP + skill

**【现状 2026-08-06 复核】** 四命令(`/do /next /learn /brain`)已升**一等 `kind:command`**:本体 `team/core/commands/<name>.md`、登记 `team/core/catalog.yaml`、hand-global 解析、per-hand 投影由 `core/hands.yaml` capability-matrix 分流(CC=native slash / Codex=degrade 进 AGENTS.md)——canonical 见 [`flat-artifact-kinds.md`](flat-artifact-kinds.md) 与 [`command-surface.md`](command-surface.md)。"困在 CC 糖"的旧现状已不存在。

**【决议】分层:**
- **slash 命令 = CC 糖**(个性化,无跨 L2 标准)。
- **实质 = brain-mcp 工具(标准件,12 意图 work_*/team_*/learn_deposit/recall_*) + 一段 procedure**。
- **Codex 无 slash 的等同路径**:① `codex mcp add --url <brain-mcp:8930>`(原生 streamable-http,`hands.yaml` 实测)→ 12 意图整套可调;② 把命令 procedure 落成 **SKILL.md**(Codex 支持)或 `AGENTS.md` standing 指令;③ 自然语言触发 → 等同 `/do` 或 `/next` 语义。

**【已被取代】**原提议"提升成 SKILL.md"被 flat-artifact-kinds 的 `kind:command` 方案取代(比 skill 更准:command 有 argument_hint/触发语义,skill 是知识);分层结论(糖 vs 实质=MCP+procedure)不变。

---

## 8. 命名对齐(去自造词)

**【决议】两处改名/重归类,对齐标准:**
1. **`does` → `description`**:`does` 就是资源的一句话描述(代码里直接当 description 用:`roster_resolver` skill_descriptions/tools_view、gen-roster-view `v["does"]=v.get("description")`),与 role 的 `descriptor.summary`、A2A 卡 `description` 同概念。**改名统一**(touch `team/core/catalog.yaml` + `team/core/catalog.schema.json` + `equip.py`/`gen-portal-view.py`/`gen-roster-view.py`/`roster_resolver.py`/`team_tools.py` + regen)。
   - **不对称备注**:role 的描述(summary)是**功能件**(喂路由);resource 的描述(原 does)现仅显示/推荐消费,**待 §6 落地后**升为 A2A `skill.description` 功能件。
2. **`toolset` 移出资源 → 引擎原生/enforcement**(同 §2 异类)。

---

## 9. 运行期正交线(与静态结构正交,别混)

**【提议·待建设】** 以下是**运行期**的事,挂 [`workflow.md`](workflow.md) 线,不进 kind/label 静态模型:
- **资源 PK(同类选哪个)**:同 kind 多个候选,每次运行怎么评分选择 —— 值得专门设计,现状无。
- **多 Hand 交叉验证**:本质是一个 **workflow 定义问题**(多手就一产物独立核验),非新原语。
- **操作(交互)两模式**:`manually`(人/PTY)vs `automatically`(`claude -p` headless)—— CC headless 吃计量、默认 `cc-headless-guard.sh` 拦死,创始人 `cc.sh on/off` 手动切。

---

## 10. 不变式与红线(沿用既有 ADR)

- **brain-mcp 0 改动**:物化/反向投射全在 team adapter 层,**不准 if-platform / if-kind 进 L2 核心**。
- **路由面不感知物化**:dispatcher 只按 role description 路由;plugin/workflow/skill 是 profile 携带的装备,**不进路由面**(沿用 routing 退役 owns 的结论)。
- **hand 编进 kind 名 = 结构不变式**:个性化族防 `hand` 漂移。
- **硬轴显式必填**(§3):hand/project 不继承。
- **promote 有门**:① → ② 走 HITL(镜像 `write_approval`),deposit(写私有运行态)可无门。
- **物化 ↔ 反向投射共用一张 `(资源性质 × hand)` 表**:双向对称,open-closed 在 hand 成立、kind 侧待补 `(kind×hand)` 物化器表。

---

## 11. 决议清单

**已拍定(本轮):**
- provider(LLM)= 属性,非硬轴。
- 资源分 标准件/个性化/引擎原生;个性化 hand 编进 kind 名。
- 个性化族含 cc-plugin/command/hook/workflow;OC 自带假肢=常驻基线、第三方才升 enable 资源。
- kind 不当 label;hand/project 不外分;硬轴显式必填、不继承。
- `does` → `description`;`toolset` 移出资源。
- 控制面:slash=糖,实质=MCP+skill;Codex 经 mcp add --url + skill/AGENTS.md。
- 反向投射三类落点;promote 有门、归 team-builder。

**待办(实现未做):**
- [ ] `descriptor.skills[]` 从 bind 派生(高杠杆,闭合 §6 三件)。
- [ ] 有门的 skill-promote `① → ②` + L2 商店反向导入读取器(源 B)。
- [ ] `(kind×hand)` self_supplement 物化器:cc-plugin per-enable 装、cc-workflow squad 槽(见 capability-materialization §5)。
- [ ] `does → description` 改名 + `toolset` 重归类。
- [ ] 硬轴显式必填 validator;移除 defaults 对 hand/project 的填充。
- [ ] `/work //team //learn //brain` 提升成 SKILL.md(可移植控制面)。
- [ ] 资源 PK 评分 / 多 hand 交叉验证(workflow 线)。

---

## 关联
- ★ [`resource-model.md`](resource-model.md)(ADR 0047/0048)—— **更根一层**:底座/资源(内容件·服务件)/profile 三层 · profile 自包含分发 · gateway 工具收窄 · 两使用模式(A严/B松)+ squad↔roster 边界。本章"标准件/个性化"是其"内容件/服务件 + kind"的投影。
- [`team-meta-model.md`](team-meta-model.md)(骨架真相源:节点/2 硬轴/标签/selector/A2A/adapter)· [`capability-materialization.md`](capability-materialization.md)(三类资源 + (kind×hand) 物化器缺口)· [`l2-platforms.md`](l2-platforms.md)(标准件/平移悬崖)· [`platform-projection.md`](platform-projection.md)(投影机制 self/ruler)· [`team-roster.md`](team-roster.md)(花名册/1.5 公民)· [`info-interaction.md`](info-interaction.md)(agentgateway / B 线)。
- ADR 0024(能力联邦)· 0034(元模型 v2)· 0036(底座编译器 + ruler)· 0038(/team↔/work)· 0039(每项目 squad)· 0044(单 MCP gateway)· 0021(reflux)· 0009(Hermes 中心)· 0011(hand 失明)。
- 代码锚点:`team/core/roster.yaml`(axes/defaults)· `team/materialize/model/roster_resolver.py`(`_resource_ctx`/`render_*`/`resolve_resources`)· `team/materialize/compile/projector.py`(self/ruler 双后端)· `team/materialize/compile/hermes/gen-profiles.py`· `team/core/catalog.yaml`· `team/schema/{roster,resources}.schema.json`· `team/core/hands.yaml`· `external/gateway/`(agentgateway)。
