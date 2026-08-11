---
id: "0110"
title: "看板不是采购件:Backlog.md 当 markdown 承载层、oc.db 升格为权威定序、第 2 层按「边」切成一张卡上的四条通信边"
status: proposed
date: 2026-08-11
deciders: [founder]
tags: [kanban, backlog-md, work-lease, context-layers, card-mailbox, authority, glue-only, single-writer]
decision: "把 WorkItem 内的执行与上下文分成三件事各自归位,并**不采购看板**。①【承载层】Backlog.md 作**中立 markdown 承载层**,取代 ADR 0061 的工作面五文种(spec/plan/acceptance/report/tasks)。落点 `<center>/memory/<project>/<unit>/backlog/`,靠 `BACKLOG_CWD` + `--no-git`(实测:`backlog_directory` 只做词法检查,绝对路径与 `..` 一律静默忽略,指不到仓外;symlink 逃逸能用但依赖上游缺口,不采用)。**WorkItem = 一整个 Backlog project**,不是 milestone —— 这样 `work://<project>/<unit>` 仍解析到自足目录,ADR 0096「ref 是身份」保住、存量 106 件零迁移成立、关单退役 = 整个目录 archive。②【接入形态】**读直接解析 markdown、写走 CLI、不接它的 MCP**。判据是**项目数**不是延迟:50 个项目并行时,经 CLI 每项目起一次进程扫全量 **10.8s**,直接解析 **17ms**(实测,差 635 倍);那 200ms 的大头是 97MB Bun 静态二进制的**进程启动**,所以「CLI 慢」不是「换常驻进程」的理由,是「别把读放进进程」的理由。不接 MCP **不是因为它不支持多项目**(README:268 明说 single user-scope server covers every repo),而是它为**编辑器场景**优化(跟随当前活跃 workspace、一次一个),而座舱要并发扫全部,用 re-resolve 做等于每扫一个项目重建一次 ContentStore。写仍复用它全部:ID 分配、依赖校验、状态机、lifecycle 文件移动、`.locks`。③【定序】`oc.db` 的 `work_lease` **从建议性乐观锁升格为权威 claim**,新增 `acquire`/`verify`/`held_by`/`held_map`;**事务实现一行没改**(同一张表、同一段 `BEGIN IMMEDIATE`),变的只是授权语义 —— Hermes 降为平级手之后,原本让位给 bridge 的那半权力回到这里。`run_id` 从此必须写(此前恒 NULL):权威 claim 必须把租约绑到一次具体的 run,否则迟到的 complete 无从拒绝。`verify` **只读不续租** —— 顺手续租会让挂死的手靠反复重试永久占住租约。④【第 2 层按「边」切】WorkItem 内的通信穷举只有四条边:`INHERITED`(上游卡→本卡,派生)· `NOTES`(手→下一只手)· `FINDING`(手→人+下游,append-only)· `ACCEPTANCE`(手→人)。**`spec`/`plan`/`tasks` 三个文种判死**(意图归层外 `ask`、plan 就是 DAG、tasks 就是卡本身),`report` 拆两半(给人那半 = `FINDING`,给项目那半 = `learn_deposit`),`artifact-index` 从 yaml 改进 `oc.db`。四条边里 **`NOTES` 与 `ACCEPTANCE` 完全走上游原生**(`SECTION:NOTES` 连名字都一样、`--append-notes` 就是 append 语义;`AC:BEGIN/END`),只造 `INHERITED` 与 `FINDING` 两个自定义 SECTION。⑤【新机制】上游卡的 `FINDING` 由 Brain **沿 DAG 编译**成下游卡的 `INHERITED`:派生、可重算、按下游裁剪,触发点是下游卡拿到 lease 的同一次调用,不新增往返。编译器**可注入**,缺省是确定性直通不调模型(协调环里放模型 = 不可重放);只吃直接依赖不做传递闭包(多跳未验证前不扩大半径)。⑥【关单 = 分流器】只逐条问 `FINDING`(其余三节确定退役),四选一去 `docs/adr/` / `docs/design/` / `learn_deposit()` / archive。**不做硬门**(ADR 0062 判断权在人):只产清单,硬门会逼出敷衍的 `none`。⑦【拆卡】Hermes 从来没「负责拆卡」;ADR 0089 已把规划与写图切开,终态只保留「手读 `team://surface/{project}` 自己规划 → `team_commit` 落地」。废掉 aux-LLM 老路(`_default_decompose` 直接抛)与 Engine-① guard;assignee 判据源从 **Hermes 三个下划线私有函数**切到 OC 自己的 `team_tools`;拆卡契约挂进 `team://surface` 的 `plan_contract`,**不新开 `plan://` scheme**(新 scheme 要五处同时登记,而这份内容跟着 roster 走本来就顺路)。⑧【词汇不对齐 A2A】卡状态维持 `triage/todo/ready/running/blocked/done/archived/unknown`:`ready` 与 `triage` 在 A2A 里没有对应物(A2A 无 DAG),`unknown` 是 OC 的诚实值,硬对齐会丢信息。对齐点放在**出境边界**(`egress.board_status`),不放内部。⑨【座舱】架构不改只换数据源;`cockpit/contract/board.ts` 新增 `CardLease`(holder + 服务端算好的剩余秒数,**不出 run_id**)—— 这一列只能由 OC 出,Backlog 没有 lease 概念。**不嵌 `backlog browser`**(per-project · 无认证 · 可写 = 绕过 Brain 的写路径)。**`hermes-webui` 不退役**(2026-08-11 更正):不停容器不改镜像,它降为存量 Hermes 板的视图。"
why: "第一,**看板在 OC 里从来不是可采购的部件**。2026-08-11 按四类扫了 15 个开源仓(agent orchestrator / 确定性调度器 / 持久化执行引擎 / 协议实现),结论是没有可嵌的协调件:所有 orchestrator 都要**当主语**(拥有 goal→plan→run→verify→merge 整条流水线),采用任何一个都等于替换 OC 的组织模型 —— 正是选型档 §5.2 杀掉 Routa 的那把尺子。而 OC 要的『看板』= `oc.db` 定序 + cockpit 的 `BOARD_ACTIONS` 闭集 + persona 失明 + `pending.py` 的「座舱能力与执行体无关」,这四样任何外部看板都给不了,OC 却已经全有。第二,**判据从『谁的运行内核最全』换成『谁的边界物最好』**:claim/lease/attempt 是定义清晰、有标准解、可被 agent 按需复现的状态机,恰是 CLAUDE.md 第一性里**被稀释**的那一轴;没被稀释的是『人 30 秒能决策、agent 读完不跑偏』的边界物,而三项都答得上的介质只有 git 里的 markdown。第三,**ADR 0061 切错了轴**:它按文种切,文种来自 spec-kit/BMAD 的文档标准本体论;`context-plane.md` §2.3 自己已经发现推导不闭合(『从溢出推,一个都推不出来』)却只删了字段没换轴。使命句写的是『在人与 agent 协作的**每一道边界**上管理上下文』—— 边界,不是文种。按边穷举后,旧五文种里两条边根本没有承载物(继承、续命),而 `plan` 一条边都不对应。第四,`FINDING → INHERITED` 治的正是 ADR 0061 开篇诊断却没治好的病(『卡间瞬时信息装不下任务的权威状态』);它当年的解法是**另开一个文档目录**,药比病贵,所以从没跑通。真正的解是让那条边有一个结构化、可重算的承载物。该机制已用真实材料做过两轮冷 agent 验证:**冷条件下不退化反而更好**(抓到了人漏掉的两条关键连接),选择规则是『读侧留、写侧丢』且分区正确;但验收判据据此**换掉** —— 从『裁剪率』改成『分区正确性』,因为两轮保留率都稳定在一半左右而保留的全是对的,且同一件 WorkItem 内底座类发现天然影响几乎所有下游卡,『完全无关的下游卡』这种理想反例在真实 DAG 里可能不存在。第五,**Backlog.md 不是 kanban**(原生分类 tasks/drafts/milestones/docs/decisions,MANIFESTO 自称 task manager,核心循环全是『让工作可被审查』没有一个词是调度),它在本方案里的角色是**承载层**;把它当看板选,标题就已经框错了。第六,**它没有任何数据库**(package.json 零 sqlite 依赖、src/ 无一处提到 sqlite、落盘只有 config.yml + .md)—— 这正是选它的理由:自带数据库就跟 Veritas 一个毛病,真相住进别人的私有 schema,上游一停更你失去唯一的读取器;它没有,所以它停更你只失去一个 CLI。第七,**`.locks/` 不是定序点**:它按 task 粒度用 proper-lockfile,挡『同时写坏一个文件』,挡不住『两只手都以为领到了同一张卡』;把它当并发正确性依据是本方案最容易踩的坑。第八,**直接读的安全性全靠单写者**:上游写卡是 `Bun.write` 就地写(非 tmp+rename),它自己要靠 task-watcher 重试兜半截读;OC 这边由 Brain 单写 + 进程内串行关掉 —— 这条不变式本来就要有,顺带把这个风险也关了,但**一旦允许手绕过 Brain 写卡,风险立刻回来**。第九,**解析契约归我们了**,故只解析七个稳定字段并加一道每次升级跑的对账 selftest(直接解析 vs `--json`);实测已证明这道账必要:frontmatter 的列表有内联与 block 两种形式,只认内联的解析器会对『有依赖的卡』**静默返回 None**,而且偏偏只在有依赖时才发作。"
design_refs: [「context-plane」, "context-layers「, 」memory-plane「, 」workitem-execution「, 」execution-model「, 」runtime-storage-plane「, 」opc-cockpit"]
project: "one-creator"
supersedes: null
---

