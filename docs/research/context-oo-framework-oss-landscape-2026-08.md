> ⚠️ **历史调研档(去锚定,无权威)。** 系统现状以 `docs/design/` 为准;本文是外部调研 + 可行性评估,
> 不是设计决议,也不是实施计划。凡本文建议被采纳,应落进 `docs/briefs/` 再进 `docs/design/`。
>
> **调研日期 2026-08-18。** 对象是「统一的面向对象 context 编程框架」这个设想:
> 基类 / 派生类 / 类成员对象,核心控制**渐进式披露**与**给不同 agent 编译 distribution**,
> 类 ≈ team 的 role,底层两大概念 = skill + mcp(标准协议),可做 service 脚手架也可 local,
> OC 基于它重建,未来开源(英文注释)。
>
> 可信度:✅ 一手/官方 · 🟡 多源共识 · ⚠️ 本文推断。
> 姊妹篇:[`palantir-ontology-and-oc-citizen-model.md`](palantir-ontology-and-oc-citizen-model.md)(ontology 侧对照)。

# 面向对象 Context 编程框架 —— 现状盘点 + 业界调研 + 可行性评估

## 0. 一句话

**这个框架已经存在,只是没有被命名、没有被抽出来、名字叫 `domain/` + `team/resolver.py` + `distribution/`。**
所以问题不是"能不能实现",而是**"抽取重构"**——外部调研的结论是这一层确实是空的
(没人占住),OC 现有代码是该空位上目前最完整的一份实现;但设想里的三个词
(**继承 · 类成员 · 类=role**)需要各修正一次,否则会从现有的正确形状退回到更弱的形状。

---

# 第一部分 · 现状盘点:现在的抽象长什么样

## 1.1 `domain/` —— 已经是一套 OO 框架,只是没这么叫

| 设想里的部件 | 现有落点 | 现状 |
|---|---|---|
| 基类(数据) | `Citizen` `domain/citizen.py:49` | ✅ 有。只声明字段不声明行为;字段声明序 = 持久化序;引用解析失败降级 `BrokenRef` 不抛;读不跑不变量、写后跑 |
| 基类(行为) | `Manager` `domain/manager.py:265` | ✅ 有。`__init_subclass__(owns=, context=, definition=)` 在**建类那一刻**校验写契约,签名与 `OperationSpec` 不符直接 `TypeError` |
| 方法即声明 | 七个装饰器 `@read/@write/@transition/@append/@document/@amend/@compile` | ✅ 有。装饰器同时携带 **改什么 + 怎么改 + approval 档位 + 校验器** |
| 统一调用入口 | `Manager.invoke()` `domain/manager.py:444` | ✅ 有。写操作强制进 `operation_context` |
| 类成员对象 | `ContextSource` / `ContextSink` / `ContextChannel` `domain/context.py:114+` | ✅ 有,且这是**最被低估的一块**(见 §3.2) |
| 编译产物 | `domain/compiler/{discover,reflect,catalog,serialize}.py` → `.gen/domain-surfaces.v2.json` | ✅ 有。四步不共享状态,产出带 `content_digest`,`--check` 即漂移门 |
| 非结构化公民的旁路 | `<公民>/domain.yaml`(memory / notebook / desk) | ✅ 有。带 `owns` **与 `does_not_own`** ——后者是显式的负空间声明 |
| **继承 / 派生类** | —— | ❌ **没有**。九个公民之间零继承,复用靠共同基类,不靠父子 |

**这一层的真实成色**:`domain/` 全部依赖 = 标准库 + `yaml`(实测:`grep` 出的非 stdlib import 只有 `yaml` 与 `domain.*` 自身)。
**零业务耦合,零框架依赖,5794 行。** 这是"能不能抽出来开源"这个问题的直接答案。

## 1.2 `team/` —— 不是类继承,是 **trait + selector 级联**

设想说"类就相当于 team 中的 role"。现状不是这样,而且**现状比设想更对**:

