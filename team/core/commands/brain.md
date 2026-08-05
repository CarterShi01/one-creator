---
description: "脑速览 / 上手指引:OC 给这只编码手(CC/Codex…)加了什么 + 怎么用 + 去哪操作(只读·非功能轴·随时查)"
argument-hint: "[equip|team|profiles|flow|learn|memory|adr|notebook|model|persona|tools]"   # 空=增益总览 + 章节清单
# surfaces 退役(flat-artifact-kinds):投哪些手 = resources.yaml hand label + capability-matrix。不进 Hermes(Hermes=脑本身,不需要"理解脑"的手册,见 commands/README §不对称)
---

# /brain — 脑速览 / 上手指引(第 4 轴:理解,非功能)

进入【只读手册】。本命令的读者是**操作这只手的人**(这只手现在是 Claude Code,以后还有 Codex 等通用编码 agent);
作用是用大白话讲清:**OC 给这只手加了什么本事、怎么用、要动手去哪操作** —— 这是用户了解 OC 的橱窗。
**它只解释、给指引,永不做事**(推进事情/处理当前轮到你的项/回流是 `/do` `/next` `/learn` 的事)。

⚠️ 呈现纪律:
- **说人话,不堆行话**。先讲"对你有什么用",再讲机制;能用"打个比方"就用。
- 要展示"当前能调什么"→ **从你已加载的工具面读**,不臆造。
- 内容以**真相源文档 + 活工具面**为准——本命令是它们的薄视图,**别背旧值**(尤其链接/端口,以 `docs/remote-access.md` 为准)。

## 按 `$ARGUMENTS` 选章节(空 = 增益总览)

---

### (空)→ OC 给这只手带来什么(橱窗 / 增益总览)

这是用户认识 OC 的第一眼。**下面是蓝本,不是台词**——领会意图自己写,**技术博客的口吻:清楚、直接、具体,不煽情、不营销腔**。要点别丢、模块和顺序照后面来。

> Claude Code(以后还有 Codex 等)是一只能力很强的通用编码 agent:会规划、写代码、用工具、跑命令。但它是**单 agent、单会话、本地记忆**——会话结束即丢状态,跨项目/跨工具不共享记忆,多步任务的拆解和调度都得你手动来。
> **OC 在它之上加一层常驻的「脑」(Hermes),手通过 MCP 接入。** 脑补上单 agent 缺的那部分:跨会话/跨项目的持久记忆、把目标拆成看板卡并调度、一支按角色分工的团队、多只可替换的执行手。手只管执行、随时可换,记忆和编排留在脑侧。
> 一句话概括架构:**一个脑 — N 只可换的手 — 复利的记忆**。同一只手接入脑后,多出下面这些它单独没有的能力:
>
> | 单独这只手(已经很能干,但…) | 接上 OC 之后 | 细看 → |
> |---|---|---|
> | 通用能力强,但每个任务靠你临场想配什么 | **按当前任务自动推荐 + 一键配 skill/tool** | `/brain equip` |
> | 就它一个通才扛全部 | **一个脑指挥一队专家角色 + 多只可换的手**(CC/Codex/远程) | `/brain team` |
> | 一次盯一个任务,多步编排靠你盯 | **脑把目标拆成卡、排好序、自动派发**,你只管领→干→回 | `/brain flow` |
> | 这次摸出的经验留在本地,换工具/换项目就断 | **一句 `/learn` 沉淀进可移植的脑**,换会话/换机/换手都还在 | `/learn` |
> | 记忆是本地的、不跨项目、不跟人走 | **跨会话、跨项目记得你**,越用越懂你 | `/brain memory` |
> | 决策散在聊天里,回头难追溯 | **决策落 ADR、跟代码同 repo 可追溯** | `/brain adr` |
> | 学到的知识没处长期沉淀 | **跨项目蒸馏的知识库**,随时召回 | `/brain notebook` |
>
> **➕ 还有一条会越来越长的重要线:一级 profile(管 OC 自己的"专职大脑")** —— 除了上面那些干活的角色,OC 还有几顶 **meta 帽子**(roster 里 `division: meta`):**`team-builder`**(管这支团队:加角色 / 谁来干 / 团队体检)、**`oc-revolution`**(自我进化:据外部新理念提 OC 架构升级)。以后这类专职大脑会越来越多。→ `/brain profiles`
>
> **你怎么操作 OC?就 4 个命令——这是你跟脑打交道的全部入口:**
>
> | 命令 | 干啥 |
> |---|---|
> | `/do` | **把一句意图变成一件可推进的事**:系统判断要不要上板、是否建活、怎么拆图、哪些会交还给你 |
> | `/next` | **现在轮到你什么**:先对账,再给出当前该你处理的卡 / 升级 / 验收 |
> | `/learn` | **回流**:把这次学到的沉淀进脑,下次、换台机、甚至换一只手(CC/Codex)都还在 |
> | `/brain` | **理解**(就是本命令):搞懂 OC 怎么回事、去哪操作——**只解释,不做事** |
>
> 前 3 个是"对脑/手做事",`/brain` 是"帮你看懂这套"。
>
> **两条底线(OC 怎么保证不出乱子,你心里有数就行):**
> ① **看板只有脑能改**——你这只手只报"干完了/卡住了",不直接动卡,所以多手并行也乱不了;
> ② **保护靠结构不靠审批**——手拿不到 push 主干 / 钱 / prod 凭证,加上 tests/CI/健康检查这些验证门。
>    (2026-07-28 起**没有风险审批门**了:不会再有"撞门停下等你点头"这回事,别照那个预期干活。)
>
> **想动手操作脑去哪?** → 主操作台 = **webui 看板**(脑的仪表盘:看板 / 记忆 / 团队面板,审批也在这);
> 知识库 = **notebook**(SilverBullet)。确切地址见 `docs/remote-access.md` 或你的浏览器书签(私域 tailnet 访问)。
>
> **想深入哪一面,就敲 `/brain <下面的词>`:**
> - **想用 OC**(7 样本事怎么落地):`equip` 装备 · `team` 团队 · `flow` 看板/一张卡怎么走 · `learn` 回流(命令 `/learn`)· `memory` 记忆 · `adr` 决策怎么记 · `notebook` 知识库
> - **OC 自身有哪些专职大脑**:`profiles` 一级 profile(meta 线——管团队 / 演进系统,会越来越长)
> - **想看懂 OC**(背后怎么运转):`model` 心智模型 · `persona` 你在哪个面/为啥有些能力够不到 · `tools` 你现在能调啥