# # ADR 0110 —— 看板不是采购件

> **状态说明**:`proposed`。**决策已由创始人拍板**(2026-08-11),但实施尚未完成 ——
> `kanban_tools` 那 41 个函数的实际切换未落地(见 §4)。**`hermes-webui` 不退役**——
> 只是不再用它的 kanban,页面留着(2026-08-11 创始人更正)。
> 待那两件完成并跑通回归网后转 `accepted`,同时按 briefs S8/S9 收敛声明面与 `docs/design/`。

调研与推导见:

- [`research/agent-neutral-kanban-selection.md`](../research/agent-neutral-kanban-selection.md) —— 13 个候选的生态实测 + 判据重估
- [`research/workitem-context-layer-redesign.md`](../research/workitem-context-layer-redesign.md) —— 三层重画 + 第 2 层从零设计 + P0 实测
- [`research/agent-coordination-landscape-2026-08.md`](../research/agent-coordination-landscape-2026-08.md) —— 15 个协调层候选 + A2A TaskStore 源码级判定
- [`briefs/workitem-context-layer-redesign-spec-and-plan.md`](../briefs/workitem-context-layer-redesign-spec-and-plan.md) —— 执行文档 S0–S9

## 1. 与既有 ADR 的账

| ADR | 关系 |
|---|---|
| **0081** Hermes 单一 Task authority | **待 supersede**(实施完成后)。authority → Backlog.md + `oc.db` |
| **0061** 两面一协议 | **容器与文种作废**,**生命周期与积分边继承**。「一协议」其实早已断:0096/0098 把工作面搬出 repo(那道「integrated 滞留即 CI 红」的门够不着中心 Memory),0101 又拆成两个 component 各带各的 ops。本 ADR 只是把账记清楚:**两层两协议** |
| **0095** `/ask` `/result` | **完全不动**。`/ask` 零存储、`ask{}` 挂 WorkItem、`ledger[]` 留 `oc.db` |
| **0096** `work://` scheme | **身份保住**,存量 106 件零迁移;只换 unit 内部布局 |
| **0098** 位置是常量 | 完全继承 |
| **0089** 可插拔规划器 | 完全继承并收尾:废 aux 老路、脱 Hermes 私有 API、补 `plan_contract` |
| **0002** 拆卡在①上推理 | **显式废止**。终态里拆卡由在场的手自己做,没有 aux model 可守 |
| **0062** 判断权在人 | 继承:关单分流不做硬门 |
| **0010** run-id 守卫 | 继承并强化:`verify` 把它变成写闸而不只是数据层守卫 |
| **0083** 看板切能力 | 继承:`BOARD_ACTIONS` 闭集不放开(`claim` 仍不放行) |