- `roster.yaml`:角色是**扁平列表**,每个带 `labels{hand, project, division}` + `description` + `bind[]`。**没有 `extends`,没有父指针。**
- `catalog.yaml`:资源(`skill` / `mcp` / `cc-plugin` / `command` / `hook`)也带 labels,含 **`tier: 0..3`**——这就是渐进披露的层级轴,只有 tier 0 常驻。
- `labels.yaml`:闭集登记。`kind/hand/project/division/tier` 的合法值必须先登记,typo 即编译失败。`tags` 更狠——**`boundary_only: true`**,加一个值必须写明它标记的是哪条系统边界(归属/信任/生命周期),功能类新词自动报红。
- `resolver.py`:K8s label selector 语法 + OC 两处扩展(布尔组合、`~` 子树匹配),`_specificity` 决定**匹配多条时更具体的赢**。
- 组级 `bindings` 用 `select:` 表达式批量下发(`division ~ engineering and hand == claude-code`)。

**关键一句**(roster.yaml 原注释):层级树活在 `division` label 里,**零父指针**——
这样 `engineering` 加深成 `engineering/backend` 时,子部门自动继承组级资源,不掉链。

这就是 **trait/mixin + CSS 级联**,不是 Java 继承树。它已经解决了继承会撞上的菱形问题。
`team/resolver.py` 同样零业务依赖(stdlib + yaml)。

## 1.3 `infra/` —— 只读声明图,零写口

五张 YAML(`machines` / `components` / `hands` / `expectations` / `procedures`)+ 各自 schema。
形态与其余八个公民差别大到单独成枝:**只读、图结构、1 个操作、0 个读面**。
两条值得带进框架的纪律:

- **关系全部从声明派生,一处也不手抄**——边不是声明的,是推导的。
- **断言与规程是独立的一级对象**,所以一个东西能挂多条检查;而"没人看着"的表达方式是**没有断言**,不是一个 `monitored: false` 字段。

## 1.4 渐进披露与分发编译:已经各有一套完整实现

**渐进披露**四层 + 三个物理落点(`docs/design/5-surfaces/progressive-disclosure.md`):

| 层 | 装什么 | 物理落点 |
|---|---|---|
| L0 常驻 | **只有入口,不含答案** | 入口 `description` 一行 + `HAND_SURFACE` 闭集(`brain-mcp/kernel/boundary/persona.py:294`)+ catalog `tier: 0` |
| L1 按需 | 那个入口的正文 | 用到才读 |
| L2 深钻 | 具体记录/卡片/文件 | 明确要细节时 |
| L3 人 | 状态栏 | **一个字都不进 agent 上下文** |

预算工具 `brain-mcp/kernel/boundary/disclosure_budget.py` 被**读面与 ContextPack 共用**——
"一次给多少"在两处是同一个答案;上下文编译预算被**硬夹在 0–64**(`brain-mcp/app/context_compiler.py:28`),
调用方给多大都不作数。

**分发编译**六段流水线(`docs/design/4-distribution/distribution.md`):

```
resolve → plan → render → package → apply → reconcile
```

三个设计点在整个业界同类工具里都没有第二份(见 §2.D):
- `InstallationPlan` **不含文件内容**,只有语义;`RenderedTree` 才有字节。两个指纹分开,所以"改渲染模板"不会看起来像"改业务"。
- `distribution/targets/<hand>.yaml` 十三项能力逐项 `native` / `emulated` / `unsupported`。**不取交集,也不假装支持**——三个目标的"同会话刷新"全写 `unsupported`。
- 安装是**带回滚的文件事务** + 每目标一份**拥有清单**(`~/.oc/installations/`),不在清单里的文件一律不碰。

## 1.5 一张总账

