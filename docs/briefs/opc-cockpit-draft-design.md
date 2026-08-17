# OC Cockpit — 收件箱/运行/记录/地图 · WorkItem 业务视图 · Card 按需下钻

> **状态:设计草案,未落地。** 本文描述的是**提议中的**形态,不是系统现状。
> 系统现状见 [`docs/design/`](../design/README.md);本文落地后其终态描述并入对应枝干章节,本文即废。

---

> **ADR 0112 current 边界:**运行页业务对象是 WorkItem。Cockpit 展示 WorkItem、
> Context/Artifact、root graph 压缩摘要,并按需读 Backlog Card 正文/评论与 `oc.db` Run 投影;
> Cockpit 不持第二份 Task 真相。Hermes WebUI 不再是 OC DAG/Run authority。
>
> ⚠️ **本章已降为 [`concept-hierarchy.md`](concept-hierarchy.md) 的附属(2026-07-27,ADR 0076)。**
> 概念层级(分几层、每层装什么、按什么划分)以那一篇为准;**本章只管座舱这个 UI 面怎么渲染它**。
> 本章经历过多轮产品重组,以下以 **§4 当前结构**为准;旧段落保留的历史理由不可反推当前 IA:
> 1. 顶层已从五频道改为**收件箱 / 运行 / 记录 / 地图**;目标/项目/团队/基建退入地图索引。
> 2. **「目标」内部是两个海拔**:领域(永不结束,持 `budget`/`standard`)+ 目标(有终点,持
>    `horizon`/`success`)。ADR 0076。
> 3. **运行页对象是 WorkItem**;Backlog Card/DAG + `oc.db` Run 是其本地执行细节。
> 4. §7 的**一等对象仍然有效,且已升为一等公民** —— 声明位置从项目上提到
>    `goal/core/areas.yaml` 的 `objects`(ADR 0076 裁决 C)。§7 那句"代码里要先有这些名字,
>    否则前端会退化成系统监控面板"**被验证是对的**,详见 concept-hierarchy §1.2。
> 5. §6.2/§6.3 的 git bus 拓扑已被 ADR 0072 的 tailnet 隧道取代;当前数据面见
>    [`cross-domain-data-plane.md`](cross-domain-data-plane.md)。

> 交接版认知:本文钉住 v1.0.0 之后的新阶段方向,供后续 agent 接手实现。它不是业务 PRD,
> 也不是新一套编排器,而是把现有 OC 能力提升成 **founder 在有限带宽下感知底层、并对底层做事** 的一个操作面。

## 0. 顶层镜头:冰山与带宽(第一约束)

OPC 的底层是一座**无界增长**的冰山:工具、agent、笔记、信息流、记忆、看板卡、实验、成本、skill
—— glue-only 意味着任何开源能力都能被吸收进来,所以底层**永远在长**。而水线是**创始人的有限带宽**。

Cockpit = 这座冰山**露出水面的那一角(tip)**。它的使命不是"把底层全展示出来"(那会淹死创始人),
而是:

> **在一个尺寸恒定 = 创始人带宽的 tip 上,感知(sense)无界底层、并控制(control/act)无界底层。**

由此推出一切:

- **带宽是第一约束,不是第八块**。任何模块若不能回答"要不要判断 / 要不要行动 / 去哪处理",
  默认折叠到证据层或引用。它是**设计原则(约束每个模块怎么设计),不是运行时机制**——不存在中央
  "冒头算法",每个模块在设计时自行遵守 exception-first 保持精简;冰山越大、上层越要克制,人的单点
  才不成瓶颈。故带宽第一**只约束设计、不落地成代码**(定稿裁决 B,见 ADR-0062)。
- **tip 有且只有两种权力**:感知向下(底层把需要注意的**推上来**)+ 控制向下(tip 的每个动作
  **路由进底层真控制面**)。tip 是遥控器,不是数据库,更不是第三个真相源。
- **tip 尺寸随场景呼吸**:坐在桌前工作 = 带宽宽、大屏 → tip 铺开、一眼看很多;口袋里瞥一眼 =
  带宽窄、小屏 → tip 收成几样。同一座冰山,PC 与手机是 tip 的**两个密度预算**,不是一个面的缩放
  (见 §4)。

## 1. 两条梯度:稳定性 + 复用

**稳定性梯度**——越往上层语义越稳定,越往下层实现越可替换:

- L5/L4 定义公司/生活如何运转(聚焦、机会、下注、实验、交付、学习、成本……)—— 长期稳定的操作语义。
- L3 定义控制协议:对象、状态机、晋级门、账本、权限、路由 —— 上下游契约,相对稳定。
- L2/L1 是能力与 runtime(Hermes、brain-mcp、Claude Code、Codex、MCP、workflow、router、Dify、
  Lark、SilverBullet……)—— 可随技术发展替换、优化、下线。
- 下游技术变化**不能反向污染**上层语义:未来换执行器、换 workflow 引擎、换笔记后端,Cockpit 仍展示
  同一组上层对象和操作循环。

**复用梯度**——越往下层越不能自建、越要复用;但**所有层都坚持复用**:

- **tip(sense/act 面 + 对象语言 + 导航 bot)是唯一合法自建的薄层**——因为它贴着"这个创始人"的带宽,
  借不来。但它**很薄**:只拥有对象语言、投影、路由;笔记复用 SilverBullet、卡复用 Hermes、信息复用
  现成管道、agent 复用 CC/Codex,一样都不造。
- **tip 以下全部最大限度复用**。这解掉 glue-only 的张力:Cockpit 是薄 glue,是冰山露头那一小块,
  下面全是借来的。

代码上的约束:

```text
opc/domain/*        稳定:OPC 一等对象与状态语义(可插拔域各自声明)
opc/projections/*   稳定:tip read model 契约(PC/手机共用一份)
opc/api/*           中等稳定:给前端与 bot 的 route/read 接口
opc/adapters/*      可替换:读 Hermes / idea-factory / usage / notebook / health 的适配器
opc/web/*           可替换:PC 工作台 + 手机面的具体前端
runtime / infra     最可替换:底层服务、模型、容器、MCP、执行手
```

后续 agent 实现时**优先保护上层命名和 read model**,不要把底层系统的偶然字段直接暴露成 Cockpit 核心概念。

## 2. 四条同级原则

1. **压缩优先于完整**。tip 的使命是保护 founder 决策带宽,不是展示全部。第一屏 exception-first、
   decision-first,不做全量监控墙。
2. **对象优先于工具**。前端、API、bot 暴露的是 `Opportunity / Bet / Experiment / Decision / WorkItem /
   Outcome / Learning / CostEvent`(及未来各域对象),不是 `kanban row / cron log / MCP response /
   router record`。工具字段只能在 adapter 层被翻译成 OPC 对象;否则换底层就得重写上层。
3. **引用优先于聚合**。底层工具和流程会继续膨胀,Cockpit **不把它们的功能搬进同一面板**。它提供稳定
   引用、状态摘要和操作指引:去哪看证据、去哪判断、去哪执行、动作前注意什么。底层系统保留自己的专业
   交互面,Cockpit 只负责把 founder 路由到正确位置。这正是"tip 能控制底层却不变成底层"。
4. **目的性优先于陪伴**。tip 的存在理由是**高效把事办了**,不是做关系型陪伴。不做人格化的主动相伴
   (那会反噬带宽);唯一的对话形态是**功能性导航 bot**(§3.4),人格皮可有可无、保持最轻。

## 3. tip 的三官能 + 一个 bot

对应"资源视图 / 架构抽象 / 动作"三件事,tip 恰好三个官能,外加一个横跨它们的对话前门:

```text
感知 Sense      资源视图:底层把"需要你现在注意的"推上来,exception-first,按场景定密度
抽象 Abstract   架构抽象:稳定对象语言,是感知↔动作的协议,底层狂换而 tip 不重写(脊柱)
动作 Act        动作:目的性做事,每个操作 = 路由进底层真控制面,从不直写                ← 主轴
—— 横跨三者 ——
问/导航 Ask     Bot:对话式系统问答 + 导航到正确页面(非陪伴)
```

抽象是脊柱:底层向上吐**对象**(感知),tip 向下发**对象上的动作**(控制),工具字段只在 adapter 边缘翻译。

### 3.4 Bot = 系统问答 + 导航(不是陪伴)

必须有一个对话 bot,但它的职责是**功能性的领航员/门房**,不是关系型陪伴:

- **问系统**:"这是什么 / X 怎么运作 / Y 现在什么状态 / 我该去哪弄" → 它读**bus 上的快照**
  (`brain/latest.json`,见 §6.3)答你。它**不直接调** `recall_board / recall_memory / doctor`——
  那些都在私域、公网够不着;快照里已带它们的产出。
- **导航**:回一个**直达引用**(webui 某页 / SilverBullet / repo / 一条 `/work` 指令),把你送到那一个页面/动作。
- **底座 = 快照数据 + 公网就近调用的 LLM**。**不复用 Hermes 创始人 persona(:8932)、不回连私域**——
  Hermes 在私域,复用它必然要求公网连进私域,直撞 §6.2 的安全铁律(定稿裁决,见 **ADR-0063**)。
  bot 因此没有"人格皮",也不需要:§2 原则四本就说 persona 可有可无。
- **两面角色不同**(§4):PC 上是 omnibox 助手(你已能看到很多,它补"这是啥/带我去");
  手机上是**主前门**(屏幕塞不下铺开,靠对话+deep-link 代替)。

> **落点(现在 web 内联,飞书留待以后)**:bot 现阶段就活在 Cockpit 自己的前端里(PC omnibox / 手机对话框)。
> **飞书是以后的选项,专为手机 push**:手机版可能没有主动推送提醒,届时借飞书通道把"待你 YES"推到手机。
> 现在不绑飞书,不新造通知栈。

## 4. 当前信息架构:人的生命周期 + 地图索引

```text
收件箱 Inbox   系统 → 人:现在为什么找我
运行 Runs      WorkItem:业务改变是否在推进、哪里异常、下一步去哪
记录 Records   已发生:做成、改变、决定了什么
地图 Map       上下文索引:目标 / 项目 / 团队 / 基础设施
```

“问 / 定 / 派 / 控 / 记”是跨页面 Intent Rail 的动作,不是 tab。`⌘P` 只做确定性导航,
`⌘K` 聚焦 Intent Rail。

### 4.1 运行 = WorkItem 人分辨率,不是第二块看板