## 2. 已落地(带验收)

| | 断言数 |
|---|---|
| `work_lease` 权威 claim(并发唯一 / 崩溃 reclaim / 迟到被拒 / verify 只读 / fail-closed) | `selftest_work_claim` **21/21** |
| `backlog_backend`(读不起进程 / 写不静默降级 / 整批建图原子性 / 对账零漂移) | `selftest_backlog_backend` **24/24** |
| `card_mailbox` 四条边 + 编译器 + 分流器 | `selftest_card_mailbox` **23/23** |
| 拆卡脱钩 + `plan_contract` 防漂移闸 | `selftest_planreq` **24/24** |
| 座舱租约列无回归 | `selftest_projection_board` **63/63** |

## 3. 明确不做

- 不 fork Backlog.md(glue-only;要什么上游提 issue/PR)
- 不嵌 `backlog browser` 进座舱(per-project · 无认证 · 可写)
- 不接它的 MCP(见 decision ②)
- 不把 OC 的角色哲学 / Memory / prompt 写进卡 —— 它只承载四条边
- 不在卡里存 Hand / Engine / 机器(ADR 0098「位置是常量」)
- 不做座舱看板上直接触发拆卡(ADR 0089 ⑥ 已判,需单独立项)
- 不动 `HERMES_HOME`(86 处引用,是家/路径根)、Hermes 的 cron、`hermes chat`、`hermes_acp`
  —— **Hermes 不是被删除,是退回常驻事件入口 + 平级手**

## 4. 未完成(转 `accepted` 的前提)

1. **`kanban_tools` 41 个函数的实际切换**。分堆已完成(briefs 附录 B):卡语义 18 · run 语义 9 · **混合 9**(一次调用里同时做卡状态迁移与 run 守卫,必须拆成两段式事务,`complete` 17 个调用点是最密的)· 可弃 5。
2. ~~`hermes-webui` 退役~~ → **不退役**(创始人 2026-08-11 更正):只是不再用它的 kanban,**页面先留着**。切换后它降为**存量 Hermes 板的视图**,新落在 Backlog 的卡不出现在该页 —— 预期行为,不是故障。新卡的人面在座舱。
3. **S8 声明面收敛**:旧五文种模板退役、carrier 表与文种闭集收敛。**必须在 1 之后** —— 旧路径还活着时删模板会打断在跑的系统。