| 框架该有的 | OC 现有 | 缺口 |
|---|---|---|
| 基类 + 声明式成员 | `Citizen` + `Manager` + 七装饰器 | 只差**没有对外命名与文档** |
| 类成员对象 | `ContextSource/Sink/Channel` + `ContextConfig`(持久)/`ContextEnvironment`(永不落盘) | 只有 Goal/Project/WorkItem 实现了 `ContextProtocol`,**role 还没有** |
| 继承 / 派生 | 无 | trait + selector 级联(**建议保持,别改成继承**) |
| 渐进披露控制 | 四层 + tier + 闭集工具面 + 硬夹预算 | **披露层级是人手标的 `tier`,不是从声明推导的** |
| 编译 distribution | 六段流水线 + 能力矩阵 + 事务安装 | `distribution/` 有业务泄漏:实测 import 了 `oc_project` `project.governance` `squad_policy` `oc_mcp` |
| skill / mcp 作底层协议 | catalog `kind: skill\|mcp\|cc-plugin\|command\|hook` | ✅ 已对齐业界标准(见 §2.A) |
| service / local 双模 | `brain-mcp/kernel`(6723 行)与 `brain-mcp/app`(7523 行)已分层 | kernel 里仍混着 OC 专有件(`project_intent_rows.py` 等) |

---

# 第二部分 · 业界调研(2026-08)

按**层**切,不按项目切——因为这个设想横跨四层,分开看才知道哪层已被占、哪层是空的。

## A. 协议层 —— 已经定型,直接复用 ✅

| 协议 | 状态 |
|---|---|
| **MCP** | 2026-07-28 版规范:**核心转为无状态**请求/响应,方法与工具名走 HTTP header 以便网关路由授权 |
| **Agent Skills / SKILL.md** | Anthropic 2025-10-16 发布,2025-12-18 作为**开放标准**发布;Codex(`.agents/skills`)、Copilot(`.github/skills/`)、VS Code、Cursor、Goose 均已支持;**三段渐进披露写进规范本身**(discovery → activation → execution) |
| **AGENTS.md** | OpenAI 2025-08 发布,2025 年底移交 Linux Foundation 的 **Agentic AI Foundation (AAIF)**;60,000+ 仓采用 |
| **A2A** | AAIF 治理;Google ADK 侧宣称 50+ 伙伴跨框架互操作 |
| AAIF 白金成员 | AWS · Anthropic · Block · Google · Microsoft · OpenAI |

**对设想的意义:**「底层是 skill 和 mcp 两大标准协议」这个赌注**已经赢了**——
这不再是一个技术选择,而是既成的行业地基。框架站在它上面是加分,不是风险。

## B. 运行时 / 编排框架 —— 极度拥挤,不要进 ⛔

LangGraph(图 + 状态机 + durable execution,受监管行业默认)· CrewAI(role/goal/backstory 的 crew)·
Google ADK(层级式 + 分层存储/编译视图/管线处理/严格作用域)· OpenAI Agents SDK(handoff)·
Strands(内置 Graph/Swarm)· Agno · AutoGen/AG2 · Claude Agent SDK · Docker cagent。

**四种模式已经跑出来:图式 · 角色式 · handoff 式 · 层级式。** 这层是红海,且 OC 的
glue-only 总纲本来就说不要拥有执行循环。**框架必须定位成"在 agent 框架之下",不是"又一个 agent 框架"。**

## C. 可移植的声明式 agent 规范 —— 有人做,但没做到这个设想 🟡

**Open Agent Specification (Agent Spec, Oracle, arXiv 2510.04173)** 是最正统的一份:
组件为 LLM / Tool / Agent / Flow,`$component_ref:{ID}` 符号引用,I/O 走 JSON Schema 静态校验,
一次声明跨框架执行。

它的 **roadmap「尚未包含」清单几乎逐条对应设想的核心**:
> memory 组件 · planning 抽象 · datastore · **MCP 工具支持** · **context budgeting / token 管理** ·
> **role 继承或 skill 层级** · **分发/安装机制**

这是本次调研最有力的一条外部证据:**最正统的可移植规范,显式地把这个设想里的每一件事都放在了范围之外。**

**Docker cagent / docker-agent**:YAML 定义 model + instruction + toolset + sub-agent,
经 **OCI registry** 分发(`docker agent run myorg/agent:tag`)。打包分发强,
但无能力矩阵、无事务安装、无 context 纪律、无角色继承。

**Letta agent file (`.af`)**:序列化有状态 agent(system prompt、可编辑 memory、工具配置、LLM 设置),
**memory block** 是把上下文窗口切成离散功能单元的抽象——最接近"context 作为类成员对象"。
但它是**运行时状态快照格式**,绑 Letta 自己的 runtime,不是类型系统。