每行只回答:

```text
WorkItem 目标 · 业务状态 · root graph 摘要 · 异常/持球者 · 下一动作 · Artifact/证据
```

- 默认不显示 card_id/run_id/完整 DAG;
- 经 **§4.3 看板面**按需下钻 root Card 子图；完整 DAG/Run 历史经
  Brain 读 Backlog `work.unit` 与 `work.runtime-db`；
- 代码/终端工作跳 CC/Codex,知识编辑跳 Notebook/Obsidian,领域对象跳 Idea Factory/专业系统;
- Panel 用 `surfaceRef + guide` 指路,不复制专业工作面的编辑能力;
- 跨 Role/Engine/Hand 仍投影同一 WorkItem + Backlog root graph，不制造第二种本地 Task。

### 4.3 看板面(Card 层,ADR 0083)

看板是**人 ↔ 任务**的最底层一环,ADR 0083 起由 Cockpit **原生承接**(切能力,不是反代 webui)。
**它与 §4.1 的运行页并列,不合并**:运行页是 WorkItem 粗粒度业务视图,看板是 Card 层执行细节;
**DAG 不上卷到 WorkItem 层**。

**读 —— 三个投影,三条不同的路:**

| 投影 | 数据源 | 路径 | 约束 |
|---|---|---|---|
| 板 | `board_digest()` | 快照 | metadata,`limit` 控量 |
| 图 | `subgraph(root_id)` | 快照(新增源) | 只出 id/title/assignee/status/depth,**无正文** |
| 卡详情 | `get(task_id)` | **按需端点** | 含 body/comments 正文,**绝不进快照**(metadata-only,ADR 0062) |

**写 —— 受控闭集**:`board.complete` · `board.block` · `board.cancel` ·
`board.unblock` · `board.reassign`，另有待人项答复 `board.respond` → `work_respond`。
自由评论已由 Card 四条边取代，不再是动作；`claim` / `sweep` / `priority` 已退役。

**两条硬约束:**

- **run-id 守卫穿透到 UI**:`complete/block` 原样回传 `expected_run_id`;收到 `stale: true`
  **禁止自动重试**,只能刷新并告知人。吞掉 stale = 废掉 ADR 0010 的并发保护。
- **不引图库**:`subgraph` 自带 `depth` → CSS grid 分层 + SVG 连边;`truncated` 必须显式呈现。

**两个入口共用同一组件**:运行页的列表 ↔ 看板切换;WorkItem 详情页经 `runtime.root_card_ref`
下钻子图(该字段为 `null` 时 **fail-soft**,不报错、不空白页)。

### 4.4 项目工作台(五标签)与中心存储

**项目详情不是一页 section,是一个工作台。** 单页纵向堆叠在"项目卡 = 四个计数 + 两串链接"
的年代成立;一旦每块都有真实深度(意图图、可读的记忆正文、工作项列表、文件树),它们
共用一根滚动条就等于每块都被压成自己的缩略图。标签闭集与落点:

| 标签 | 答什么 | 数据 |
|---|---|---|
| 概览 | 身份、存量、关系 | `ProjectCard` 声明字段 + `boards` 计数 |
| 意图 | 这个项目想逼近什么、哪些前提还没裁决 | `project_intent` 索引 + 正文按需 |
| 记忆 | 这个项目积累了什么 | `memory_refs` + `/api/memory/read` |
| 工作项 | 名下有哪些可验收改变 | `workitems` 过滤,**行可点** → WorkItem 详情 |

活动标签进 URL(`ptab`):"monge-ai 的意图图"是值得收藏与转发的位置。

**Project Intent 此前在座舱里根本不存在**(ADR 0109)。它有协议、manager、Storage Catalog
条目与整套 MCP 工具,而契约链上从头到尾没有一个字段——于是"这个项目要往哪走"恰好是项目页
唯一看不到的东西。该缺口是结构性的,不是没画 UI。补法与 notebook 同构:
**索引进快照、正文按需**(`egress.project_intent_snapshot` 显式剔掉 `body`)。

⚠️ `CockpitSnapshot.intents` 是**公网侧待应用的声明写提案队列**,与 Project Intent 同名不同物,
永不合并。

**工作项那条是修断链**:旧"当前活动"把 WorkItem 渲染成纯文本行,而人接下来想做的一切
(打开它、看板、看为什么阻塞)都在一次点击之外——项目页与任务页是展示同一批对象的两个
不通世界。现在行落到任务频道打开的同一个详情视图:**只有一个 WorkItem 面,没有真的那个和
装饰的那个**。

**属于项目的是记忆,不是 Desk。** 这条边界值得写死,因为初版在项目页建过一个「文件」标签、
锚定到 Desk 的 `projects/<slug>` —— 那是**模型层的错**不只是 UI 的错:

- `desk.files` 的 scope 是 **principal**(`durable/desks/{principal}`),存放**未整理的**与
  **common** 文件,即**不属于任何项目**的东西。这正是它的定位。
- 项目自己的正文是 `project.memory`(tier3 项目长期)与 `work.unit`(tier1 单期 Context/产出),
  scope 是 **project**,归 Memory authority,按项目寻址。
- 那个标签因此凭空发明了一条 project↔Desk 绑定,并指向一个**没有任何代码强制**的 Desk 目录约定。

