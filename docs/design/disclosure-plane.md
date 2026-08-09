---
doc: design
title: "暴露面 — 能力名录的渐进式披露"
status: draft
summary: "把「上下文该列什么」立成第三样东西(与权限、数据隔离并列);四层披露 + 统一能力名录取代手写白名单;判据从「有没有副作用」换成「有没有地址」,顺带解掉工具+参数的粒度问题;常驻成本从 O(能力数) 降为 O(域数),故 53→数百工具、40→数百角色都不涨常驻;跨手三级降级(CLI 兜底 → resources → 手侧检索器)保证不锁死"
canon: disclosure-plane
adrs: ["0101", "0100", "0091", "0095", "0094", "0085", "0050", "0041", "0038", "0013"]
last_reconciled: "2026-08-08"
---

# 暴露面 —— 能力名录的渐进式披露

> **本章 = 系统某一面的当前状态(单一真相源)。** "为什么这么决定"的历史在 ADR;
> "实际怎么跑"以代码为准。执行步骤见
> [`../briefs/disclosure-plane-spec-and-plan.md`](../briefs/disclosure-plane-spec-and-plan.md)。

> **一句话**:OC 的全部可调用能力(工具 / 角色 / 技能 / 命令 / 数据)合成**一份名录**,
> 常驻只暴露**域**这一层路标;下钻由**阶段编译**与**手侧检索**两条路完成。
> **判据:常驻成本 = O(域数),不是 O(能力数)。**

本章补的是 [`hand-oc-contact-surface.md`](hand-oc-contact-surface.md) §4a 那张表里的空格:

| 问题 | 谁负责 | 状态 |
|---|---|---|
| **权限**(能不能调) | 认证一道门([ADR 0091](../adr/0091-authentication-as-the-only-authorization-boundary.md)) | ✅ |
| **数据隔离**(能碰谁的行) | `brain-mcp/kernel/boundary/scope.py` 行级 fail-closed | ✅ |
| **上下文该列什么**(进不进 context) | ~~无人负责~~ → **本章** | ⬅ |

**列 ≠ 权限。** 不列不等于拒绝——手真要用照样调得到(与 0091 §4 `denied → default` 一致)。
本章只管**默认视野**,零权限语义变更。

### 本章同时拥有 `exposure`(2026-08-08 划清)

「上下文该列什么」这个问题有**两半**,本章都拥有:

| 半边 | 对象 | 落点 |
|---|---|---|
| **能力**怎么列 | 工具 / 角色 / 技能 / 命令 | `.gen/domain-capabilities.v1.json`(经 `kernel/disclosure_catalog.py` 读) |
| **内容**怎么到 LLM 手里 | 文档 / 记忆 / WorkItem 正文 | 各 carrier 的 **`exposure`** 字段 |

`exposure` 四值闭集:`injected`(系统自动进窗口)· `documented`(靠一句说明,agent 自己去读)·
`flowed`(走 OC 流程经工具拿到)· `none`(不进 LLM)。

> ⚠️ **字段声明在 `carriers[]` 里,语义归属在本章。** 这不是双轨:字段**跟着被描述的对象走**
> (同 `medium` —— 它描述存储、语义归 [`storage-plane.md`](storage-plane.md)),
> 为了归属把一条声明拆到两个文件才是双轨。
>
> [`context-layers.md`](context-layers.md) 管的是**工作过程中产生的东西怎么积累、精简、上浮**;
> 「怎么到 LLM 手里」与它正交,由本章拥有。

**唯一检真实机制的那道闸也归本章**:`exposure: documented` 的每个 `dir`,必须真的在
`CLAUDE.md` 里被提到 —— documented 这一档的全部机制就是「一句说明让 agent 知道它存在与在哪」,
说明不在入口里,这一档就是空的。实现在 `context/api.py::carrier_rule_errors()` 规则 2
(闸的**实现**跟着声明走,同上一条理由)。上线当天它抓到三条真缺口:
`docs/adr` · `docs/research` · `docs/product` 在 CLAUDE.md 里一个字都没提过。

命名对齐 [`control-plane.md`](control-plane.md):**control-plane 管「能不能调」,disclosure-plane 管「列不列」。**

## 0. 上游:Domain Resource Protocol