---

## 第一组:想用 OC(7 样本事怎么落地)

顺序 = 增益从重到轻。每节按固定四行讲:**一句话**(大白话)· **怎么用**(命令)· **去哪操作**(webui/链接,若有)· **想深挖**(真相源)。

### `equip` → 装备:按任务给这只手临时配 skill/tool
- **一句话**:同一只手,不同任务需要的趁手家伙不一样。**装备面 = 按当前任务,给这只手临时配 skill/tool**(用完即弃,不污染身份)。
- **怎么用**:装备不再要求用户背子命令树。需要补角色/能力时,它应当**溶进 `/do` 的同一条流程**里一并摊开,而不是让人先切出去做“装备命令”。
- **关键区分**:**装备 ≠ 编排**。skill/tool 是"1.5 公民"——被治理、有 scope,但**不进看板、不进身份(profile)、不进拆卡推理**(拆卡用的确定 bundle 是 profile)。
- **去哪操作**:装在这只手的原生位(CC 的 `.claude/skills` + `CLAUDE.md`;Codex 对应 `CODEX_HOME/skills` + `AGENTS.md`)。
- **想深挖**:[`docs/briefs/command-surface-v2-do-next-spec-and-plan.md`](../../docs/briefs/command-surface-v2-do-next-spec-and-plan.md) §2 + `docs/capability-projection-plan.md`。

### `team` → 团队:一个脑指挥一队专家 + 多只手
- **一句话**:不再你一个人干。脑有一份 **roster(角色花名册)**——产品/架构/前端/后端/测试/安全… 各司其职;活会被**路由**到对的角色,再落到对的手(CC/Codex/远程)。
- **怎么用**:团队真相仍通过 `team_surface` / `team_roster` / `team_resources` 提供,但它们应该作为 `/do` 背后的判断材料,而不是要求用户先学一组“团队子命令”。
- **去哪操作**:webui **团队面板**(看角色/分工);看板里看每张卡派给了谁。
- **想深挖**:`docs/design/team-roster.md`、`docs/design/team-meta-model.md`。