故项目工作台**四个标签,没有文件页**;Desk 只作为独立的中心存储面存在。

**Central Desk 从"已想明白的东西"那一段独立出来。** 那一段(`LoreKey`)的定义是笔记、记忆、
先验——都是结论;中心存储不是结论,它是字节住的地方,在干活中途打开而不是干完之后查阅。
归错段的后果是它读起来像笔记的附属品而不是存储面。故拆出 `StoreKey`,标签由「文件」改为
「存储」——这一栏每一项点进去都是某种文件,用内容命名区分不了任何东西。

它仍**不进真相域**(`DomainKey`),理由未变:域徽标只回答"有几条需要你",而存储从不承载异常。

Desk 面板**不做分区导航**:`desk.files` 是 `arbitrary-files`,Authority 不强制任何目录约定,
凭空造分区就是断言一个不存在的结构。面包屑 + 搜索 + 排序承担导航。
**回收站没有可浏览版本**:Desk Authority 刻意把 trash 排除在目录投影外且不提供枚举能力,
故只列本次会话中亲手回收的条目(id 来自真实发生过的操作),不伪造一个看起来完整的回收站。

**记忆页按"一份文档"渲染,不是清单。** Memory Authority 的公开 ref 是
`memory://project/<slug>`——**整个项目一个**(`memory/model.py:38` 的 `parse_memory_ref` 拒绝
多段路径),markdown adapter 解析到单个 `memory.md`(`memory/adapters/markdown.py:22`)。
给一份文档配一列选择器,是在暗示一个不存在的选择。

> ⚠️ **已知漂移(先于本轮,未修)**:`storage/core/layout.yaml` 把 `project.memory` 声明成
> `format: markdown-tree`,[`memory-plane.md`](memory-plane.md) §2 也描述按 note 寻址
> (`memory://<project>/<note>`),而**实现是每项目单文件**。声明与实现不一致,应另开一卡裁决
> 往哪边收敛。

### 4.2 四个页面与五个管理域

| 人面 | 管理域投影 |
|---|---|
| 收件箱 | WorkItem/Project/Team/Infra 向上溢出的 exception |
| 运行 | WorkItem + root Card 摘要 |
| 记录 | WorkItem/声明动作的 Artifact/Receipt/Record |
| 地图 | Goal / Project / Team / Infra |

Cockpit 只消费 Brain MCP 已按 principal 编译的 read-model,不自行 join 权限或保存 WorkItem/Card 状态。

## 4A. 历史四频道模型(仅保留设计推导,不代表当前导航)

> 本节解释“消息是投影、项目/团队/基建各答什么”的来源;顶层 tab 与路由已经由上方 §4 取代。

左栏四个**正交频道 tab**,各回答**一个不同的问句**——这是 tip 的顶层组织(定稿见 ADR-0065)。
它们互不为子集,故正交;四个频道**全是投影**,真相只在项目的 git 里。

```text
顶条(横跨四频道·常驻)  焦点:当前主线 / 本周 ≤3 重点 / 不做清单 —— 整个座舱的取景框,不是 tab

  消息      什么需要我现在看?   注意力投影层(浮在下面三者之上)  ← 默认落地页,act-first
  项目      我正在用能力干什么?  一切皆 code、一切皆项目:真相/归属 + 运用发生地
  团队      我用什么本事?        语义/经验型能力(角色·经验·技能)
  基础设施  我能调动什么?        资源/产能型能力的存量清单(机器·账号·脑的各项能力)
```

问句轴 = **注意力 · 运用 · 本事 · 产能**,互不重叠。tab 顺序按注意力频率:消息 → 项目 → 团队 → 基础设施。

### 4A.1 消息 = 注意力投影层(不是第四个数据域)

消息是**浮在项目/团队/基础设施之上**的那一层——每条消息都是**关于**某个项目/团队成员/基础设施的,
携一个 `evidence_ref` 指回它的老家。它**纯投影 + 路由,绝不持真相**(否则立刻变第三真相源,撞 §6):

- 内部异常从三个频道浮上来(卡 blocked 等你裁决、成本异常、探头死了)。
- 外部入站**也不例外**:按"一切皆项目"(§4.2 / §5),市场信号必经某个采集它的 code(飞书接入项目 /
  一个 cron)进来,老家就是那个项目——故消息**无例外地**是纯投影。

原 §4.1 的"决策队列 / 待你 YES"整体归此频道,是它的最高价值区(act-first)。每条守四字段契约:

```text
summary       这件事为什么现在需要 founder 注意
evidence_ref  证据在哪(inspect):项目卡 / idea-factory 报告 / notebook / 日志 / repo 文件
action_ref    真正操作在哪(route):/work / Hermes webui / SilverBullet / Lark / repo / 部署面板
guide         到达后做什么、完成后应回写什么
```

### 4A.2 项目 = 一切皆 code、一切皆项目

**归属公理**:每样会跑的东西(配飞书、一个 cron、idea-factory、个人成长、笔记……)其**源码与定义**
都住在某个**私有 git 项目**里。项目既是**真相/归属层**,也是**运用发生的地方**——
原 §4.1 的"工作流看板"、以及**实例/运行态/token 消耗**都在项目内(见裁决 A)。

