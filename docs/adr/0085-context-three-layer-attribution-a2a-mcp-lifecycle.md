---
id: "0085"
title: "Context 归位三层:A2A 管传 · MCP 管读 · OC 只留「溢出即写下来 + 关单即汇总留长期」;承载注册表退役,context_read 改 MCP Resources"
status: accepted
date: 2026-08-01
deciders: [founder, architect]
tags: [context, a2a, mcp, lifecycle, glue-only, resources, workitem, harvest, labels]
decision: "把 `context/` 从『上下文承载的仓储台账』重定位为『**一个 WorkItem 从开到关的生命周期 + 每一步什么必须写下来**』,其余全部归还给既有协议。①【三层归属】**A2A 管 agent 之间怎么传**(WorkItem=`contextId` · Hermes Card=`Task` · 正式交付物=`Artifact` · 进行中交接=`Message`)· **MCP 管 agent 怎么读**(跨边界的文档/memory/runlog/运行态 = `Resource`)· **OC 只保留两个动词**:溢出即写下来、关单即汇总留长期。**凡 A2A 或 MCP 已有的,一律不自造。**②【contextId = WorkItem id】二者是同一个东西,一个 context 描述的就是一个 WorkItem 内的所有事情;A2A 的 context 边界与 OC 的业务边界天然重合,**不建适配层**。③【文档 = 溢出,不是平行分类】Hermes 卡间交接**自足**(`build_worker_context` 六段 + done-parent handoff 自动注入),但有四条边界:只沿 DAG 边 · 只带 done parent · 有界窗口(近 5 条 role history / 近 30 条评论)· 单 board。**这四条的补集才是必须写下来的地方** —— 文档是上下文在 Hermes 承载能力之外的溢出,而非一套独立的文档治理分类。④【两阶段生命周期】溢出时**默认单期产物、不问永久性**;关单时**一次汇总**,逐条问『这条在 WorkItem 之外还成立、还会被引用吗』,是则留长期(决策→`docs/adr/` · 现状→`docs/design/` · 跨项目事实→memory · 存档无权威→`docs/research/`),否则随单子退役、git 留史。**刻意不做硬门**(ADR 0062:判断权在人;硬门是在逼 agent 替人判断,还会逼出敷衍的 `none`)。⑤【`context_read` 从 MCP Tool 改 MCP Resources】用错原语是『功能得自己造』的根因:tool 化白丢了 `resources/list` 的可发现性、`annotations`(`audience`/`priority`/`lastModified`)、Resource Template、订阅通知与 client 缓存协商;brain-mcp 本就是 MCP server,改原语不需要新组件。⑥【不是所有资源都走 MCP】判准是『**这份资源在不在这只手本地**』:git 解决『复制到本地』,MCP 解决『不该或不能复制到本地』(权限要收窄 · 快变即过期 · 不属于这只手 · 不在任何项目里)。**手正在干活那个项目的知识面与工作文档,直接读文件,跨机也不走 MCP** —— git pull 就有。⑦【承载注册表 `carriers.yaml` 退役】其承重字段被 MCP 原生结构取代:`read_scheme` → custom URI scheme(规范明确允许,故 `repo://` 等**不是自造**)· `direction` 里『给谁』那半 → `annotations.audience` · 文种定位 → Resource Template(`uriTemplate`)· 新鲜度 → `annotations.lastModified` · 重要性提示 → `annotations.priority`(且排序权在接收方,比自造方案更贴 0062);零消费的 `substrate`/`lifecycle`/`owner_model` 直接删除。**部分取代 ADR 0080 ②与⑧,其余六条保留。**⑧【文种降为 label】复用 `workitem/core/labels.yaml` 已被消费的 dimension 机制(`closed`+`values`+`max_items`),9 文种降为一个 closed dimension;`owner` 从文种上拿掉(方向是反的 —— 溢出由某个 role 在某一步产生,**谁溢出谁写**),`divisions`/`external` 删除。**records 的规则零改动,只改分类的表达形式。**⑨【激活三条已有骨架】`harvest`(必填但只查存在不查值)成为关单汇总的载体并给闭集词表 · `report_kind`(全仓零消费)加 enum,否则『验收结论』与 qa/review/handoff 机器分不开 · `genres.yaml` 的 `dir`(零读者,且三个工作面文种**全部错一级** —— 声明 `docs/work/<unit>`、实际写 `<unit>/context/`)修正并成为 uriTemplate 的一半。"
why: "第一性:OC 定义自己为『超级个体的上下文操作系统』,但 ADR 0080 立起来的 `context/` 回答的是『上下文住哪』—— 一张仓储台账。审计发现它的分类学血统是 spec-kit / BMAD / MADR(`context/reference/sources.yaml` 两源 `mined_for` 全为 `genre-template`),即**文档标准本体论**:23 条分类轴中 12 条真被代码分支消费,但**全部服务于文档治理,没有一条服务于『把上下文交给下一个接收者』**。模块名说的是 A,里面装的是 B。第二,边界从未划清,导致重复建设:实证核实 Hermes 的 `build_worker_context`(六段 + `handoff_summary` 经 `task_runs` 自动注入子卡)在**卡内是自足的**,且 Hermes 明文这是刻意设计(『Each child task body is what a fresh worker will read with no other context』);先前设想的『给手造上下文编译器』是在重造已有轮子。真正的缺口只在 Hermes 那四条边界之外 —— 跨 engine / 跨机 / 跨很长时间。第三,查证 A2A 规范后确认『把长期知识合并进 `Artifact`』**不可行,且是规范的明写非目标**:指导原则 Opaque Execution 要求协作『without needing to share their internal thoughts, plans, or tool implementations』,目标明写『without needing access to each other's internal state, **memory**, or tools』;`contextId` 规范**允许**被清理(『implement context expiration or cleanup policies』);Artifact **无独立身份**(11 个 operation 中零个 artifact-scoped、无 fetch、无版本,`ListTasks` 默认 `includeArtifacts: false`);Message 明确『MUST NOT be considered a reliable delivery mechanism for critical information』。把长期知识挂在一个规范允许被清理且无法独立寻址的对象上,是误用不是复用。第四,官方分工给出了正确落点:『A2A is about agents **partnering** on tasks, while MCP is more about agents **using** capabilities』,推荐组合是嵌套的(『primarily use A2A to communicate with other agents... Each individual agent internally uses MCP to interact with its specific tools and **resources**』)。于是长期可寻址的知识属于 MCP Resource,而 MCP Resource 恰好原生具备此前打算自造的每一个轴 —— 这条发现直接作废了一整版自造设计。第五,`context_read` 被实现为 MCP **Tool** 而非 **Resources**,是『不是缺功能,是用错原语,所以功能得自己造』的根因:凡 Resources 白送的(可发现性、三个 annotations、Template、订阅、缓存)在 tool 形态下都得手写,于是每一次手写都长出一条自造词汇。第六,两阶段生命周期解决的是真实心智负担:若溢出当时就要判永久性,每写一份文档都要先想『这该不该进 ADR』;拆成『写时默认单期 + 关单一次汇总』后,判永久性变成关单时的**一次**统一动作。这也解释了 `docs/work/` 为何空且是设计稳态(git 确认两个单元 2026-07-04 同日建同日退,commit 写明『退役(integrated→删除,历史在 git)』)—— 它本来就该空,那不是没人用,是生命周期跑完了一整圈。"
design_refs: ["context"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0080", "0081", "0061", "0069", "0062", "0078"]
related_to: ["0022", "0023", "0026", "0027", "0028", "0049", "0057", "0065", "0079", "0084"]
kanban: ""
---

# 0085. Context 归位三层(A2A 传 · MCP 读 · OC 生命周期)

> **一句话(Y-statement)**:在「OC 自我定义为上下文操作系统、而 `context/` 实际是一张文档治理台账」的背景下,
> 面对「长程任务跨 engine / 跨机 / 跨很长时间时上下文丢失」,我们决定
> **把传交给 A2A、把读交给 MCP,OC 只保留 context 生命周期与「溢出即写下来 + 关单即汇总留长期」**,
> 放弃「自建承载注册表 / 自建接收者与预算轴 / 给手另造一台上下文编译器」,
> 以达成「零自造协议、模块小到能一眼看懂、且真正覆盖 Hermes 管不到的那四条边界」,
> 接受「MCP Resources 改造会换掉一套授权模型」与「跨机读要经 agentgateway」这两项代价。

## 为什么 / 取舍

### 三个被实证推翻的前提

| 原以为 | 实测 | 出处 |
|---|---|---|
| 手缺一台上下文编译器 | **卡内 Hermes 自足**。`build_worker_context` 六段 + done-parent `handoff_summary` 自动注入 | `docs/hermes-orchestration-mechanics.md` §3 |
| 知识面可以合并进 A2A `Artifact` | **不行,且是明写非目标**。Artifact 无独立身份,`contextId` 允许被清理 | A2A spec §4.1.1 / §4.1.4 / 操作清单 |
| 分类学没人用 | **12/23 条真被消费** —— 但全部消费在文档治理上,零条服务于交接 | `validate-adr.py:440-441` · `validate_roster.py:311-320` 等 |

### 考虑过的选项

| 选项 | 为什么不选 |
|---|---|
| **A. 保留 `carriers.yaml`,只补接收者/预算轴** | 自造协议。MCP `annotations` 的 `audience`/`priority`/`lastModified` 全部已有,自造 = 与生态分叉 |
| **B. 把知识面塞进 A2A `Artifact`** | 规范不支持(见上表)。挂在允许被清理、无法独立寻址的对象上 |
| **C. 沿用 `docs/handoff/` 作交接协议蓝本** | 它是 CC↔Codex 特定跨机线的**运维约定**,且四段真相里有两段住 Hermes 运行态、人手写必过期。**最多是一个 devops skill** |
| **D. 关单做成硬门(填不出 `harvest` 去向不让 accept)** | 违 ADR 0062(判断权在人)。硬门是在逼 agent 替人判断,且必然逼出敷衍的 `none` |
| **E. 让所有资源都走 MCP** | 过度。手正在干活那个项目的文档,git 已经送到本地,MCP 是多余的一跳 |

### 与 ADR 0080 的关系(部分取代,不整篇作废)

沿用 0080 自己对 0049 用过的逐条处置表范式;0080 的 `status` 保持 `accepted`。

| 0080 决策 | 处置 |
|---|---|
| ① 定位 = 横切面不是第六域;不新增 Cockpit 频道 | ✅ **保留,仍是硬边界** |
| ② `carriers.yaml` = 出生控制 + `context_read` scheme 真相源 | ⚠️ **取代** —— 改由 MCP custom URI scheme + Resource Template 承担 |
| ③ records 收编不推翻,规则零改动 | ✅ **保留** —— 本 ADR 只改分类的表达形式(→label),不改任何规则 |
| ④ 目录形状照抄五域 | ✅ 保留(`core/` · `materialize/` · `context-ops/` · `api.py` 形状不变) |
| ⑤ 三层分离照 ADR 0069 | ✅ 保留 |
| ⑥ 部分取代 0049 D2/D7,「装 vs 跑」边界保留 | ✅ 保留 |
| ⑦ 已装项目零破坏,runtime 路径不改名 | ✅ **保留,仍是硬边界** |
| ⑧ 消费侧三处跟进(含 `.gen/context-protocol.v1.json` 供 Cockpit 消费) | ⚠️ **部分取代** —— 该契约**至今零消费方**(oc-cockpit 无此文件、无 import);改由 `resources/list` 天然可发现 |

## 后果

**好**

- OC 自己要维护的协议**缩到两个动词**,其余靠既有生态;新人读 `context/` 不再需要理解 23 条轴。
- `annotations.priority` 把「重要性提示」的**排序权交给接收方**,比任何自造方案都更贴 ADR 0062 的立场。
- `resources/list` 让「有哪些上下文可读」第一次**可发现**,不再靠 agent 猜 ref。
- 溢出/收单两阶段卸掉「每写一份文档都要判永久性」的心智负担。

**坏 / 代价**

- **MCP Resources 改造换掉一套授权模型**:Resources 的授权与 tool allowlist 不是一回事,`gate/persona.py` 的门要重新对。这是本次唯一有真实运行时风险的改动,**必须单独一期、不与其他改动混提交**,并逐条回归 ADR 0078 的 fail-closed 三情形。
- **跨机读经 agentgateway,它因此进关键路径**(ADR 0060 已在数据面,但此前不承担上下文读)。
- `context/.gen/context-protocol.v1.json` 若在 oc-cockpit 侧仍无消费方,应**删除而非保留** —— 不留自称有下游的死件。
- 文种降 label 会动到 `team/materialize/model/validate_roster.py:311-320`「owner 必须绑 `write-*` skill」的跨注册表检查;**保留其精神**(角色要有对应写作能力),改为按 role 而非按文种绑。

**后续动作**

- 改了的设计章节(= `design_refs`):[`docs/design/2-interfaces/context.md`](../design/context-plane.md) —— 本 ADR 同 PR 重写,canon 值 `context` 不变。
- 实施计划见 [`docs/briefs/context-lifecycle-spec-and-plan.md`](../briefs/context-lifecycle-spec-and-plan.md)(P0–P4)。
- **待补证**:所查 A2A spec 页在 §4.1.7(Artifact 字段表)· §4.4(AgentCard)· §4.6(Extensions)· 附录 B 处截断。
  「Artifact 装不下知识面」的结论依据的是**独立证据**(11 个 operation 中零个 artifact-scoped),不依赖那几节;
  但 §4.1.7 应在 P2 开工前补齐核对一次。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/`;本文过期会被加历史 banner。
