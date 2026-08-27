---
id: "0016"
title: "彻底对齐原生 Hermes:删自造 team/eval 抽象,角色=原生 profile,路由/评测/优化全交原生,唯一 OC 增量=external_bridge work"
status: superseded
date: 2026-06-11
deciders: [founder, architect]
consulted: [dev]
informed: [qa, security, pm]
tags: [architecture, team, eval, native-hermes, simplification, radical]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-11 彻底对齐原生 Hermes(从0复用设计)"
trigger: "深读 Hermes 代码确认:profile/skill/decompose-路由/batch_runner/darwinian-evolver 全原生;OC 重造了路由+一套自造 team/eval 抽象。创始人拍板:复用几乎每一层,只留 external_bridge 这一种特殊 work"
supersedes: ["0007", "0012", "0014"]
superseded_by: "0120"
depends_on: ["0009", "0010", "0013", "0015"]
related_to: ["0011"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0120](0120-three-usage-lines-and-resident-hermes-terminal-position.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0016. 彻底对齐原生 Hermes

> **Y-statement**:在深读 Hermes v0.15.1 源码、确认 **profile(角色单元)、skill(263 内置+19,932 hub,
> agentskills.io 标准)、kanban_decompose(就是路由器,按 profile 描述匹配)、batch_runner(评测引擎)、
> darwinian-evolver(GEPA 优化器)、skills_guard(skill 安全门)全是原生**、而 OC 却**重造了路由器 + 一整套
> 自造 team 抽象(ADR 0007 capability 模型 / 0012 owns 模型 / 0014 catalog)+ 一套自造 eval harness** 的背景下,
> 我们决定 **把所有"重造原生已有"的部分彻底删掉,角色 = 原生 Hermes profile distribution、路由 = 原生
> decompose、技能 = 原生 skill 库、评测 = 原生 batch_runner、prompt/描述优化 = 原生 darwinian-evolver**,
> 放弃一切自造抽象与折中方案,以达成"OC = 原生 Hermes + 一种特殊 work(external_bridge)+ 一层薄治理",
> 接受需要删除大量已提交代码 + 重建 team/eval 两个模块的代价。

> ⚠️ **更正(2026-06-11,详见 [`docs/research/learning-routing-eval-evolution.md`](../research/learning-routing-eval-evolution.md))**:
> 本 ADR 把**"优化 = `darwinian-evolver`(进化 profile 描述)"**列为原生路径——**这一条不成立**。
> darwinian-evolver 是给【用户任务】用的通用优化器(优化用户给的 prompt/regex/SQL/code),**不是 Hermes
> 优化团队/路由的原生做法,也没接进任何内部流程**;Hermes 真正的自改进项目是 `hermes-agent-self-evolution`
> (GEPA),但它**不覆盖路由 / profile 描述**。**结论:今天没有原生的路由优化器;"进化评估"现阶段用模型
> 一次重写描述,严谨自动进化留到将来接 GEPA 并扩展到路由。** 已删 `evolve_desc.py`。
> **ADR 其余结论不变**(角色=原生 profile、路由=原生 decompose、技能=原生 skill 库、评测=batch_runner、
> external_bridge=唯一特殊 work)——已容器实测原生路由 80.7%。

## Context

ADR 0009 转向后,OC 应是"Hermes 为中心 + 薄 glue"。但实测 OC 偏离了:自造了 router_provider、一套 team
capability 抽象(0007/0012/0014)、一套 eval harness(run_local/keyword)。深读确认这些**原生都有**:

| OC 自造的 | 原生 Hermes 已有(出处) |
|---|---|
| 23-role team 抽象 + roster 12 字段 schema | **profile**(`hermes_cli/profiles.py`):隔离 HERMES_HOME + config.yaml + SOUL.md + profile.yaml + **git 分发**(v0.14 "shareable profile distributions") |
| cto router(`router_provider`)+ owns/does_not 路由 | **`kanban_decompose`**:LLM 按 `profile.yaml description` 把任务匹配到 assignee profile(`kanban_decompose.py:87,72,244`) |
| catalog(plugins/skills/tools)+ assignment | **skill 库**(263 内置 + 19,932 hub + huggingface,agentskills.io)+ 每 profile `skills.disabled` opt-out + `toolsets` |
| eval `run_local.py` | **`batch_runner.py`**(并行 + checkpoint + 轨迹 + 工具统计) |
| 手调 router prompt(v3→v6) | **`darwinian-evolver`**(GEPA 进化器,把 eval 当适应度) |
| (无) | **`skills_guard`/`skills_ast_audit`**(skill 安全扫描 + 信任档) |

**原生真正没有的(= OC 合法增量,保留):**
1. **external_bridge**:原生卡执行 = `_default_spawn` 起自治 LLM worker;OC 的 bridge 让"人驱动外部 CC"也能插进同一 worker 生命周期。**这就是创始人说的"唯一的特殊 work"。**
2. **7 永久硬门治理**:原生只有工具级 approval(危险命令),没有业务级 7 硬门(merge/花钱/对外/删/凭证/法务/上线)。
3. **roster 作为 DRY 源**(可选):一处声明 → 生成 N 个原生 profile distribution(glue,非轮子)。

## Decision

**一句话:删掉所有"重造原生"的,角色=原生 profile、路由=原生 decompose、技能=原生 skill、评测=batch_runner、优化=darwinian-evolver;OC 只保留 external_bridge work + 薄治理 + roster 生成器。**

### 删 / 留 / 交原生 三张清单

**🔴 删(重造了原生,彻底删除):**
- `brain-mcp/` 里的自造路由(若有)、`team/eval/router_provider.py` 的**生产路由角色**(keyword/llm 模式作为"路由器")、`run_local.py`(被 batch_runner 取代)、keyword `SIGNALS` 表。
- `catalog/` 作为独立概念**解散**(它把原生+OC 混一处)。✅已执行:`skills/`→`team/skills/`、`tools.yaml`→`team/` 根(均〈原生〉),`hands.yaml`+`plugins.yaml`→`team/bridge/`(均〈OC〉保留)。详见上"catalog 解散的定论"。
- team 自造的"能力分配二维矩阵"心智里**只有 skills/tools 降为原生**(skill 库 / config.mcp_servers);**plugins/engines 不是原生概念、保留为 bridge/ 的 OC 层**(plugin=engine-agnostic CC bundle 封装,原生没有)。

**🟢 留(原生没有,OC 真增量):**
- `brain-mcp/bridge.py` + `hermes-patches/0001-kanban-handoff-worker.patch` + `make_spawn_fn` —— **external_bridge,唯一的特殊 work**。
- run-id 一致性 + cancel(ADR 0010,bridge 用)。
- 7 硬门治理 —— 但**降为 SOUL 指令 + 原生 approval hook**,不再是独立精密层。
- `team/core/roster.yaml` —— **降为"生成原生 profile distribution 的 DRY 源"**(ADR 0015 的 gen-profiles 思路),不再是自造 schema 真相源。

**🔵 交原生(把该原生干的交给原生):**
- **路由** → 原生 `kanban_decompose`(喂好 `profile.yaml description` = 角色 does/owns)。
- **角色** → 原生 profile distribution(`hermes profile create`/git 分发);roles/<role>.md = SOUL,roster.does/owns → `profile.yaml description`。
- **技能** → 原生 263+ 库 + hub;角色按需 `skills.disabled` opt-out;CC 插件留给 external_bridge 那侧的 CC harness。
- **评测引擎** → `batch_runner`(probe→jsonl,跑真 cto profile = 真路由)。
- **优化** → `darwinian-evolver`(进化 `profile.yaml description`,适应度 = batch_runner 路由准确率),模型指向本地 proxy。
- **skill 治理** → `skills_guard`(安全门),不自造。

### 重构后的两个模块

**team/(从一套抽象 → 一个生成器 + 原生 profile 蓝图 + 一个 OC 执行层 bridge/):**
```
team/
├── roster.yaml          # DRY 源:角色 → 生成原生 profile distribution(does/owns→description)+ 能力分配(slug)
├── roles/<role>.md      # 每角色 SOUL(+ 7硬门治理指令段)
├── skills/              # 〈原生〉自建 SKILL.md → profile skills/      ← 原 catalog/skills/
├── tools.yaml       # 〈原生〉MCP/CLI 工具端点注册表 → config.mcp_servers ← 原 catalog/toolhands.yaml(ADR0016 改名 tool,hand 专留给 engine)
├── scripts/
│   ├── gen-profiles.py  # roster + roles/*.md → 原生 profile distribution(profile.yaml/config/SOUL)
│   └── install-team.sh  # 调原生 profile distribution 装上;external 角色走 bridge
├── bridge/              # ★〈OC〉原生没有、保留的执行层:
│   ├── (bridge.py + patch + handoff)  # external_bridge = 唯一特殊 work
│   ├── hands.yaml     #   执行器(CC/Codex)注册表       ← 原 catalog/hands.yaml
│   └── plugins.yaml     #   plugin 层:per-engine CC 插件 bundle 来源 ← 原 catalog/plugins.yaml
└── (catalog/ 壳解散)
```

> **catalog 解散的定论(2026-06-11 讨论):** catalog 是个混装柜(原生+OC 混一处),才显得"要折叠"。解散后
> 4 成员各归本层:**〈原生〉** `skills/`(自建技能)、`tools.yaml`(MCP 端点)随 roster 物化进原生 profile
> config;**〈OC,保留〉** `hands.yaml`(执行器注册)、`plugins.yaml`(plugin 层)进 `bridge/`。
> **澄清两个易混点:**(a)**原生 Hermes 自己有 `plugin`**(PluginManager:Python 运行时扩展/hooks/providers)——
> 和 OC 的 `plugin`(= **CC 插件 bundle 标准**,superpowers/wshobson…)**同名不同物**;OC 的 plugin 是 engine-agnostic
> 封装(CC 今天、codex 将来),按 role 声明、物化到各引擎原生格式,**这层 glue 原生没有 → 保留**。
> (b)plugin 数据三轴不冗余:**分配**在 roster、**来源**在 `bridge/plugins.yaml`、**落地**在 CC `settings.json`。
> 真·OC 独有的只剩 `bridge/`(external_bridge + plugin/engine 层);其余全对齐原生。

**eval/(从自造 harness → 原生引擎 + OC 测试资产):**
```
team/eval/
├── probe-*.csv          # OC 资产:labeled task→role(留)
├── adapters/
│   ├── to_batch.py      # probe → batch_runner jsonl
│   ├── score_native.py  # 读 batch_runner 轨迹 → assignee → 准确率/混淆(评原生 decompose)
│   └── evolve_desc.py   # darwinian-evolver 驱动:进化 profile 描述,适应度=score_native
└── (router_provider 的路由模式删;run_local 删;keyword 删;bench/ 留作机制锚)
```

## Consequences
- 好:OC 体量塌一半;心智 = "原生 Hermes + external_bridge + 薄治理 + roster 生成器";"跟原生长大、复用生态"彻底落地;路由/技能/评测/优化全随上游免费进化。
- 代价:删大量已提交代码;team/eval 重建;部分需容器验证原生 profile 路由实跑。
- 后续:roster 生成纯原生 profile;eval 改评"原生 decompose";governance 降为 SOUL+hook。

## Links
- supersedes: 0007(capability 模型)、0012(owns 模型)、0014(catalog)——其结论被"用原生 profile/skill/decompose"取代
- depends_on: 0009(Hermes 中心)、0010(run-id/cancel)、0013(subagent harness 留给 CC 侧)、0015(gen-profiles 思路保留)
- 验证出处:`hermes_cli/profiles.py`、`hermes_cli/kanban_decompose.py`、`batch_runner.py`、`optional-skills/research/darwinian-evolver`、`tools/skills_guard.py`