## D. 多目标配置分发 —— 有一个真实赛道,但整体很浅 🟡

**Ruler**(`intellectronica/ruler`,npm `@intellectronica/ruler`)是这个赛道的代表:
一个 `.ruler/` 目录 → 自动分发到 **agentsmd · amp · copilot · claude · codex · cursor · windsurf ·
cline · aider · firebase · gemini-cli · junie · augmentcode · kilocode**,支持 **MCP server 配置传播**、
嵌套规则加载、`ruler.toml` 定向配置、自动 `.gitignore` 管理。同族还有 rulesync / agent-md 等。

**但整个赛道的做法是"文本文件复制"**:没有目标能力矩阵、没有语义计划与字节渲染的分离、
没有拥有清单、没有事务与回滚、没有确定性指纹。

⚠️ **判断:OC 的 `distribution/` 比这个赛道里已有的东西都完整。这是最容易被外界立刻理解的差异点。**

## E. 渐进披露 —— 全行业在做,但做法是"检索",不是"编译" 🟡

- `skills-mcp`:可自托管、语义可搜的 Skills 注册表,**三层渐进披露**,任何 MCP agent 运行时按需加载
- `agentskills-mcp`:把 Agent Skills 带给任意 MCP agent;`claude-skills-mcp`:向量检索
- MCP 动态工具发现:M365 Copilot 已 GA;`mcp-gateway-registry` 用 sentence transformer + 向量检索排序工具
- AWS Prescriptive Guidance 已把 tool filtering / 语义搜索写成推荐做法
- 效果数据:某方案称相对全量加载**减少约 94.4% 初始上下文**

**共同形状:先建一个大池子,再用语义检索捞。** 这是**运行时召回**。

OC 的做法相反——**披露层级是声明出来的**(`tier`)、工具面是**显式闭集**、预算被编译器**硬夹**、
读面与 context pack 共用同一套预算工具。这是**编译期裁剪**。
两者不冲突,但没人把后者做成框架。

## F. 角色 / persona 继承 —— 唯一一个真正撞车的项目,但还很早 🟡

**OpenPersona**(`acnlabs/OpenPersona`)是本次调研里**最接近这个设想的东西**:
- 四层:**Soul**(`persona.json` 身份/品格/伦理)· **Body**(运行基质:physical/runtime/appearance/interface)· **Faculty**(通用能力:表达/感知/认知)· **Skill**(专业动作)
- **Persona Fork**:子 persona **继承父的约束层**(演化边界、faculty、skill、runtime),运行态从零开始;`soul/lineage.json` 记父 slug + constitution 的 SHA-256,可回滚可追系
- **三道闸**:Generate(校验声明)· Install(校验 constitution)· Runtime(强制演化边界)
- 产物是**自包含的 SKILL.md 技能包**,`openpersona skill install --runtime/--all` 装到 37+ agent(`.claude/skills/`、`.cursor/skills/` …)
- 成熟度:**47 stars** · 324 commits · 607 tests

⚠️ **这是双向信号**:形状是可想的、有人在想(不是幻觉);但 47 stars 说明**这个位子还没被占**。
它的弱项恰好是 OC 的强项——无 token 预算与渐进披露机制、无能力矩阵、无事务安装、无编译期漂移门。

同族:`gitagent`(git-native:`agent.yaml` + `SOUL.md` + `RULES.md` + `DUTIES.md`)。
**OxyGent 的 Oxy 抽象**(arXiv 2604.25602)明确选择 **composition over inheritance**——
与 §1.2 的现状判断一致。

## G. Context Compiler —— 概念已成型,实现是空的 ✅ 最强信号

2026 年这个词已经被反复提出:
- *Context Engineering Needs a Compiler*(Mnemoverse)
- *The Context Compiler: Delivering the Right Context at the Right Time at the Right Token Budget*(Eric Broda, 2026-02)
- *Context Kubernetes: Declarative Orchestration of Enterprise Knowledge for Agentic AI*(arXiv 2604.11623)
- Google ADK 的 context 架构:分层存储 · 编译视图 · 管线处理 · 严格作用域
- ACE(Agentic Context Engineering):Generator / Reflector / Curator 三角色自管预算

