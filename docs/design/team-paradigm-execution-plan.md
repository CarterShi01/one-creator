---
doc: design
title: "team 精简范式 — 落地执行计划(分阶段·依赖有序·反杂质守门)"
adrs: ["0034", "0036", "0024", "0044", "0021", "0045", "0046"]
last_reconciled: "2026-06-24"
---

# team 精简范式 · 落地执行计划

> **本章 = [`team-paradigm.md`](team-paradigm.md) §11 决议清单的实施编排。** 范式/决议读那篇;**怎么落、什么顺序、怎么验、怎么不引杂质**读这篇。
> 每阶段都是**一个 PR 大小、可独立验收、可单独回滚**的单元。机制真相源仍是 [`team-meta-model.md`](team-meta-model.md);物化缺口诊断见 [`capability-materialization.md`](capability-materialization.md)。

## 0. 排序原则 + 全局反杂质红线

**排序三原则:**
1. **机械→结构→机制**:先零行为变更的重命名(可瞬间回滚),再结构纪律,最后新机制。
2. **声明先于消费者**:被依赖的字段/不变式先落(如 `description` 改名、kind 家族声明),再落消费它们的逻辑(descriptor.skills 派生、物化器)。
3. **可逆先行、爆炸半径小先行**:加性/隔离的先做;改路由面、加新机制的后做且带门。

**全局反杂质红线(每阶段都受这几条约束,违反即停):**
- **brain-mcp 0 改动** —— 所有物化/反向投射在 team adapter 层;**不准 if-platform / if-kind 进 L2 核心**。
- **路由面不感知物化** —— dispatcher 只按 role description 路由;plugin/workflow 是携带装备,不进路由面。
- **glue-only,不造平行系统** —— 复用 ruler / agentgateway / workflow_v2 / team-builder / `/learn` 引擎 / 记忆 promote 门型;缺什么回既有件加,不另起炉灶。
- **每阶段过门**:`validate_roster.py --selftest --regen` + roster_resolver/manifest/projector selftest + `check_doc_drift.py` + CI `team-roster-validate` 全绿才算完。
- **不预建空件** —— kind/squad 槽只在有真资源时才加(不预铺 cc-workflow/cc-command 空 kind)。
- **不静默截断/铺平** —— 任何上限(路由标签数、top-N)必须 `log` 出来。
- **架构显著的阶段必须先出 ADR**(P3/P6);纯机械阶段(P1/P2/P7)不需要。

**依赖图(关键路径粗体):**
```
P1 命名(does→description) ──┐
                            ├─→ **P3 kind 二族+ADR** ──┬─→ P4 (kind×hand)物化器
P2 硬轴显式(隔离) ──────────┘                          ├─→ **P5 descriptor.skills 从 bind 派生** ──→ **P6 反向投射+promote**
P7 命令→SKILL.md(并行,独立) ───────────────────────────┘
P8 资源PK / 多hand验证(workflow 线,future,独立) ────────（不阻塞任何阶段）
```
关键路径 = **P1 → P3 → P5 → P6**;P2/P4/P7 是侧线/并行;P8 是未来独立线。

---

## P1 — `does → description`(纯重命名,零行为变更)

- **目标**:资源描述字段对齐标准(= role 的 `descriptor.summary` / A2A `description` 同概念),去自造词。
- **前置**:无。**最先做**(因为 P5 的 A2A `skill.description` 以它为源)。
- **改什么**(全是 `does:` → `description:`):
  - `team/core/resources.yaml`:68 条资源的 `does:` 字段。
  - `team/schema/core/resources.schema.json`:property 重命名(保持 required 不变)。
  - 消费者:`equip.py:88` · `gen-portal-view.py:44/57/65/76-77/90-91/108` · `gen-roster-view.py:33` · `roster_resolver.py:466/476/486` · `team_tools.py:264`。
  - regen:`.gen/`(portal.json / roster views / TEAM.md)。
- **怎么验**:`validate_roster --selftest --regen` 全绿;`git grep -n '\bdoes\b' team/` 在改后**清零**(除注释解释);`.gen` 重生成无报错。
- **回滚**:单次 revert(纯重命名)。
- **反杂质**:**只改字段名,不动任何消费者逻辑/显示文案/不加字段**。若 `.gen` 的语义内容变了(非字段名)= 出错。
- **ADR**:无(机械)。

---

## P2 — 硬轴显式必填 + validator(结构纪律,隔离)