### `profiles` → 一级 profile:管 OC 自身的专职大脑(meta 线,会越来越长)
- **一句话**:除了被派活的执行角色,OC 还有几顶**专职"帽子"**(roster 里 `division: meta` 的 profile)——它们不干业务活,而是**管 OC 自己**:管这支团队、演进这套系统。你在 webui 切到对应 profile 跟它对话。
- **当前在场(2 个,会长大)**:
  - **`team-builder`** — 团队管理者(队长/HR/军械官)。你说"加个角色 / 这事谁来干 / 团队体检一下",它端到端落到 team-as-code 并部署;是 team-ops 全生命链路的**唯一对话入口**。
  - **`oc-revolution`** — OC 自我进化架构师。持 OC 的 mission/架构/升级手册,据外部新理念判断"该不该融入 OC、怎么融、风险几何",产出 **ADR 草案级**优化决策报告(自己优化自己);每周 cron 自动跑一轮。
- **怎么用**:webui **切 profile** → 跟它对话(team-builder 随时问;oc-revolution 也会自动周跑)。
- **会长大**:这是**一条会越来越长的重要线路**——以后新的 meta 专职大脑都加在这。**判据 = roster `division: meta`;live 列表**用 `team_roster` 或读 `team/core/roster.yaml` 取 `division: meta` 的角色,别背这里的快照。
- **想深挖**:`team/roles/team-builder.md`、`team/roles/oc-revolution.md`、`docs/design/system-model.md`(自进化)。

### `flow` → 看板:一张卡怎么走(你的干活内环)
- **一句话**:你不用自己规划全程——**脑把活拆成卡、排好序、派到你面前**;你的活就是一张卡的生命周期:领→读→干→回。
- **怎么用**:当前命令入口是 **`/next`**:它先对账,再把轮到你的卡压缩给你,确认后继续执行。干不下去时它发
  `work_signal(blocked)` 停下等你 —— 那是**手自陈卡住**,不是撞了什么审批门(风险审批门已于 2026-07-28 拆除)。
- **去哪操作**:座舱看板(看卡流转 / 依赖关系图 / 放行卡住的卡);完整 DAG 与 Run 历史仍在 webui。
- **想深挖**:`docs/inner-outer-loop-contract.md`。

### `learn`(命令 `/learn`)→ 回流:把这次学到的沉淀进脑
- **一句话**:单独这只手这次摸出的经验,关掉就丢、下次重踩;OC 让你**一句 `/learn` 把它沉淀进脑**——下次、换台机、甚至换一只手(CC/Codex)都还在(可移植,不锁死在本地)。
- **怎么用**:直接 **`/learn`**——它会把这次会话里的高价值结论蒸馏成一个 **team_resource_draft**(可能是 skill/命令/role/binding 等),先进入 `/next` 与 cockpit 的候选/晋级队列;你批准后才写进**资源中心(唯一真相源)**。原则=**引用而不吞并**(只上浮会改变未来决策的高价值结论)。
- **去哪操作**:沉淀后用 `/brain memory` / `/brain notebook` 那两面查;webui 记忆面板也能看到。
- **想深挖**:`docs/design/learning-lines.md`、`docs/design/learning-loop.md`。

### `memory` → 记忆:脑跨会话、跨项目都记得你
- **一句话**:单独这只手不认识你;接上脑后,**你是谁、你的偏好、跨项目的约定和教训**都被记着,越用越懂你。分两层——全局层(跟你走)+ 每项目层(随项目);冲突时项目层优先。
- **怎么用**:**存**靠 `/learn`(见上一节);**查**用 `recall_memory`(只读,随便调)。
- **去哪操作**:webui **记忆面板**(看/管全局记忆);全局层文件 `MEMORY.md` / `USER.md` 对你只读。
- **想深挖**:`docs/design/learning-loop.md`、ADR 0005 / 0021。这是**热**记忆;冷知识库见 `/brain notebook`。

### `adr` → 决策怎么记(ADR-as-code)
- **一句话**:重要架构决策不靠口口相传——落成 **ADR 文档**(`docs/adr/NNNN-*.md`),**跟代码同 repo、同 PR、CI 校验**,谁、为什么、什么时候定的都可追溯。
- **怎么用**:平时**现状真相看 `docs/design/`**;**ADR = 按需翻的决策档案**,别拿它当日常推理上下文(ADR 0023 已把它轻量化)。
- **想深挖**:`adr/`(声明 + schema + validator)+ `docs/adr/`(运行)+ ADR 0001(为何用)/ 0023(轻量化)。