- 此频道**吸收**了旧版的"域可插拔"(原 §5):域本体论**不再预先钉死**,注册单位就是项目。
  个人成长是项目、公司项目是项目、笔记是项目——结构可自定义,前期不做成可配置。
- **归属公理只管真相,不管交互**:源码住哪是归属,从哪个视角看、在哪动手是交互。一条飞书告警
  老家在"飞书接入"项目,但你处理它是在**消息**里一键 approve,不必先钻进那个项目。

### 4A.3 团队 = 经验/语义能力

即现有 team(`team/core/*.yaml`):有哪些角色、各自的领域经验与技能。回答"我用什么本事去调动"。
双向编辑(团队/记忆)见 §6.3。

### 4A.4 基础设施 = 资源/产能能力的存量清单

回答"我**能**调动什么":有哪些机器(Windows / 北京部署机 / 大脑主机)、买了哪些账号、
脑具备哪些能力(配 cron 的能力、管理团队的能力……)。它是一张**"我有什么牌"的存量清单**。

- **裁决 A:实例不在这里。** 正在跑的 cron、正在干活的手、token 消耗 = 某项目在**动用**某项能力,
  归**项目**。基础设施只回答"有没有这项能力 / 这台机在不在手上",不回答"现在有几个在跑"。
- **裁决 B:原'系统健康'顺缝劈两半**——实例死活(某 cron 死了/某手卡住)→ **项目**;
  资源存量(这台机在不在 / 账号还有没有额度)→ **基础设施**。

> **一实体三切面**(接缝用 ADR-0055 声明/物化弥合,不算重复):
> 能力(基础设施:脑能配 cron)→ 归属(项目:那段 cron 脚本的 git)→ 运用实例(项目:此刻在跑/死了)。

### 4A.5 频道内的灵活分组(两级结构:固定轴 + 可组合分组)

四频道是**顶层正交固定轴**;但每个频道**内部**再按业务**灵活分组/分域**——这一层是可组合的、
不预先钉死(把旧"域可插拔"的灵活性从顶层挪进了频道内部)。

> ⚠️ **本节的示例已被 ADR 0076 修订**(2026-07-27)。修订的不是"两级心智"这条结构
> ——那条仍成立——而是**次级分组该按什么切**。旧示例全是"按类型分组"(消息按类型、
> 项目按类别、基建按资源类型)。实践下来那是**摆整齐,不是看清楚**:分类再准,
> 每一格仍要点进去才知道里面有没有卡住你的事。
>
> 新纪律:**次级分组按缺口(gap)切,不按来源/类型切。**
>
> | 频道 | 主切分(gap) | 降为次级镜的旧分法 |
> |---|---|---|
> | 消息 | **可行动性**:等我拍板 / 该我知道 / 可忽略(PARA 核心原则) | `group`(决策·早报·工作流·基建·成本) |
> | 目标 | **领域两层**:配额 vs 实际 · 有没有活目标 · 一等对象有没有底座 | —(0076 新建) |
> | 项目 | **按领域归属**(它吃的是哪个域的配额) | category / division / substrate / exposure 四镜头 |
> | 基建 | **哪张牌不在手**:不在手 / 坏了 / 承重却探不到 / 承重却没恢复路径 | 按桶 / 按层 |
>
> 理由是恒定尺寸(§0 第一约束)只有 gap 卡满足:7 个域就是 7 张卡,底层再长也是 7 张;
> 而"按类型分组"的格数随数据增长。
>
> **两道镜头串联时,次级计数必须跟随主镜头** —— 否则选了"等我拍板"后来源 chip 仍显全量数、
> 点下去却是空的。徽标一旦对不上,人就不再信它(已在 e2e 里立断言守住)。

例(**旧示例,留作对照**):

```text
消息      早报 · 工作流消息 · 基础设施异常 · 成本异常 · …        (按消息类型分组)
项目      个人成长(含多个)· 创业实验 · 外部信息收集 · idea-factory · …  (按项目类别分组)
团队      按 division / tier / 能力分组
基础设施  机器 · 账号 · 脑的各项能力 · …                         (按资源类型分组)
```

- **两级心智**:顶层"这是哪种问句"(固定五频道)/ 次级"这个频道里怎么归拢"(灵活分组)。
- **次级分组不改顶层**:加一个项目类别、加一种消息分组,都不动频道骨架(open-closed 下沉一层)。
- **前期不做成可配置**:分组结构先在代码里写死一套合理的,等真需要再抽成配置(同 §5 的克制)。

### 4A.6 一脊·两密度·一 bot

四频道读**同一份** read-model,PC 与手机只是**密度预算**不同(= 当下可用带宽),不是两条管线:

- **PC**:四频道信息密集铺开;PC 上密度大不违反带宽第一(坐在桌前 = 带宽宽、大屏,tip 就该铺开)。
- **手机**:压缩成〔焦点行 + 消息里的待你 YES 队列 + bot 主前门〕,其余沉在 bot 与 deep-link 后。
- **bot** 横跨四频道(§3.4):PC 上是 omnibox 助手,手机上是主前门。

> 手机面**当前暂缓**(创始人 2026-07-25:PC 侧未定稿前先不做手机),此处只记方向。

## 5. 项目即域(归属公理取代了"域可插拔")