本章不拥有“有哪些一级资源、它们有哪些 URI、谁管理、哪些写动作合法”的事实。那些事实属于
[`domain-resource-protocol.md`](domain-resource-protocol.md) 里的 **Domain Manifest**:

```text
Domain Manifest
  → Capability Catalog
  → Disclosure Compiler
  → command / resource / tool / profile / skill 投影
```

因此 Progressive Disclosure 的职责是**编译和裁剪上下文**，不是再写一份资源名录。

**落地实况(2026-08-08)**:这条链已经跑通并入库两份派生物 ——
`.gen/domain-capabilities.v1.json`(能力名录;由 `domain/ops/gen-domain-capabilities.py` 编,
源是 8 份 `domain.yaml` + `team/core/catalog.yaml` + 4 份 command 文档,
带 `source_sha256` 与 5 张索引:`commands_by_name` · `managers_by_profile` ·
`mutations_by_name` · `refs_by_scheme` · `resources_by_uriTemplate`)与
运行期由 `brain-mcp/kernel/disclosure_catalog.py` 读它,提供 `domain_summaries()`(L0)与
`command_bundle()`(L1)。⚠️ 曾另有一份 `.gen/disclosure-plane.v1.json` 把 L0/L1 预编出来,
**已随 ADR 0101 删除** —— 它零生产消费者,而 `disclosure_catalog` 算的是同一件事。
`team/core/commands/README.md` 仍是手写,它是迁移目标不是终态协议。

`explicit-human-confirmation` 也沿同一条链路走:

```text
Domain Manifest mutation.approval
  → Capability Catalog 标出写动作需要确认
  → Disclosure Compiler 在 L1/L3 告诉 command/cockpit 先 `approval_prepare`
  → mutation audit 只记录返回的 approval ref,不记录草案正文
```

披露层只决定“此阶段是否列出 `approval_prepare` 与哪个 mutation tool”。审批事实不属于披露层:
command/cockpit 的 domain mutation approval 落 `records://approval:command:*` 或
`records://approval:cockpit:*`;`agent_run_approve` / `work_respond` 这类运行时待人项继续引用
Gateway/Kanban 原生 pending。两类 approval 的来源不同,不能为了统一 UI 而复制状态。

---

## 1. 问题的真实形状:三个正交问题被当成了一个

混着谈就会拿 A 的解药治 B 的病。

| # | 问题 | 症状 | 随规模怎么恶化 |
|---|---|---|---|
| **A** | **名录体积** | 常驻 token 被名字/schema 吃掉 | 线性,N × 单价 |
| **B** | **选择准确率** | 名录再便宜,选错还是选错 | **非线性**——同能力歧义随 N 快速增长 |
| **C** | **表达粒度** | 门控单位是「工具 **+ 参数**」,扁平清单在语法上表达不了 | 与 N 无关,是**建模缺陷** |

C 的实证:`recall_board` 一个工具里同时有两种面(其 docstring 原文)——
`view='mine'` 手/座舱都可,`view='list'/'boards'/'digest'` 仅座舱;而它是调用量第一
(167 次 / 22.2%)。**一份"哪些工具名进薄面"的清单写不出这句话。**

**A 已基本不是 OC 自己的问题**(§2),**B 和 C 才是** ——
且**只有 OC 能解**:消歧与门控都需要"你现在在干什么",外部检索器没有这个信息。

---

## 2. 业界三代方案,以及谁已经替 OC 做完了

按 glue-only:先查清哪一格已经有人做,再决定自己写什么。

| 代 | 做法 | 代表 | 量化 | 解的是 |
|---|---|---|---|---|
| **① 静态裁剪** | 手写白名单 / 按面分 server | **OC 今天的 `HAND_SURFACE`** | 一次性 | A(且会腐烂) |
| **② 检索** | 名录搬到检索器后,常驻只留一个搜索工具 | Anthropic **Tool Search**(GA)· RAG-MCP · ToolShed · Tool Attention | context −85~95%;Opus 4.5 选择准确率 **79.5% → 88.1%** | A + 部分 B |
| **③ 代码化** | 能力变文件系统 / 类型化 API,agent 写代码调 | Anthropic **Code execution with MCP** · Cloudflare **Code Mode** | 150k → 2k(98.7%);2500 endpoint 1.17M → **~1000 token** | A(极致)+ 中间结果污染 |