而调研中最关键的一句结论(🟡 多源共识):

> **截至 2026 年中,没有任何主流框架把「排序 + 预算 + 来源可溯 + 确定性的每轮组装」
> 作为一个可观测、可测试的独立组件交付。**

**这正是 OC 的使命句(上下文编译器)所占的位置,而且外部独立地确认了它是空的。**

## H. Ontology —— 参考对象已有开源替身,但那是数据侧 ⛔

Palantir Ontology 的开源对照:**Semantica**(图原生:知识图谱 + ontology 管理 + 决策智能 + provenance)、
**d.AP**(RDF/OWL 开放标准)。业界评估是"成熟目录 + 编排 + agent 的组合已覆盖 Palantir 70–80% 能力"。

但这些是**数据 ontology**。OC 的公民模型建模的是**所有权 + 操作 + approval 档位**,
更接近 Palantir 的 **Action Type** 而不是 RDF 三元组。
**结论:ontology 参考已经完成使命,不必再往这个方向对齐**(详见姊妹篇)。

## 业界总图

```
        已定型,复用            拥挤,别进            空位
A 协议  MCP/Skills/AGENTS.md
B 运行时                    LangGraph/CrewAI/ADK/…
C 可移植声明                   Agent Spec/cagent      ← 显式不做 context/继承/分发
D 多目标分发                   Ruler/rulesync         ← 只做文本复制,浅
E 渐进披露                     skills-mcp/动态发现     ← 全是检索,不是编译
F 角色继承                                            ← OpenPersona 47★,基本空
G context 编译                                        ← 概念热,实现空 ★★★
H ontology  Semantica/d.AP                            ← 数据侧,不是这条线
```

**空位在 D∩E∩F∩G 的交集上:一个把角色声明编译成有界上下文与目标原生装配的编译器。**
这不是一个赛道里的第 N 个玩家,是四个赛道之间没人站的那块地。

---

# 第三部分 · 能不能实现:能,但设想里有三个词要修正

## ✅ 可行性硬证据(实测,非推断)

| 证据 | 数据 |
|---|---|
| kernel 可抽取性 | `domain/` 非 stdlib 依赖**只有 `yaml`**,零业务 import,5794 行 |
| selector 引擎可抽取性 | `team/resolver.py` 依赖 = stdlib + yaml |
| service/local 双模已有骨架 | `brain-mcp/kernel` 6723 行 / `brain-mcp/app` 7523 行,已分层 |
| 分发层可抽取性 | ⚠️ **有泄漏**:`distribution/` import 了 `oc_project` `project.governance` `squad_policy` `oc_mcp` |
| 纪律已有机器守 | `build_surfaces.py --check`(漂移门)· `check_domain_layout.py`(布局门)· `validate-adr.py`(文档门) |

**"能不能实现"在工程上已经不是问题——一半的代码今天就能原样搬走。**

## ⚠️ 修正一:「继承 / 派生类」→ 保持 **trait + 编译期解析**,只给基类留"协议与不变量"

设想的 `基类 → 派生类` 若照 Java 那样落地,会**从现有的正确形状退回**:

1. **菱形问题是必然的,不是偶然的。** 一个角色同时要 engineering 的 skill 和 gtm 的 mcp——
   `division` 在 OC 里本来就是一棵**多父可达**的树,靠 `~` 子树匹配 + `_specificity` 解决;
   换成单继承会立刻卡住,换成多继承就要自己实现 MRO。
2. **提示词/上下文不像方法那样"覆盖",它是拼接的。** 方法覆盖有明确语义(替换);
   一段 skill 正文被"覆盖"是什么意思?没有答案。所以继承在这里天然半失效。
3. **OC 已经显式否决过父指针**并写下了理由(roster.yaml:"零父指针,树活在 label 里")。

**该保留的"面向对象"是这个形状:**