旧版这里是"域可插拔(open-closed,现在只上 Company)":域是注册进来的插件,但"个人成长 / 笔记 /
信息 / 日常怎么分域"迟迟没拍板。**ADR-0065 用一条更强的公理收口了它**:

> **一切皆 code、一切皆项目**——注册单位不是抽象的"域",而是**项目**(一个私有 git 目录)。

于是不必再预先钉死一套本体论:个人成长、公司项目、创业项目、笔记……都是项目,结构可自定义(前期不做成
可配置)。"加一个域"退化为"建一个项目",open-closed 依旧(加项目不改 tip 本体),但**去掉了"域该怎么切"
这个悬案**。原 §7 一等对象仍然有效——它们是**项目内部**可复用的对象语汇,而不再挂在"Company 域"名下。

- **归属唯一(项目),视角多个(四频道)**:同一实体在基础设施(能力)/ 项目(源码+实例)/ 消息(注意力)
  里各有一个投影,靠 ADR-0055 声明/物化区分(见 §4.4)。
- **公理管归属不管交互**(见 §4.2):源码住哪 ≠ 从哪动手。

## 6. 真相源边界 · 无源对象 · 跨域感知(定稿边界宪法)

Cockpit 必须是 projection,不能成为第三个真相源。

```text
Truth sources:
  WorkItem 真相 = principal Storage work.runtime-db
  Card/DAG 真相 = Storage work.unit 内 Backlog markdown
  Lease/Run 真相 = principal Storage work.runtime-db
  团队真相   = team/core/*.yaml
  知识真相   = Notebook repo / Storage project.memory + memory.global
  机会源     = idea-factory top-3 / 后续 opportunity feed
  成本源     = usage telemetry / router / logs
  系统源     = infra/core/ → infra/api.py / doctor / worker logs

Cockpit:
  只读聚合 → 生成 read model → 动作按钮调既有入口(不直写 DB)
```

写动作的规则(控制向下,永远路由):

- `approve / unblock` → 调 Brain Execution 受控写面,不直写 Backlog/DB。
- `deposit learning`  → 调 `learn_deposit`。
- `start work`        → 路由到 `/work` / 对应执行器。
- `create/delegate task` → 调 Brain WorkItem/Execution 用例;手/Provider 由 role 与 worker lane 解析。
- `open source`       → 跳 Hermes webui / SilverBullet / idea-factory / Lark / repo。

### 6.1 无源对象裁决(A):真相源只在底层基建,Cockpit 先留空

§7 一等对象里,底层**暂无真相源**的(机会链 `Opportunity/Bet/Experiment/Outcome` 等):其
system-of-record **只能长在底层基建流程上**(idea-factory 侧机会域 / 未来 `opportunity-store`,见 §8),
**绝不在 Cockpit 落地**。底层没建到,Cockpit 侧**先留空**——对象名先在(§7 "代码里要先有这些名字"),
数据后接;底层流程建全,再逐步把源接上来。于是"Cockpit 不做第三真相源"对**全部**对象无一例外成立:
有源的投影现状,无源的空占位等底层,两条路都不让 tip 自己持真相(定稿裁决 A,见 ADR-0062)。

### 6.2 历史 bus 拓扑(已由 ADR 0072 取代)

> 以下只保留决策史语境,**不是当前部署说明**。当前主路是公网 Panel 经 tailnet 隧道向
> Brain MCP 现取白名单投影,不再用 git bus 快照。

Cockpit 未来部署在**北京机器·公网**,而 Brain MCP 与 Hermes Resident Provider 在**私域**(不公开)。跨这条信任域边界同步感知,
遵循一条安全铁律:

> **门永远从私域往外开、不往里开:私域只出不进,公网只读不控。**

让公网面板连进私域拉数据 = 把大脑的门(记忆/凭证/控制权)开到公网,违反私域纪律与 env 消毒。故数据流
方向**不是选择、是安全逼出的唯一解**——**两次跨域传输都由私域主动发起**(push 出去 / pull 回来),
公网**没有任何连进私域的连接、不持有任何私域凭据**:

```text
  私域(大脑,不公开)            中立总线 bus(git,已在用)         北京公网
                    ──push──▶   brain/    状态快照        ──pull──▶
  Brain:业务投影 · Hermes:外部事件/cron   (metadata-only+时间戳)   Cockpit 面板
  team/core · memories
                    ◀──pull──   cockpit/  你的操作意图     ◀──push──
                                (team/memory 的提案)

  两侧都只是 bus 的【出站客户端】,各写各的目录,谁都不为对方开入站端口。
  私域零入站端口不变;公网写的是 bus,不是大脑。
```

**"公网能写"与"门只从私域往外开"不冲突**:公网写的是**中立地面**,不是大脑。私域仍是唯一发起
跨域传输的一方(它 push 状态、也 pull 意图),零入站端口这条不变。这是 ADR-0063 对本节
原"公网只读"表述的修正——**安全内核未变,只是把 bus 认作中立第三方而非私域的延伸**。

- **总线复用现成的 git**:两侧都只**出站**、**都不开入站端口**;git 的 commit 时间**天然就是数据新鲜度**
  (liveness 免费自带,防 `gateway_scrape` 式死件)。