另有一条对 OC 特别关键的对照(Scalekit 基准,同一任务):**CLI 1,365 token vs MCP 44,026 token**。

### 2.1 ⚠️ 第 ① 代的活,手很可能已经替 OC 干了 —— 但这条**尚未实测**

Claude Code 官方口径是 MCP 工具**默认 defer**:会话开头只进工具名,schema 要搜索才展开。

**必须同时记下这条推理的裂缝**:可观察到的直接证据是**内置工具**被 defer(只列名字),
而**内置工具与 MCP 工具在 CC 内部很可能是两套机制**。从前者推后者,链子是断的。
CC 是闭源的,OC 侧的代码无法回答这个问题。

于是本章对上一版的判决是**"待判定"而非"作废"**:

> [`hand-oc-contact-surface.md`](hand-oc-contact-surface.md) §5 的 **A2 那一行(MCP 87 工具 2704 字 → 1008 字)状态 = 待判定**。
> 它假设 schema 全量常驻。若该假设不成立,A2 的省幅估算与"手写薄面清单"的做法一并失效。
> **判据由 §7 ① 的副产品观测给出,不再猜。**

> 📌 **这是同一条纪律往前再走一格。** 上一版那条备注写的是「按真实声明算比按目标倒推算重要」
> (估值建立在猜测上);本轮是「**按实测算比按文档算重要**」——官方文档滞后于实现,
> 且 "deferred rather than loaded upfront" 没说 defer 到什么程度。
> **两版犯的是同一类错:拿未验证的前提推导整个方案。**

### 2.2 无论观测结果如何,都剩下这些