| OO 概念 | 在框架里的正确对应 |
|---|---|
| 基类 | **协议与不变量**:必须声明什么(truth / owns / does_not_own)、approval 怎么判、预算怎么夹、签名与契约必须一致 —— 即今天的 `Manager.__init_subclass__` |
| 派生类 | **一份成员声明**(context 成员 + 操作 + 入口),不是"继承一个父角色" |
| 类成员对象 | `ContextSource` / `ContextSink` / `ContextChannel` |
| 复用机制 | **trait/binding + selector 特异度**(CSS 级联 / K8s / Rust trait),不是继承树 |
| 多态 | 同一份 surface 编译到不同 target,由**能力矩阵**表达差异 |

⚠️ 若确实需要 `extends`,把它限制成**单父、浅层、只继承默认值**(等价于 OpenPersona 的
"继承约束层、运行态归零"),并且**禁止继承 context 成员**——成员必须在本类显式声明,
否则渐进披露的预算就不可静态计算,而"可静态计算"正是这个框架的卖点。

## ⚠️ 修正二:「类成员对象」的内容是 **context 成员**,不是 tool 成员

"一个角色拥有哪些 skill / mcp / tool"——cagent、CrewAI、OpenPersona、Ruler **全都做了**,
这不构成差异点。

差异点在于:**角色声明它的 context 从哪来、往哪落、走哪条通道,各带 `audience` 与 `budget`,
框架据此为每个接收者编译一份有界的包。**

`domain/context.py` 里这几个 dataclass 已经把字段定对了——
`ContextSource(id, kind, ref, purpose, when_to_read, required, access, audience, budget)`:
`purpose` 与 `when_to_read` 是**必填**,`audience` 去重,`budget` 非负。
这就是"给 agent 的说明书"与"给编译器的预算"合在同一个声明里。

**今天的缺口:只有 Goal / Project / WorkItem 实现了 `ContextProtocol`,role 没有。**
"类 = role"这个设想真正要做的一件事,就是**让 role 也成为 context host**。
这是整个重构里最小、最值钱的一步。

## ⚠️ 修正三:开源边界必须切成三层,`brain-mcp` 的 51438 行不能整块搬

| 层 | 内容 | 开源 | 规模 |
|---|---|---|---|
| **L0 kernel** | Citizen/Manager 元模型 · 七装饰器 · surface 编译器 · ContextProtocol + 编译器 · disclosure budget · selector 引擎 · 分发六段 + target 能力矩阵 | ✅ 开源,全英文 | ≈ 10–12k 行 |
| **L1 stdlib** | 参考公民(file-tree 型)· 参考 target(claude-code / codex)· CLI · 一份 e2e 红绿例 | ✅ 开源 | ≈ 3–5k 行 |
| **L2 OC** | 九个业务公民 · roster/catalog 实际内容 · `brain-mcp/app` 与 `usecases` · cockpit · infra 声明 | ❌ 私有 | 其余 |

**local 模式 = 把编译产物落成目标原生文件(`distribution/apply`);
service 模式 = 把同一份 surface 经 MCP/HTTP 提供出去(`brain-mcp/kernel`)。**
双模不是两套实现,是同一份编译产物的两个消费端——这个结构今天就成立。

## 风险清单(按大小)

| 风险 | 说明 | 处置 |
|---|---|---|
| 🔴 `distribution/` 业务泄漏 | 实测 import `oc_project` / `project.governance` / `squad_policy` / `oc_mcp` | 抽取前先加**import 闸**(照 `check_domain_layout.py` 的做法),让泄漏在 CI 报红 |
| 🔴 语言成本 | 仓内注释/文档几乎全中文;开源要求英文注释 | 只对 L0/L1 做,且**一次性**;L0 的 `domain/citizen.py` 已经是英文,说明成本可控 |
| 🟠 定位被误读 | 一旦被读成"又一个 agent 框架",立刻掉进 §2.B 的红海 | 定位句必须是**在 agent 框架之下**:capability & context compiler,不拥有执行循环 |
| 🟠 人这一侧的编译未实现 | 使命是"两种分辨率",但只有 agent 侧是编译器,人侧是 cockpit 手写代码 | 开源 v1 **明确只做 agent 侧**,人侧留接口 |
| 🟡 `tier` 是人手标的 | 披露层级今天不从声明推导 | 可作为框架的一个真改进:从成员声明 + budget 推导 tier |
| 🟢 协议漂移 | MCP 已转无状态核心,Skills 仍在演进 | 框架价值在编译器不在格式;target 能力矩阵天然吸收差异 |