- **目标**:`hand`/`project` 每个 role 显式声明、**不再从 defaults 继承**(继承硬轴=漂移向量,同 cc-plugin `hand:'*'` bug 根)。
- **前置**:无(隔离;可与 P1 并行)。
- **改什么**:
  - `team/core/roster.yaml`:① 从 `defaults.labels` 移除 `hand`/`project`(保留 `model` 等软属性默认);② 给所有靠继承的 role 显式补 `hand`/`project`(如 `architect` 补 `hand: claude-code`、`project: '*'`)。
  - `team/scripts/validate_roster.py`:加不变式 —— **`axes` 里声明的每个硬轴,必须在每个 role(及 resource)的 labels 里显式存在**,缺即报错。
- **怎么验**:validator 能抓"某 role 漏 hand";**关键回归门 = 改前/改后 `gen-profiles.py` 产出的 `.gen` 必须逐字节相同**(只是"把隐式变显式",值不变)——`.gen` 有 diff 即说明改错了值。
- **回滚**:revert roster.yaml + validator。
- **反杂质**:`.gen` 必须 byte-identical(证明零行为变更);**不碰软标签默认**(division/tier/autonomy 不动,见 team-paradigm §3:软标签可继承);不顺手"瘦身"label(创始人已定:tier/autonomy 留着)。
- **ADR**:并入 P3 的 ADR(同防漂移根)。

---

## P3 — kind 二族声明 + cc-plugin 正名 + toolset/cli 归位(★结构地基,出 ADR)

- **目标**:把扁平 `kind` 枚举重组成 **标准件 / 个性化 / 引擎原生** 三类,并给出**机器可校验的 portability 声明**;这是 P4/P5/P6 的地基。
- **前置**:P1(命名)。**出 ADR(暂记 0045「能力 kind 二族 + hand-fused 命名 + (kind×hand) 物化器」)**,收编 capability-materialization §5。
- **改什么**:
  - **ADR 0045**:决议 portable vs hand-bound 判据、hand 编进 hand-bound kind 名、cc-plugin 正名、toolset 出资源、cli 归类;`design_refs: [team-paradigm, capability-materialization]`。
  - `team/schema/core/resources.schema.json`:给资源加 `portability: portable | hand-bound`(机器可校验);hand-bound kind 名须带 hand 前缀。
  - `team/core/resources.yaml`:`plugin → cc-plugin`(27 条);逐条标 portability;**修 `:301` 等 cc-plugin 的 `hand:'*'` → `hand: cc`**(改名后结构上不可能再错);`toolset`(8 条)移出资源 → 引擎原生位(或单列 enforcement);`cli`(8 条,如 gh)归类(portable + install-hint,沿用 projector 发安装提示)。
  - `team/scripts/roster_resolver.py`:`RESOURCE_KINDS`(:27)更新(`plugin→cc-plugin`)。
  - `team/scripts/validate_roster.py`:加不变式 —— **hand-bound kind ⇒ kind 名带 hand 前缀 且 `labels.hand == 该 hand`(≠ `'*'`)**;portable ⇒ 可 `hand:'*'`。(结构性抓住 `hand:'*'` bug。)
- **怎么验**:validator 抓"hand-bound 资源标 hand:'*'";gen-profiles regen;全 selftest;CI。
- **回滚**:revert + ADR 标 superseded。
- **反杂质**:**不预建空 kind**(cc-workflow/cc-command/cc-hook 只在 P4/真资源出现时才加,现在不铺);**不把 profile 折进资源**(profile 仍是独立实体,见"明确不做");portability 声明保持**一个字段 + 命名约定**,不搞类目爆炸。
- **ADR**:✅ 0045。

---

## P4 — (kind×hand) 物化器:补 self_supplement 真实现(forward 缺口)

- **目标**:补上 `capability-materialization.md` §3-5 诊断的前向物化缺口 —— cc-plugin **per-enable** 真装、cc-workflow 落槽。**ruler 侧(skill/mcp/rules)不动**(已生效)。
- **前置**:P3(kind 家族 + cc-plugin 命名)。
- **改什么**(照 capability-materialization §5):
  - `squad.yaml` schema:加 `workflows` 槽(`plugins → cc-plugins`);`brain-mcp/selftest_squad.py:36` 同步。
  - `team/scripts/projector.py` `self_supplement`(:179-183):从"指针"升为**真 (kind×hand) 物化器注册表**,per-enable 触发:
    - `cc-plugin` → `CLAUDE_CONFIG_DIR=<profile> claude plugin install <n>@<mkt>` + `enabledPlugins`(不再只 install-team 批量)。
    - `cc-workflow` → 写/软链 `.js` 进 `<profile>/.claude/workflows/`。
  - 保持 `/team enable` **即时生效**语义(门 live 读 squad)。
