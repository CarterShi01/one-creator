---
doc: design
title: "OPC Cockpit — 带宽有界的感知+动作 tip · 一脊两面(PC/手机)· 域可插拔 · 系统导航 bot"
status: draft
adrs: ["0062", "0063", "0064"]
last_reconciled: "2026-07-25"
---

# OPC Cockpit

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
> **飞书是以后的选项,专为手机 push**:手机版可能没有主动推送提醒,届时借飞书通道把"待你 YES / 硬门"推到手机。
> 现在不绑飞书,不新造通知栈。

## 4. 一脊两面:PC 密集工作台 + 手机压缩面

PC 和手机**分开设计**,不是一个面的两种缩放——因为创始人大部分办公时间在 PC 前,PC 就该信息密集、一眼看很多;
手机才是压缩后的遥控/感知。两个面读**同一份** read-model,只是密度预算不同(= 当下可用带宽)。

```text
              Abstract 脊柱(共用)
    稳定对象语言 + 可插拔域 + adapter + 一份投影 read-model
        ├────────────────┬────────────────┐
    PC 主工作台        手机 遥控/感知      Bot(两面都在)
    信息密集·常驻      压缩几样·随身      PC=omnibox / 手机=主前门
```

### 4.1 PC 主工作台(信息密集,一眼铺开;按"先动作后感知"排)

```text
顶条   Focus            当前主线 / 本周 ≤3 重点 / 不做清单                —— 常驻锚
左主栏  Decision Queue   等你 YES:硬门·下注·成本异常·blocked,每条带动作钮  —— 最高价值,act-first
中栏   Work Pipeline    ready / running / blocked / done 实时看板         —— 感知主体
右栏   Opportunity Radar  idea-factory top-3 / 市场信号 / 新机会候选
       Cost & Bandwidth   今天 token / 时间 / 注意力花在哪
       System Health      brain-mcp / cron / router / DMZ / Lark / notebook 是否健康
       Learning Feed      哪些结论值得沉淀,哪些 skill / 流程变强
侧/顶  Bot omnibox      随时问系统 / 导航到某页                          —— PC 上是助手,不是主角
```

每块守同一契约:

```text
summary       这件事为什么现在需要 founder 注意
evidence_ref  证据在哪(inspect):Hermes 卡 / idea-factory 报告 / notebook / 日志 / repo 文件
action_ref    真正操作在哪(route):/work / Hermes webui / SilverBullet / Lark / repo / 部署面板
guide         到达后做什么、完成后应回写什么
```

PC 上密度大**不违反带宽第一**:坐在桌前工作 = 带宽宽、大屏,tip 就该铺开。带宽有界 ≠ 永远最小,而是"尺寸 = 当下可用带宽"。

### 4.2 手机面(压缩三样,随身)

```text
① 今天焦点        一行:现在最该处理的是什么
② 待你 YES 队列   硬门 / 决策 / 成本异常,每条一个动作钮(approve / unblock / 去处理)
③ Bot 主前门      其余全部不铺开——你问它,它答 + 给你一个直达链接
```

手机装不下仪表盘,恰好逼出正确形态:**Bot 是移动端的带宽压缩器**——不滚动面板,你问"有啥要我处理的",
它列出来 + 按钮。其余(整板、笔记、成本、健康、机会雷达)一律沉在 bot 和 deep-link 后面。

## 5. 域可插拔(open-closed,现在只上 Company)

tip 机器**域中立**,域是**注册进来的插件**,不一开始钉死。现在只上 **Company 域**(= 一人公司的业务操作循环,
即本文 §4.1 那些块);Growth(成长)/ Knowledge(笔记+信息入站)/ Life(日常)等**要时再加**。

- **加一个域的代价** = 声明它的〔一等对象(抽象)+ adapter(感知)+ 动作(控制)+ 冒头规则〕,
  **不改 tip 本体**——这是 OC 惯用的 open-closed("加一只手的代价"套到域上)。冰山底层长,域也跟着长,tip 不变。
- 每个域在 PC 工作台上表现为**几块 tile 或一个 tab**,在手机上表现为**焦点行 / YES 队列里的条目**。
- **别一开始就切死四象限**:创始人对"个人成长 / 笔记 / 信息 / 日常怎么划分"尚未拍板;域注册表让这个决定
  **可以延后、可以增量**,而不是逼现在钉一套本体论。

## 6. 真相源边界 · 无源对象 · 跨域感知(定稿边界宪法)

Cockpit 必须是 projection,不能成为第三个真相源。