## 建议的最小开源切法(顺序即优先级)

1. **先加闸,别先搬。** 给 `domain/` `team/resolver.py` `distribution/` 各加一条 import 白名单闸,
   让"L0 不许 import 业务"变成 CI 事实。**这一步不动任何架构,却把可行性从推断变成实测。**
2. **让 role 成为 context host。** 给 `team` 的角色实现 `ContextProtocol`——
   这是"类 = role"设想里唯一必须新写的东西,也是差异点所在。
3. **抽 L0,英文化,单仓。** 元模型 + 编译器 + selector + 分发,带 `--check` 漂移门与红绿例。
4. **L1 参考实现 + CLI,local 模式先行。** service 模式作为 `serve` 子命令后置。
5. **OC 反向依赖 L0。** 这一步做完才算"OC 基于这套框架"。

## 明确不该做

- ❌ 不要做执行循环 / 编排器(§2.B 红海,且违 glue-only)
- ❌ 不要自定义 skill 或工具协议(§2.A 已定型,做适配不做发明)
- ❌ 不要做语义检索式的渐进披露(§2.E 一堆人在做,且不是这个框架的形状)
- ❌ 不要把继承做深(§3.1)
- ❌ 不要把 `brain-mcp` 整块开源(§3.3)
- ❌ 不要继续向 ontology 对齐(§2.H)

## 参考来源

协议:[MCP 2026-07-28 spec](https://blog.modelcontextprotocol.io/posts/2026-07-28/) ·
[Agent Skills spec](https://github.com/agentskills/agentskills) ·
[SKILL.md 开放标准](https://www.agensi.io/learn/skill-md-specification-open-standard) ·
[AGENTS.md 指南](https://vibecoding.app/blog/agents-md-guide)

可移植声明:[Open Agent Specification (arXiv 2510.04173)](https://arxiv.org/html/2510.04173v3) ·
[openagentspec.dev](https://www.openagentspec.dev/) ·
[Docker cagent](https://www.docker.com/blog/cagent-build-and-distribute-ai-agents-and-workflows/) ·
[Letta Agent File (.af)](https://github.com/letta-ai/agent-file)

分发:[Ruler](https://github.com/intellectronica/ruler)

渐进披露:[skills-mcp](https://github.com/Jignesh-Ponamwar/skills-mcp) ·
[agentskills-mcp](https://github.com/zouyingcao/agentskills-mcp) ·
[mcp-gateway-registry 动态工具发现](https://github.com/agentic-community/mcp-gateway-registry/blob/main/docs/dynamic-tool-discovery.md) ·
[M365 Copilot 动态工具发现](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/plugin-dynamic-tool-discovery)

角色继承:[OpenPersona](https://github.com/acnlabs/OpenPersona) ·
[gitagent](https://github.com/open-gitagent/gitagent) ·
[OxyGent (arXiv 2604.25602)](https://arxiv.org/pdf/2604.25602)

context 编译:[Context Engineering Needs a Compiler](https://mnemoverse.com/docs/research/agents/context-compiler) ·
[The Context Compiler](https://medium.com/@ericbroda/the-context-compiler-delivering-the-right-context-at-the-right-time-at-the-right-token-budget-c8b4e4a93f43) ·
[Context Kubernetes (arXiv 2604.11623)](https://arxiv.org/pdf/2604.11623) ·
[Google ADK context 架构](https://developers.googleblog.com/architecting-efficient-context-aware-multi-agent-framework-for-production/)

框架对照:[LangChain 2026 框架综述](https://www.langchain.com/resources/ai-agent-frameworks) ·
[Langfuse 开源框架对比](https://langfuse.com/blog/2025-03-19-ai-agent-comparison)

ontology:[Semantica](https://themenonlab.blog/blog/semantica-open-source-palantir-alternative-ai-agents) ·
[Palantir 开源替代综述](https://dataworkers.io/resources/palantir-ontology-open-source-alternative/)