- **怎么验**:enable 一个 cc-plugin 进项目 squad → 实测真装(smoke);enable 一个 cc-workflow → `.js` 落位;`selftest_squad` + projector selftest。
- **回滚**:revert;install-team 批量装 plugin 的旧路径仍兜底。
- **反杂质**:物化器是**一张 (kind×hand) 表/注册表,不是散落 if-branch**;**brain-mcp 0 改动**;**不碰 ruler 的活**(skill/mcp/rules 留 ruler);每个 cell 干了啥要 `log`。
- **ADR**:并入 0045(同一物化器线)。

---

## P5 — `descriptor.skills[]` 从 bind 派生(★A2A 能力面真实化,高杠杆)

- **目标**:让角色的 A2A 能力面**真实反映装备** —— 一次闭合 team-paradigm §6 三件:A2A 卡 skills 非空 / "ROLE = bind 拼成 A2A" 成立 / 资源 `description` 升为 A2A `skill.description` 功能件。
- **前置**:P1(description 作 skill.description 源)+ P3(kind 家族:只广告 portable 可感知件)。
- **改什么**:
  - `team/scripts/roster_resolver.py`:gen/manifest 期从 `resolve_resources` 派生 `descriptor.skills[]` —— 每个绑定的可感知能力 → 一个 A2A `AgentSkill {id, name, description(取自资源 description), tags}`;保留 descriptor 手写覆盖能力。
  - `render_agent_card` / `render_hermes_description`:skills 现非空;**`render_hermes_description` 给路由行的技能标签设上限/截断**(防"名字汤"——多装备时路由行膨胀)。
  - `team/scripts/validate_roster.py`:加 `descriptor.skills ⊆ resolved resources`(无幻影技能);card↔string 同源不变式仍守。
- **怎么验**:regen → agent-cards skills 非空;**路由准确率门** —— 改前/改后跑 `team-ops/routing/score_native.py` + `checkup.py`,**准确率不得回退**(守 team-roster §197「盲改 description 降 80→75」教训);若回退则收窄派生范围/调标签上限。
- **回滚**:revert(回到手写/空 descriptor.skills)。
- **反杂质**:**派生而非批量手写**(防漂移);**路由行技能标签有上限、并 `log` 截断**(不盲灌路由面);只广告 portable/可感知件(hand-bound 不乱进感知面);**路由准确率门是硬验收条件**,回退就不合并。
- **ADR**:轻量(改了路由面渲染)—— 出一节并入 0045 或单条 ADR,**验收条件写死 = 路由准确率不回退**。

---

## P6 — 反向投射 + 有门 skill-promote ①→②(★新机制,出 ADR,最后做)

- **目标**:把"手商店对象 / `/learn` 学到的"经**有门 promote** 注册进中心,让上游+别的手感知。反向投射 = 物化镜像,复用同一套分类。
- **前置**:P3(三类落点判据)+ P4(物化器)+ P5(descriptor.skills 落点已工作)。**出 ADR(暂记 0046「能力反向投射 + 有门 skill-promote」,建在 0021 reflux 上)**。
- **改什么**:
  - **有门 promote `① → ②`**(归 team-builder 生命周期):入 = 学到/导入的 skill + 角色归属提议;出(创始人 YES)= 入册资源(description)+ 经 P5 自动广告进归属 role 的 descriptor.skills + regen。**镜像记忆 promote 的 `write_approval` 门**。
  - **三类落点路由**(capability-materialization §1 判据):原子 → resources+bind;手特化 → hand-fused kind;**peer 产品 → 独立 A2A 名片 / MCP peer(不折进 role)**。
  - **L2 商店反向导入(源 B)**:读已接入手的本地 store(Codex `CODEX_HOME/skills/*`、CC `.claude/...`)→ 规约成资源/A2A skill。
  - `/learn` 前端**不动**(源 A);promote 尾巴是**独立的有门 op**。
- **怎么验**:导入一个 Codex SKILL.md → promote → 出现在 roster 且 decompose 感知(smoke);peer 注册 → A2A 名片在册、可路由委派;**无创始人 YES 时 promote 被门挡住**。
- **回滚**:revert;`/learn` deposit(无门)不受影响。
- **反杂质**:**promote 永远 HITL、一次一条、强制角色归属判断**(绝不自动灌路由——80→75 教训);**复用 `/learn` 引擎 + team-builder 链,不造平行反向通道**;**peer ≠ 折进 role 的 skill**(守判据);brain-mcp 0 改动。
- **ADR**:✅ 0046。

---

## P7 — `/work //team //learn //brain` 提升成 SKILL.md(可移植控制面,并行独立)

- **目标**:控制面去 CC 锁死 —— 命令的"实质 procedure"落成可移植 skill,Codex 拿到等同语义。
- **前置**:无(独立,可与 A-D 并行)。
- **改什么**:
  - 把 `team/bridge/commands/{work,team,learn,brain}.md` 的 **procedure** 提成 **SKILL.md**(标准件);CC slash 退化成**指向该 skill 的薄入口**(procedure 单一真相在 skill,不双写)。
  - Codex 路径:`codex mcp add --url <brain-mcp:8930>` + 加载该 skill + `AGENTS.md` standing 指令 → 自然语言触发等同 `/work plan`。
