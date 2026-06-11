# 学习篇 · 进化评估:怎么"优化路由评估"才对 —— darwinian 不是答案(2026-06-11)

> 背景:ADR 0016 后,角色=原生 profile、路由=原生 `kanban_decompose`(按 profile 描述匹配),容器实测
> **80.7%**。瓶颈 = gtm 集群 / architect↔researcher / dev↔pm 的 owns 重叠。这篇记的是**"怎么把这个评估
> 分数往上进化"** 这条线的调研与结论:**别拿通用进化框架硬套,先搞清 Hermes 原生到底怎么"进化"。**

## 一、我们想干的事:进化路由评估

把 80.7% 往上顶 = **优化"被评测的东西"**。在原生路由下,被评测的东西 = **每个 profile 的 description**
(原生 decompose 就读它路由)。所以"进化路由评估" = **进化 profile 描述,使路由准确率↑**。

第一反应:用 `darwinian-evolver`(看到它在 `optional-skills/` 里,以为是"原生进化器")。**这一步错了**,下面是为什么。

## 二、调研结论:darwinian-evolver 在 Hermes 里【不是】用来优化团队/路由的

| 问题 | 实情(出处) |
|---|---|
| darwinian-evolver 是 Hermes 自带的吗 | **是**,bundled optional skill(`optional-skills/research/darwinian-evolver`) |
| 它是给谁用的 | **给【用户任务】用的通用优化器**:用户说"帮我优化这个 prompt / 进化一个 regex / 改进这段 code/SQL",agent 拿它去搜更优解。SKILL.md "When to Use" 原话如此;tag=`research/prompt-engineering` |
| Hermes 核心调用它吗 | **不调**。grep 全仓只命中 `release.py`(打包)+ skill 自己的 test —— 纯 **agent 按需触发的技能**,没接进路由/decompose/profile 任何内部流程 |
| 它是 Hermes 自研吗 | **不是**,薄壳包外部 **imbue `darwinian_evolver`(AGPL)**;skill 明令"只 subprocess 调、绝不 import 进 Hermes" |
| 它的适用边界 | SKILL.md 明说:**"只有 2-3 个变体就别用、手写"**;适合大搜索空间 + 稳定 scorer |

→ **"用 darwinian 优化你的团队路由"根本不是它的用途。** 把它套上去要手写 ~60 行 Organism/Evaluator/Mutator
(还撞了 4 轮 API 不符)—— 那 60 行是**把通用框架硬 glue 到我们问题上的胶水,不是原生**。

## 三、Hermes 真正"进化自己"的是另一个项目(但不覆盖路由)

`NousResearch/hermes-agent-self-evolution`(**独立官方项目**,引擎 = **DSPy + GEPA**):
- 进化 Hermes **自身**:Phase1 **skills(已实现)** → Phase2 **tool 描述** → Phase3 **system prompt** → Phase4 **tool 代码**(后三 planned)。
- **GEPA** = 读**执行轨迹**搞清"为什么错"再针对性改(不是瞎变异)。
- ⚠️ **现在【不覆盖 profile 描述 / 路由】**;维护者说"架构可扩展到,但还没做"。

## 四、定论:今天没有"原生的路由优化器"可复用

- 通用 `darwinian-evolver` —— 用途是**用户任务**,不是这个;套上去=硬 glue。
- 官方 `hermes-agent-self-evolution`(GEPA)—— 域对(改 Hermes 自身描述),**但还没覆盖路由**。

→ **所以"用 darwinian 进化描述"并不比"让模型重写一次描述"更原生**——因为根本没有原生的路由优化器。
**现阶段最对的进化评估方式 = 复用模型本身**(把混淆的描述喂给 brain 模型,一次重写成互斥的 + 重跑
`score_native` 看涨没涨),~5 行、零框架、零外部依赖。**这不丢"复用原生"原则**(模型就是原生原语)。

## 五、可复用的原则(这条线沉淀下来的)

1. **"复用原生" ≠ "抓任何 bundled skill 硬套"** —— 要复用**对的原语**:
   - 优化几段**文本描述** → **模型**(一次重写),不是遗传框架。
   - **大规模、轨迹驱动、要上游回馈**的自改进 → **GEPA / `hermes-agent-self-evolution`**(等它/把它扩到路由)。
   - 通用进化框架(darwinian)→ 留给"用户给一个 artifact + scorer,让 agent 去搜"的场景。
2. **别用通用框架杀小鸡**:23 个描述、几对混淆,SKILL.md 自己都说"2-3 变体手写"。
3. **照真实 API 写,别照近似模板** —— 照 skill 文档的"近似模板"写 `evolve_desc`,撞了 4 轮(`--num_iterations`/
   `hyperparameter_config`/`EvaluationFailureCase` 字段/`EmptyLearningLogView` 路径)。该先 clone 读真源码再写。
4. **判"是不是原生做法",看两条**:① 该工具是不是为这个用途设计的(不是 = 你在 repurpose);② Hermes 核心
   有没有内部用它(没有 = 它不是内建工作流)。

## 六、决定 + 去向

- **丢掉 darwinian 那条**(删 `team/eval/adapters/evolve_desc.py`)。`score_native.py`(原生路由打分)+
  `to_batch.py`(batch_runner)留着,它们是真·原生评测适配。
- **进化评估** = 现阶段用模型一次重写混淆描述;**自动/严谨进化**留到将来接 `hermes-agent-self-evolution`(GEPA)
  并把它扩到"profile 描述/路由"(官方说架构可扩)——那是真原生路径,但属扩展项目级投入,非 turnkey。

来源:[darwinian-evolver skill issue #336](https://github.com/NousResearch/hermes-agent/issues/336) ·
[Evolutionary Self-Improvement issue #337](https://github.com/NousResearch/hermes-agent/issues/337) ·
[hermes-agent-self-evolution(GEPA)](https://github.com/NousResearch/hermes-agent-self-evolution) ·
[Imbue darwinian_evolver](https://github.com/imbue-ai/darwinian_evolver) · 本仓 `vendor/hermes-agent/optional-skills/research/darwinian-evolver/SKILL.md`