- **数据按刷新方式分两类**(往总线写的两种方式):**手动数据**(焦点/不做清单)= 人工 commit;
  **live 数据**(hermes cron 执行/看板状态)= 私域 cron 定时 dump+push。**写侧两种、读侧永远一份快照**;
  面板每条标清"**什么时候的 · 谁刷的**"。
- **安全边界**:快照是 **metadata-only**(状态/时间/计数),**绝不含大脑记忆与凭证内容**——同 env 消毒、
  usage "不记内容" 一条线。
- **诚实边界**:git 总线适合**分钟级准实时**(cron 状态/看板快照够用);**秒级实时**(正在跑的进度)是
  另一问题、初期不做。git 只是"复用现成"的推荐,要定稿的是**原则**(私域发起 / metadata-only /
  一份快照),**落点可换**(DMZ 只读存储亦可)。定稿裁决 C,见 ADR-0062。

### 6.3 历史 bus 协议(已退役)

**该历史 bus 方案中双向写的范围只限两样**:**team**(`team/core/*.yaml`)与 **memory**(现为 Storage `project.memory` / `memory.global`)。
这两样是创始人最常需要就地修改的,只读会让 tip 退化成监控墙(违背 §2 原则"动作是主轴")。
其余对象(看板/成本/健康/机会)**仍是只读投影 + 路由指引**——它们各有专业控制面,跳过去即可,
扩大双向范围只增攻击面。

**公网写的是意图,不是真相**:

```text
公网面板改 memory/team  ──▶  写 cockpit/pending.json(提案)
                               ▼  私域下一次 pull(分钟级)
                        私域校验(字段白名单)──▶ 经既有控制面应用
                                                (learn_deposit / team yaml 既有写入路径)
                               ▼
                        brain/latest.json 里回写 applied_intents:[id]  ──▶ 面板显示"已应用"
```

跨信任域的入站数据天然不可信,故**私域保留最后一道校验**(复用 DMZ 消毒肌肉,同
`idea-factory → DMZ → workflow` 一条线);公网**绝不直投真相源**。对创始人体验无差别
(面板上改了就是改了),差别只在 bus 被污染时脏数据不会直灌大脑。面板必须显示
**"已提交 / 已应用"两态**,因为意图不即时生效。

**历史恒有界(防仓库无声膨胀)**:

- **每方向一个分支**:`brain`(私域写)/ `cockpit`(公网写);`master` 只放契约文档、人工提交。
- **覆盖式单提交**:各方 `commit --amend` + `push --force-with-lease` 自己的分支,历史恒为 1 个 commit,
  仓库大小 **O(1)**。各方只 force-push 自己那条分支、永不碰对方分支,故**无写冲突、无非快进拒绝**。
- **不用定期 squash**:squash 是运维负担且终会被忘掉(同型于 ADR-0059 的 `gateway_scrape` 死件——
  靠人记得的机制会死)。覆盖式让"有界"成为**结构性质**而非纪律。
- **覆盖式为何不丢意图**:靠幂等 + ack —— `cockpit/pending.json` 始终携带**全部未确认意图**,
  私域应用后回写 `applied_intents`,公网下次写时才剔除已确认项。
- **代价**:bus **没有历史**(看不到快照时间序列)。这是刻意的——bus 既不做第三真相源(§6.1)、
  也不做时间序列仓;需要历史的是底层真相源自己的职责。

## 7. 一等对象

Cockpit 围绕业务/生活内核对象展示,不直接摊工具状态。这些是**项目内部可复用的对象语汇**
(§5:"域"已被"项目"取代,故不再挂在"Company 域"名下)。当前候选:

```text
Signal        外部或内部信号
Idea          未验证想法
Opportunity   结构化机会
Bet           决定下注的方向
Experiment    最低成本验证动作
Initiative    已进入正式推进的主线
Task          A2A 有状态工作单元(系统层,跨项目/Agent/后台统一)
WorkItem      领域内容对象;可绑定一个 root Backlog Card,不等于 Card/DAG
Decision      决策记录
Outcome       结果和证据
Learning      沉淀结论 / skill / memory
CostEvent     token / 时间 / 注意力成本
FocusState    当前主线和不做清单
```

不同类型的项目会各带一小组一等对象(如成长类项目:`Goal / Habit / Reflection / Skill`;
笔记类项目:`Note / Source / Digest`;日常类项目:`Event / Task / Reminder`),由项目自己声明。
这些对象第一阶段可不进独立数据库:**有底层真相源的**由 projection 从现有系统派生,
**底层暂无源的**(机会链等)先只保留对象名、数据留空等底层基建接源(裁决见 §6.1)。
但无论哪种,**代码里要先有这些名字**,否则前端会退化成"系统监控面板"。

> ✅ **2026-07-27 落地**(ADR 0076 裁决 C)。上一句是 2026-06 写的预言,而它在
> 2026-07 的四频道重构里**应验过一次** —— 「机会」「学习」两个纯内容块消失、
> 一等对象降级成"项目内部语汇"、从此没在任何 UI 出现,座舱确实变成了系统监控面板。
>
> 修法与本节原本的机制**同型**,只是把"由项目自己声明"上提了一级:
> 一等对象现在声明在 `goal/core/areas.yaml` 的 `objects` 字段上(**领域**带,不是项目带),
> 经 `dumper/whitelist.py::AREA_KEYS` 出境 → `AreaCard.objects` → 目标频道展开后可见。
>
> 上提到领域的理由:同一组名词(`Signal/Idea/Opportunity/Bet/…`)跨多个项目复用,
> 挂项目上就要在每个项目里抄一遍 —— 那是 N 份真相。领域是它们真正的所属层。
>
> 同时新增 `AreaCard.objects_backed`:**列出来 ≠ 已实现**。声明了一等对象却没有
> 任何活项目在做它,是一张 gap 卡(前端标黄提示"只有名字,没有底座")。
> 没有这一格,"先有名字"会退化成"只有名字"。