| 剩下的 | 为什么手解不了 |
|---|---|
| **名字仍线性增长** | 即使 schema 全 defer,名字还在。数百个**无结构的名字**本身就是噪音 |
| **选择准确率(B)** | 官方明说 >30–50 工具后下降。检索器返回 top-5,它不知道 OC 的域、阶段、卡状态 |
| **同能力歧义** | 40→数百角色天然同质。SkillResolve-Bench:现有检索器在这一档显著退化,消歧要靠**实际执行后果**而非描述相似度 |
| **粒度(C)** | 检索器按工具检,`view` 参数级的面它看不见 |
| **别的手没有** | Codex 至今拒绝 `notifications/tools/list_changed`(openai/codex#10105)。押注单一客户端能力 = 锁死 |

**所以 OC 该写的不是检索机制,是检索器需要而拿不到的东西:结构 + 状态。**

---

## 3. 六条主张

### 主张一 · 换承载物,且判据是「有没有地址」

MCP 自带三种原语,成本天差地别。OC 今天几乎全押在 `tools` 上:

| 原语 | 谁触发 | 常驻成本 | OC 现状 |
|---|---|---|---|
| `tools` | 模型自主 | 名字(+ 展开后 schema) | ~87 个,**几乎全部** |
| `resources` | 模型按 URI 读 | **≈0** | 已有上下文模板 + index,并逐步扩到域资源(`repo://` `work://` `memory://` `runlog://` `artifact://` `team://` `board://` `notebook://` `project://` `area://` `goal://` `context://index`) |
| `prompts` | 用户显式 | 低 | **0 个** |

#### 这不是新发明 —— OC 自己已经走通过一次

`app/context_resources_api.py` 头注释原文:

> 与 `context_read.py`(Tool)的关系:**这是同一件事的正确原语**。Tool 版保留一个过渡期,
> 因为它的签名是 Panel 的契约……Panel 迁完后删 `context_read.py`。

**本主张 = 把这条已经走通的样板推广到其余读路径**,不是另起炉灶。
(与 §4a 的教训一致:先找现成的权威源,别自己造第二份。)

#### ⚠️ 但"零副作用的读 → resource"这个判据是错的

调研实证:这些工具**大多带查询语义**,不是 GET ——
`team_roster(role, capability, division, tier, question, manifest)` 有 6 个可选参数;
`recall_memory(query, scope, list, project, board)` 是搜索。
**MCP resource 只能靠 URI 模板参数化,装不下一个 6 参数查询。**

正确判据:

> **能用一个稳定地址指到的 → resource;需要查询/搜索才能定位的 → tool。**
> 分界不是「有没有副作用」,是「**有没有地址**」。

这与 MCP 规范对 resource 的定位("像 HTTP GET")一致,也与 REST 的资源/查询之分同源。

#### 🎯 顺带解掉问题 C —— 粒度不需要新机制

按新判据切 `recall_board`:

| 面 | 判据 | 去哪 |
|---|---|---|
| `view='mine'` | 有地址(= 派给我的卡) | **resource** `board://{project}/mine` |
| `view='list'/'boards'/'digest'` | 座舱面,多为查询 | 留 tool |

> **scheme = 域名。** 新增的 `team://` `board://` `notebook://` `project://` `area://` `goal://` 与既有的
> `memory://` `work://` `repo://` 同构,不引入 `oc://` 这种跨域总前缀 ——
> 这样 URI 的第一段就是域,**呼应主张二(域是路标)**,且资源面与工具面用同一套轴。

**「工具 + 参数」这个门控单位,换承载物之后自动被表达出来了** ——
手面拿到的是一个 URI,座舱面拿到的是一个 tool,两者在语法上天然分开。
[`hand-oc-contact-surface.md`](hand-oc-contact-surface.md) §4a 标为"待单独设计"的那条,**在这里结清**。

### 主张二 · 域是路标,不是清单

`HAND_SURFACE` 已经腐烂(`kernel/boundary/surface.py::surface_for()` 无条件返回 `FULL_SURFACE`,
frozenset 退化成词汇)。**根因不是没人维护,是它是人手写的第二份清单。**

而 `brain-mcp/kernel/boundary/persona.py` 里那 ~40 个具名常量,**分组轴是混的**:

```
CRON_* / USER_* / NOTEBOOK_*     ← 按域
HAND_* / BOT_* / COCKPIT         ← 按面(ADR 0091 已删掉的概念)
DECLARE / UNDO_* / PLAN_*        ← 按动作类型
```

与 [`brain-mcp-architecture.md`](brain-mcp-architecture.md) §1.2 诊断的是**同一个病**(轴选错),
只是这次病在暴露面上;而那一章已给出正确的轴:**14 个域**。

同时 Anthropic 官方 tool search 最佳实践写着:

> Use consistent namespacing in tool names: prefix by service or resource,
> so one search matches the whole group.

**这两件事是同一件事。**

| | 今天 | 改后 |
|---|---|---|
| 工具名 | `recall_board` `workitem_create` `team_roster` `hand_issue` | `<domain>_<verb>`(14 域前缀) |
| 常驻 | N 个无结构的名字 | **14 行域摘要** |
| 一次检索 | 命中散点 | **命中整组** |

> **可扩展性判据(本章的核心指标)**
> **常驻成本 = O(域数)。加一个工具 → +0;加一个域 → +1 行。**
> 域数受概念表约束、有界;工具数不受约束、无界。**把成本挂在有界的那个量上。**

### 主张三 · 用状态门控,别让模型猜

Dynamic Tool Gating = **语义相似度 ∩ 前置条件**。后半截外部检索器拿不到,而 OC 全有:

| 状态 | 已有权威源 | 能砍掉什么 |
|---|---|---|
| 当前项目 | project-gate / 卡自带项目 | 跨项目的一切 |
| **当前阶段** | `/ask` `/do` `/next` `/result`([ADR 0095](../adr/0095-context-compiler-ask-result-front-and-back-end.md) 的 2×2) | `/next` 不需要 `declare_*`;`/ask` 不需要 `execution_*` |
| 当前卡状态 | `work` 域 manifest | 无活卡 → 不需要 `report_*` `accept_*` |
| 用户身份 | ADR 0091 | 已由权限管,这里只影响**列不列** |

关键在于门控发生在哪:

> **command 不是入口,是 context 的编译单元。**
> `/do` 是一个**已知的阶段** —— 它能精确说出"这一档需要哪 8 个能力",不必让模型去搜。

这把渐进式披露从"模型自己找"升级成"**OC 编译好给它**":更准、更少、可审计。
正是 `CLAUDE.md` 那台**上下文编译器**在名录维度上的落地。

#### 起点已经存在

`team/core/commands/README.md` 那张表**已经**逐条列出了每个 command 用哪些工具
(`/ask` → `team_surface · recall_board · workitem_list`;`/next` → `work_changes · recall_board · work_next …`)。
**它就是 L1 阶段档的雏形** —— 今天写给人看、手工维护;要做的是把它变成机器可读的声明并反向派生这张表。

### 主张四 · 上百个角色不该是装在手上的文件

| | 今天 | 100 角色 | 300 角色 |
|---|---|---|---|
| 物化 CC agent 文件 | 40 × ~12 字 = 480 字 | 1200 字 | **3600 字** + 每次改 roster 都要重物化(CC 不热重载) |

Skills 官方口径 ~80–100 token/skill 常驻、"hundreds is negligible" ——
**100 × 100 = 10k token,这不是 negligible,是把问题推迟。**

**角色应当是 brain 侧的检索目标,不是手侧的物化文件:**

```
/do "把 workitem 的 OCC 冲突修掉"
  → team_resolve_role(intent, project, phase)         ← brain 侧
  → 域结构 + project binding + 执行史消歧 → 1–3 候选 + 完整角色正文
  → 手用 Task 起 subagent,prompt = 返回的正文
常驻成本:0
```

额外红利:同能力歧义要靠**实际执行后果**分开,而**只有 brain 有 `record` 域**
(谁干过这类活、成没成)。**手侧的静态文件做不到这件事。**

保留物化的例外只有一条:需要 CC 原生能力的少数高频角色(`tools:` 白名单是真安全属性,[ADR 0013](../adr/0013-subagent-as-per-card-narrowing-unit-and-daily-operating-path.md))。

⚠️ 与既有判断的关系:[`hand-oc-contact-surface.md`](hand-oc-contact-surface.md) §4 的
「**全装 + 压 description**」在 40 这一档是对的(它保住了 ADR 0050 的零重启),
本主张**不推翻它**,只指出它**只在 ≤N 档成立**,数百时税重新变大。

### 主张五 · CLI 是跨手的最小公分母,也是最便宜的名录

`--help` 本身就是三层披露,且不需要任何模型侧机制:

```
oc --help                → 14 个域(≈30 字常驻就能指到这)
oc work --help           → 该域的动词
oc work open --help      → 参数
```

OC **已经有** `~/.oc/` runner([ADR 0094](../adr/0094-runner-acp-first-kanban-glue.md))。
把 brain-mcp 的能力**同时**暴露成 `oc` CLI:

- **常驻**:一行指针 ≈ 30 字
- **跨手**:任何能跑 shell 的手都能用,不依赖 MCP 客户端能力
- **组合性**:管道 / 循环 / 脚本 = Code Mode 的收益,但**不用自己造沙箱**(手自带 Bash)
- **glue-only**:CLI 与 MCP 共用 `usecases/` 层,零重复实现

**不是替代 MCP。** 判据:

| | 走 MCP | 走 CLI |
|---|---|---|
| 判据 | 每会话高频、固定小集合 | 长尾 / 探索 / 需要组合 |
| 落位 | 工作循环 8–10 个**写**动词 | 其余全部(数百也不涨常驻) |

### 主张六 · 暴露面必须派生,不能手写

[`brain-mcp-architecture.md`](brain-mcp-architecture.md) §7 已写对一半:

> 工具清单从 domains 注册进 `kernel/boundary/surface.py` 与 `persona.py` —— **不手写第二份**

推到底 —— 每个能力在**它自己的域里**声明暴露语义:

```python
# domains/work/work_surface.py
@capability(
    kind    = "tool",                 # tool | resource | prompt | cli-only
    domain  = "work",
    phases  = ["do", "next"],         # 哪些阶段的默认档里出现
    summary = "开一件新活",             # ≤14 字,进阶段档
    gate    = lambda st: st.project,  # 状态前置(不是权限)
)
def work_open(...): ...
```

**新增第五条结构不变量(可机检)**,接在 `brain-mcp-architecture.md` §8 那四条之后:

| # | 规则 | 怎么检 | 违反了意味着 |
|---|---|---|---|
| **5** | 每个能力必须有 `kind` + `domain` + `phases`;且仓内不得存在第二份手写暴露清单 | 静态扫描 + 清单比对 | 名录开始腐烂 —— `HAND_SURFACE` 的复发 |

> 引用同章 §8 的纪律:**纪律必须是断言,不能是注释。**
> `HAND_SURFACE` 正是写成注释的那一类,它漂了。

---

## 4. 统一模型:一份名录,四层披露

上面六条是同一件事 —— OC 需要**一份统一的能力名录**(Capability Catalog),
统一承载 tool / resource / prompt / role / skill,每条带
`id · domain · kind · summary · phases · gate · body`,再按接收者与时机编译成四层:

| 层 | 何时进 context | 内容 | 成本 |
|---|---|---|---|
| **L0 常驻** | 每会话 | 6 个 command 的 description + **14 行域摘要** + 1 行 `oc` CLI 指针 | **O(域数)** |
| **L1 阶段档** | `/xxx` 被调用 | 该 command 声明的能力档(工具子集 + 角色候选 + resource URI),经**语义 ∩ 状态**门控 | O(该阶段能力数) |
| **L2 能力体** | 真要调用 | 完整 schema / 角色正文 / skill 正文 —— 手侧 tool search 展开、brain 返回、或 `--help` | O(实际调用数) |
| **L3 数据体** | 执行中 | resources / CLI 输出 / 卡正文 | 按需,零常驻 |
| **L人** | 随时 | statusline / cockpit | **对 agent 恒 0** |

**能力总数 N 不出现在任何一层的常驻成本里。这就是"可扩展"的确切含义。**

四层与上一版 [`hand-oc-contact-surface.md`](hand-oc-contact-surface.md) §2 的四层是**同一套骨架**,
本章只改了三处:L0 的内容从"6 command + 极简 agent 名录 + 薄 MCP 面"改为"6 command + **域摘要** + CLI 指针"
(agent 名录随主张四消失、薄 MCP 面随主张二消失);L1 从"命令正文"升格为**编译单元**;新增 L3。

---

## 5. 不锁死:三级降级,能力强的手自动升级

| 级 | 手的能力 | OC 走哪条 |
|---|---|---|
| **基线(必须能跑)** | 只有 shell | **`oc` CLI + MCP resources** —— 零机制依赖 |
| **中** | 支持 MCP resources / prompts | command 变 MCP prompt,声明期数据变 resource |
| **高** | 支持 custom tool search(CC) | brain 作为检索器返回 `tool_reference`,复用手侧展开机制 |

**默认走基线。** 上面两级是**加速**,不是前提。

⚠️ **明确不押注 `notifications/tools/list_changed`**:CC 2.1.0+ 支持但按 server name 缓存
(anthropics/claude-code#40025),Codex 拒绝实现(openai/codex#10105)。
"按阶段动态换工具集"这条路当前不可靠;同样效果由「L1 阶段档 + CLI」拿,不依赖协议。

---

## 6. 本章推翻 / 修订了什么(诚实记账)

| 出处 | 原判 | 本章 | 为什么 |
|---|---|---|---|
| `hand-oc-contact-surface.md` §5 **A2** | 2704 → 1008 字,引用 `HAND_SURFACE` 定薄面 | **待判定** | 前提(schema 全量常驻)未经实测。见 §2.1 |
| 同 §4a | `HAND_SURFACE` 是 P6 最好的**起点** | **降为史料** | 轴是混的(域/面/动作三种切法),且"面"这一维已随 ADR 0091 消亡 |
| 同 §4a | `view` 粒度"**待单独设计**" | **已结清** | 换承载物顺带解决,见主张一 |
| 同 §4 | agent **全装 + 压 description** | **只在 ≤N 档成立** | 不推翻;数百时税重新变大,根治是不物化 |
| 同 §9 | 未决①「A1 四段转 skill 的切分边界」 | 已由 P5 落地 | 四个 `oc-*` skill 已在册 |
| 实施计划 **P6** | "MCP 薄面待裁定" | **改题** | 不是"裁哪些工具进薄面",是"给名录立结构 + 换承载物" |

保持不变:ADR 0091(权限)· ADR 0050 两阶段 · ADR 0013 `tools:` 白名单 · ADR 0095 的 2×2 · ADR 0041(只读任何手可读)。

---

## 7. 落地次序

排序理由不是"省多少字",是「**在三种观测下都成立**」与「**晚做返工多大**」。

### 第一梯队 —— 无条件成立,不等任何观测

| # | 做什么 | 为什么在这个位置 |
|---|---|---|
| **①** | **读路径搬 `oc://` resources** | 理由是协议语义(有地址的不该做成 tool),与省多少字无关。三种观测下都要做 |
| **②** | **能力声明 + 第五条不变量** | **越晚做返工越大** —— 后面每步都往名录加东西 |
| **③** | **角色去物化** `team_resolve_role` | 依据是算术,不是观测。40→数百的**唯一**解 |
| **④** | **`oc` CLI** | 不锁死的地基;Codex 侧的 L1 只能落在它上面 |

### ① 顺带交出 §2.1 那个观测

不再造假 MCP server —— ① 本身就是天然对照组:

```
① 前:真实会话,MCP 工具数 N₁,记常驻
① 后:搬走 M 个读工具,N₂ = N₁ − M,记常驻
差值 / M = 每工具常驻单价
```

**真 brain-mcp + 真 CC,比造假 server 干净。** 成本从"专门一轮实验"降到"顺手记两个数"。

### 第二梯队 —— 优先级由 ① 的观测决定

| # | 做什么 | 观测怎么影响它 |
|---|---|---|
| **⑤** | **域命名空间** `<domain>_<verb>` | 单价高 → 省字数的主战场;单价低 → 目标改成**提检索命中率**,做法从"改名"偏向"改描述关键词" |
| **⑥** | **L1 阶段档** | 依赖 ②。价值在准确率(B)不在字数,受观测影响小,可与 ⑤ 并行 |
| **⑦** | **消歧信号**(`record` 执行史回灌排序) | 依赖 ③ |

---

## 8. 关键不变量 / 边界

- **列 ≠ 权限**:本面零权限语义变更;不列的能力仍可调。
- **判据是「有没有地址」**:有稳定地址 → resource;需查询定位 → tool。
- **常驻成本 = O(域数)**,不随能力数增长。
- **暴露面必须派生**,仓内不得有第二份手写暴露清单(第五条结构不变量)。
- **不押注单一手的客户端能力**:基线必须只靠 shell 就能跑通。
- **角色的消歧信号只能来自 `record` 域**(实际执行后果),不靠描述相似度。
- **纪律必须是断言,不能是注释。**

---

## 9. 未决

1. **`phases` 声明归属**:写在能力上(自动跟上、阶段档不可一眼读全)还是写在 command 上(可读、但会变成第二份清单)?**倾向前者 + 派生出 `commands/README.md` 那张表**,让可读性由派生保证。
2. **拆工具会让 N 涨** —— 但在本模型里 N 已不计价,故倾向拆(`board_mine` / `board_list`)。需在 ⑤ 落定后复核。
3. **CLI 与 MCP 的重叠边界**:哪些动词两边都有?重复暴露本身也是噪音。
4. **Codex 侧有没有等价于 command 的选择性暴露机制** —— 沿用上一版未决;若没有,Codex 的 L1 只能落在 CLI 子命令上。
5. **域摘要怎么写才检索得动**:官方建议描述里放"用户会怎么说这件事"的词;OC 的域名是内部词(`context` `work`),需要一层用户词映射。
6. **`context_read` 的 Panel 契约是否已失效**:`oc-cockpit` 已停 publish(d5b3e5f1),若确认无消费者,过渡期可提前结束。

---

## 10. 相邻章节

| 想知道 | 去哪 |
|---|---|
| 上一版四层暴露与 15 条落位(本章修订其 A2/A3/§4a) | [`hand-oc-contact-surface.md`](hand-oc-contact-surface.md) |
| 域分解、工具面派生、九条结构不变量 | [`brain-mcp-architecture.md`](brain-mcp-architecture.md) |
| authority 边界与工具语义(**能不能调**) | [`control-plane.md`](control-plane.md) |
| 执行步骤 | [`../briefs/disclosure-plane-spec-and-plan.md`](../briefs/disclosure-plane-spec-and-plan.md) |

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。*
</content>