```text
Truth sources:
  看板真相   = Hermes / kanban.db
  团队真相   = team/core/*.yaml
  知识真相   = notebook(SilverBullet)/ hermes-home memory
  机会源     = idea-factory top-3 / 后续 opportunity feed
  成本源     = usage telemetry / router / logs
  系统源     = infra/system.yaml / doctor / worker logs

Cockpit:
  只读聚合 → 生成 read model → 动作按钮调既有入口(不直写 DB)
```

写动作的规则(控制向下,永远路由):

- `approve / unblock` → 调 brain-mcp / kanban 既有控制面,不直写 DB。
- `deposit learning`  → 调 `learn_deposit`。
- `start work`        → 路由到 `/work` / 对应执行器。
- `open source`       → 跳 Hermes webui / SilverBullet / idea-factory / Lark / repo。

### 6.1 无源对象裁决(A):真相源只在底层基建,Cockpit 先留空

§7 一等对象里,底层**暂无真相源**的(机会链 `Opportunity/Bet/Experiment/Outcome` 等):其
system-of-record **只能长在底层基建流程上**(idea-factory 侧机会域 / 未来 `opportunity-store`,见 §8),
**绝不在 Cockpit 落地**。底层没建到,Cockpit 侧**先留空**——对象名先在(§7 "代码里要先有这些名字"),
数据后接;底层流程建全,再逐步把源接上来。于是"Cockpit 不做第三真相源"对**全部**对象无一例外成立:
有源的投影现状,无源的空占位等底层,两条路都不让 tip 自己持真相(定稿裁决 A,见 ADR-0062)。

### 6.2 跨信任域感知拓扑(C):门永远从私域往外开

Cockpit 未来部署在**北京机器·公网**,而大脑 Hermes 在**私域**(不公开)。跨这条信任域边界同步感知,
遵循一条安全铁律:

> **门永远从私域往外开、不往里开:私域只出不进,公网只读不控。**

让公网面板连进私域拉数据 = 把大脑的门(记忆/凭证/控制权)开到公网,违反私域纪律与 env 消毒。故数据流
方向**不是选择、是安全逼出的唯一解**——**两次跨域传输都由私域主动发起**(push 出去 / pull 回来),
公网**没有任何连进私域的连接、不持有任何私域凭据**:

```text
  私域(大脑,不公开)            中立总线 bus(git,已在用)         北京公网
                    ──push──▶   brain/    状态快照        ──pull──▶
  Hermes:看板/cron/记忆         (metadata-only+时间戳)              Cockpit 面板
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

### 6.3 bus 协议:双向范围 · 意图流 · 历史有界(ADR-0063)

**双向写的范围只限两样**:**team**(`team/core/*.yaml`)与 **memory**(`hermes-home/memories`)。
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

Cockpit 围绕业务/生活内核对象展示,不直接摊工具状态。**Company 域**当前候选:

```text
Signal        外部或内部信号
Idea          未验证想法
Opportunity   结构化机会
Bet           决定下注的方向
Experiment    最低成本验证动作
Initiative    已进入正式推进的主线
WorkItem      看板卡 / 执行任务
Decision      决策记录
Outcome       结果和证据
Learning      沉淀结论 / skill / memory
CostEvent     token / 时间 / 注意力成本
FocusState    当前主线和不做清单
```

未来各域各带一小组一等对象(如 Growth: `Goal / Habit / Reflection / Skill`;Knowledge:
`Note / Source / Digest`;Life: `Event / Task / Reminder`),由域注册时声明。这些对象第一阶段可不进独立
数据库:**有底层真相源的**由 projection 从现有系统派生,**底层暂无源的**(机会链等)先只保留对象名、
数据留空等底层基建接源(裁决见 §6.1)。但无论哪种,**代码里要先有这些名字**,否则前端会退化成"系统监控面板"。

## 8. idea-factory 的位置

`idea-factory` 是 OPC 的 **Opportunity Factory / 机会雷达**(Company 域的机会源),不是普通 MCP 工具。

现有通路 → 顶层更合理的通路:

```text
现:  idea-factory top-3 → DMZ 消毒 → workflow idea-top3-to-cto → cto 拆卡
应:  idea-factory top-3 → Opportunity Queue → founder / ruthless-vc / pm / researcher triage
                        → Bet or Kill/Park → Cheap Experiment → 通过后再进 cto / delivery
```

`idea-top3-to-cto.yaml` 后续应被 `opportunity-triage` 前置或替代。**不要让 CTO 成为机会判断第一站**;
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