## 8. idea-factory 的位置

`idea-factory` 是 OPC 的 **Opportunity Factory / 机会雷达**(机会源,本身也是一个项目——§5 一切皆项目),不是普通 MCP 工具。

现有通路 → 顶层更合理的通路:

```text
现:  idea-factory top-3 → DMZ 消毒 → trigger adapter 建 WorkItem root → cto 动态拆卡
应:  idea-factory top-3 → Opportunity Queue → founder / ruthless-vc / pm / researcher triage
                        → Bet or Kill/Park → Cheap Experiment → 通过后再进 cto / delivery
```

当前 `idea_top3_to_workitem.py` 后续应被 `opportunity-triage` 前置或替代。**不要让 CTO 成为机会判断第一站**;
CTO 处理已通过机会门的执行拆解。

## 9. 代码落点建议

**物理落点(定于 ADR-0062 §6.2 信任域):OPC 应用源码在独立 repo `oc-cockpit`,不进 one-creator。**
公网面板与私域脑必须分 repo,否则部署北京公网时会把私域脑整仓(`infra/` / `hermes-home` 引用 / router 模板 /
全部 ADR)拖上公网。下面的 `opc/` 树是 **`oc-cockpit` repo 内部**的包分层(`opc/` = 包根),不是 one-creator
的子目录;系统接入(`oc.enjoyapier.cloud` nginx 站点 / 部署 compose / §6.2 快照总线 glue)按 `notebook` /
`studio.*` 先例归 one-creator `infra/`。

**北京机上不止一个服务(ADR-0064)**:同一台公网机还跑一个 **team 资源服务**(把 ADR-0055 的
per-hand bundle 分发端点送到公网,让任意机器的手不必进 tailnet 也能 `oc join/sync`)。
**两个独立服务、代码同仓 `oc-cockpit`**——不合并成一个服务,因为载体(git 快照 vs HTTP bundle)、
受众(创始人一人 vs 其他的手)、内容量级(metadata-only vs bundle 全文)全不同,合并会让消毒边界糊掉;
同仓则是为了不让仓库数量膨胀。详见 `install-architecture.md` §2.1。

先做薄 read model,再做对象状态机;bot 与两个前端面共用同一 api。

```text
opc/
  domain/
    objects.py        # Opportunity / Bet / Experiment / Decision 等类型(可插拔域各自声明)
    transitions.py    # Idea -> Opportunity -> Bet -> Experiment
    gates.py          # human gate / cost gate / evidence gate
    registry.py       # 域注册表(open-closed:加域不改 tip 本体)
  adapters/
    brain_mcp.py      # 看板/卡/队列
    idea_factory.py   # top-3 / opportunity feed
    usage.py          # 成本账
    notebook.py       # 学习/知识
    health.py         # infra/doctor/logs
  projections/
    cockpit.py        # 聚合成 tip read model(PC/手机共用一份)
  api/
    server.py         # /api/cockpit(前端读)+ /api/ask(bot 问答/导航)
  web/
    desktop/          # PC 主工作台(信息密集)
    mobile/           # 手机压缩面(焦点 + YES 队列 + bot)
```

MVP 可以只落 `opc/adapters/*` + `opc/projections/cockpit.py` + `opc/api/server.py`;前端第一版只消费
`/api/cockpit`,不先做复杂写操作。

## 10. MVP 验收

- 打开 PC 工作台,founder 一眼(不滚动)看到:焦点、待 YES 队列、看板状态,并能感知成本/健康。
- 手机面能在小屏上显示焦点 + 待 YES 队列,并能用 bot 问一句系统状态 / 拿到一个直达链接。
- bot 能回答"某某现在什么状态 / 去哪处理",并给出可点的引用。
- 页面显示至少 5 类真实数据:看板、idea-factory、成本/usage、学习、系统健康。
- 每个模块都有来源链接或路由按钮;**不新增任何真相源写路径**;不破坏现有 Hermes webui / brain-mcp / workflow。

## 11. 下一位 agent 的第一步

先做 discovery spike,不要直接写前端:

1. 列出 **PC 工作台**每块 + **手机面**三样各自需要的最小字段。
2. 为每个字段标注 truth source 与读取方式(经 adapter,不直碰底层)。
3. 写 `opc/projections/cockpit.py` 的静态 schema 示例(PC/手机共用一份 read-model)。
4. 定义 `domain/registry.py` 的域注册接口(先只注册 Company)。
5. 再实现 adapters,接一个极简 PC 前端,最后加手机面 + bot 问答 `/api/ask`。

优先级:**状态压缩和路由 > PC 信息密度 > 手机面 > bot 导航 > 视觉完整度 > 复杂写操作**。