### `notebook` → 知识库:跨项目沉淀的知识,随时召回
- **一句话**:记忆(热)是高频小抄;**notebook(冷)是跨项目蒸馏的知识/教训**,独立 repo、容器挂 `/notebook`。学到的东西先 `/learn` 进热记忆,够沉淀了才蒸馏进 notebook。
- **怎么用**:召回 `recall_notebook`(`query=` 搜 · `path=` 读)。
- **去哪操作**:**notebook 编辑器(SilverBullet)** 网页直接读写;地址见 `docs/remote-access.md`(子域名形式,私域访问)。
- **想深挖**:ADR `notebook-moved-to-own-repo`、`docs/notebook-migration.md`。

---

## 第二组:想看懂 OC(背后怎么运转)

### `model` → 一句话心智模型:一个脑 — N 只可换的手 — 薄缝
- **一句话**:**脑** = Hermes(嘴 + 记忆 + 看板唯一写者);**手** = 你(CC,以后 Codex),人触发的执行器;**缝** = brain-mcp(把手伸进脑的薄门)。设计的两个使命=**能力复利**(越用越强)+ **不锁死**(思维资产可移植、执行层随时换手)。
- **为什么手薄、缝薄**:手只执行不编排、缝只做让流程跑通的 glue——这样换掉任何一只手都不伤脑。三层纵切:L1 命令/hook → L2 brain-mcp 意图 → L3 原生 Hermes。
- **想深挖**:`docs/design/interaction-alignment.md` §9、`docs/design/system-model.md`。想知道**某处为什么这么设计**→ 见 `/brain adr`。

### `persona` → 你在哪个面 / 为什么有些能力你够不到
- **一句话**:你能调几个工具,取决于你挂在哪个面——**这是机制,不是纪律**(ADR 0011"手失明")。
- **两个面**:**thin 手(:8930)= 21 个意图**:执行/对账 6 件(`work_next` / `work_context` / `work_signal` / `work_alive` / `work_changes` / `work_report`) + 回流 1 件(`learn_deposit`) + 只读查 3 件(`recall_*`) + 团队只读 3 件(`team_surface` / `team_roster` / `team_resources`,ADR 0041——读团队真相不在执行路径上,不违反失明) + WorkItem intake 3 件(`workitem_create` / `get` / `list`,ADR 0084) + 规划 1 件(`team_commit`,ADR 0089) + 非顺利路径 4 件(`kanban_cancel` / `kanban_comment` / `workitem_accept` / `workitem_abandon`)。**座舱(:8932)** 才多出**议事**(`team_discuss`)、WorkItem 变更与更宽的写看板原语。失明护的是干活路径(窄能力/一卡一作用域/board 钉死/不能随手写),**不是**禁你读团队、也不是禁你在 `/do` 里先拆活;在手上查看板仍只回你本人的卡。
- **怎么理解**:你工具面里**看到几个就是几个**;没出现的能力 = 这个 persona 故意够不到。要清点 → `/brain tools`。
- **想深挖**:`docs/design/interaction-alignment.md` §9 + `docs/design/control-plane.md`。

### `tools` → 你**现在**能调的意图工具(活清单)
- **怎么呈现**:**从你已加载的工具面**逐个列出(name + 一句话),按纵切分组:执行/对账(`work_*`,含 `work_changes`)/ 回流(`learn_deposit`)/ 只读查(`recall_*`)/ 只读团队咨询(`team_surface`/`team_roster`/`team_resources`,手面也有,ADR 0041)/ WorkItem intake(`workitem_create`/`get`/`list`,手面也有,ADR 0084)/ 规划(`team_commit`,手面也有,ADR 0089)/ 非顺利路径(`kanban_cancel`/`kanban_comment`/`workitem_accept`/`workitem_abandon`)/ 若在座舱再有议事(`team_discuss`)、WorkItem 变更与更宽的写看板原语。
- **强调**:这是**活清单**,以工具面为准、不背旧值;少了某个能力先想"是不是 persona 失明"(见 `/brain persona`)。

---

## 规则
- **只读、非功能、给指引**:本命令永不领卡/落卡/回写/写记忆;那是 `/do` `/next` `/learn` 三轴的事。它最多**告诉你去哪操作**(给命令名 / webui 入口 / 真相源链接)。
- **薄视图,不复制**:细节以各节"想深挖"的真相源 + 你的活工具面为准;它们变,本命令自动跟随(尤其**链接/端口看 `docs/remote-access.md`**,别背旧值)。
- **理解轴的唯一命令**:功能轴是 `/do` · `/next` · `/learn`;**"想读懂关于系统的事" → 进本命令的 section,不另开"读"命令**。