- **怎么验**:Codex smoke —— `codex mcp add --url brain-mcp` + 装 work skill → NL "把这个拆成卡" → 实测调 `kanban_decompose`,语义等同 `/work plan`。
- **回滚**:revert;CC slash 仍独立可用。
- **反杂质**:**procedure 不双写**(skill 是真相,slash 是薄指针);**不在 Codex 复刻 slash 机制**;OC 自带假肢 skill 是**常驻基线**,不做成 per-project enable(team-paradigm §2)。
- **ADR**:轻量(控制面可移植)——并入 team-paradigm 或一条短 ADR。

---

## P8 — 资源 PK 评分 + 多 hand 交叉验证(workflow 线,future)

- **目标**:运行期两件 —— 同类资源选哪个(评分)、多手就一产物独立核验。
- **前置**:无(运行期正交,**不阻塞** P1-P7)。
- **改什么**(design-first,先设计后实现):
  - **资源 PK**:同 kind 多候选,每次运行怎么评分选择(指标/权重/缓存)——纯设计,现状无。
  - **多 hand 交叉验证 = workflow 定义**:复用 `workflow_v2`(state-graph,见 master 6e15832)+ workflow-as-tool;不造新编排。
- **怎么验**:设计评审先行;实现阶段再补 selftest。
- **反杂质**:**留在 workflow 线,不污染 kind/label 静态模型**;**复用 workflow_v2,不建新 runtime**;标 future,不抢 P1-P6 节奏。
- **ADR**:design-first,暂缓。

---

## 1. 明确不做(防杂质清单)

以下**本计划范围外**,刻意不碰,避免 scope 蔓延:
- **profile 折进资源 kind 的完整统一** —— profile 仍是独立实体;本计划只做 P5(descriptor.skills 从 bind 派生),**不**把 profile 变成一种 resource kind(那是更大的单独议题)。
- **CC profile 从 self 迁到 ruler** —— CC subagent `.md` 留 self;不迁(ruler 落点形态不匹配,见 team-paradigm §4 wrinkle)。
- **provider 升轴** —— 保持属性(team-paradigm §1)。
- **label 瘦身**(tier/autonomy)—— 创始人已定:留着,只文档说明。
- **自动 promote / 自动反向回流进路由面** —— 永远有门(P6)。
- **预建空 kind / 空 squad 槽** —— 只在真资源出现时加。
- **碰 brain-mcp 核心** —— 任何阶段都不许。
- **新编排 runtime / 新反向通道 / 新 LLM 网关** —— 复用 workflow_v2 / agentgateway / ruler。

## 2. 建议的分支/PR 编排

| 批次 | 阶段 | 性质 | 可并行 |
|---|---|---|---|
| 批 1 | **P1** + **P2** | 机械/结构,零行为变更 | 二者并行,各一 PR |
| 批 2 | **P3**(含 ADR 0045) | 结构地基 | 单独 PR(阻塞 P4/P5) |
| 批 3 | **P4** ∥ **P5** ∥ **P7** | 物化器 / A2A 派生 / 控制面 | 三者并行(都只依赖 P3 或独立) |
| 批 4 | **P6**(含 ADR 0046) | 新机制,有门 | 单独 PR(依赖 P3+P4+P5) |
| 批 5 | **P8** | 运行期,design-first | future,独立 |

> 每个 PR 独立过 CI `team-roster-validate`;批 1 的 `.gen` byte-identical 是硬门;批 3 的 P5 路由准确率不回退是硬门;批 4 的 promote HITL 门是硬验收。

## 关联
- [`team-paradigm.md`](team-paradigm.md)(范式 + §11 决议清单,本计划的来源)· [`capability-materialization.md`](capability-materialization.md)(P3/P4 的诊断来源)· [`team-meta-model.md`](team-meta-model.md)(骨架)· [`team-roster.md`](team-roster.md)(路由准确率/盲改 description 教训)。
- 代码锚点:`team/core/resources.yaml` · `team/schema/{roster,resources}.schema.json` · `team/scripts/{roster_resolver,validate_roster,gen-profiles,projector,equip}.py` · `team/bridge/{commands,cc/hooks,hands.yaml}` · `brain-mcp/selftest_squad.py` · `team/team-ops/routing/score_native.py`。
- 拟出 ADR:**0045**(kind 二族 + hand-fused + (kind×hand) 物化器)· **0046**(反向投射 + 有门 skill-promote)。
