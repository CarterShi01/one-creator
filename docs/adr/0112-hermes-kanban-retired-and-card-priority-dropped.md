---
id: "0112"
title: "Hermes kanban 彻底退役(cron/gateway 两件保留),卡级 priority 一并退掉"
status: accepted
date: 2026-08-11
decision: "① **Hermes kanban 不再是受支持的回滚路径**,整套实现从 `kanban_tools` 删除,`OC_CARD_BACKEND` 开关一并拆掉——不再有第二条路可选。② **Hermes 不是整体退役**:`hermes_native.cron_jobs()`(cron 真相源)与 `domains/agent/gateway_client`(agent run,独立耦合线)**都留**。③ 随之退役的是那些**只在 Hermes 语义下才成立**的件:`claim`(领卡改走租约)、`open_connection`(新后端没有连接)、`instantiate_template_graph`(模板图是 Hermes 独有)、`housekeeping.sweep`(它做的两件事在新执行面上都有更好的接班人)、`kanban_export`、`workitem_boards.live_boards()`(它补偿的伤口在源头消失了)。④ **卡级 `priority` 整个删掉**——写了没人读,而且 0–5 → High/Medium/Low 的映射一直是有损的。"
why: "ADR 0110 把卡的真相源换成 Backlog + `oc.db` 之后,Hermes kanban 作为「受支持的回滚路径」保留了下来。这个保留有它当时的道理(切换要可回滚),但它同时把系统钉在一个**说得通、跑不通**的状态里:默认后端已经是 backlog,而没有 Backlog 实现的那几个函数(`claim`)仍然指向 Hermes 的库——工具按下去不报错,只是写去了没人读的地方。这类**跨后端串写**在保留期内只会越积越多,而且每一条都是静默的。真正压垮它的是:那条回滚路径**从来没有被验证过**——11 个钉死 `hermes` 的选测在裸 host 上直接 SKIP,`selftest_project` Section B 甚至因为一句 `import hermes_native` 缺失而**从未跑过**。一条没人跑的回滚路径不是安全网,是一个让人以为有安全网的东西。卡级 priority 是同一类问题的小号版本:它被写、被有损转换、被记录在注释里说明有损,唯独**没有被任何人读**。"
design_refs: ["execution-model", "control-plane", "card-sources"]
superseded_by: null
deciders: [founder, architect]
tags: [architecture, execution, kanban, retirement, hermes]
project: "one-creator"
depends_on: ["0110", "0111"]
related_to: ["0009", "0010", "0033", "0083", "0087", "0097"]
---

# 0112. Hermes kanban 彻底退役,卡级 priority 一并退掉

> **一句话(Y-statement)**:在「ADR 0110 已把卡的真相源换成 Backlog + `oc.db`,而 Hermes kanban
> 作为受支持的回滚路径保留着」的 context 下,面对「这条回滚路径从来没有被验证过,却在持续制造
> 跨后端串写」,我们决定**把 Hermes kanban 整体退役、拆掉后端开关,只保留 cron 与 gateway 两件**;
> 放弃「继续双持一段时间」与「先修回滚路径的选测再说」,以达成一条真相源、一套语义,
> 接受**失去回滚能力**这个代价。

## 1. 为什么现在能断:伤口逐条被新落点接管

退役不是"觉得够了",是逐条确认每个伤口都有接班人。下表是判据,不是清单。

| Hermes kanban 提供的 | 新落点 | 为什么更好而不只是"能替代" |
|---|---|---|
| `claim`:原子 ready→running | `work_lease.acquire` / `pull_next` | 「在飞」是**租约**的事,卡状态不变(ADR 0110 §⑨)。旧模型把在飞存成卡状态 = 第二套真相 |
| run-id 守卫(`WHERE current_run_id=?`) | `work_lease.verify`(事务内) | 同为原子;但守卫对象从"卡上的列"换成"独立的定序点",卡不再承载运行期事实 |
| `open_connection`:连接复用 | 无 | 新后端读是解析文件、写是起进程,**没有连接这个概念**(ADR 0110 §4-1) |
| `release_stale_claims`:reclaim 崩溃卡 | 租约 **TTL 自动过期** | `split_and_acquire` 每次进事务先 `DELETE … WHERE expires_at < now` —— 事务内自动淘汰,不需要一个 5 分钟一跳的外部 sweep 去捡尸 |
| `recompute_ready`:promote todo→ready | **这个动作不存在了** | `ready` 由 DAG **现算**(`backlog_backend.ready_cards`),不是存出来的状态,没有状态可迁 |
| `instantiate_template_graph`:模板图 | 无 | 模板图是 Hermes 独有概念,新落点上没有对应物 |
| `kanban_export`:备份 `kanban.db` | 无需 | 卡本身就是 markdown,住在中心 Memory 空间,已在 hermes-home 的 2h 备份白名单里 |
| `live_boards()`:让死板退出热路径 | `known_boards()` 本身 | 它补偿的是「Hermes 没有删板原语」;新落点下关单 = 整个 unit 目录 archive,**板会真的消失**,补偿的对象没有了 |

**cron 与 gateway 不在此列,两件都留。** `hermes_native.cron_jobs()` 是 cron 的真相源
(webui 也 `from cron.jobs import list_jobs` 读同一份,OC 与它是**平级消费者**);
`domains/agent/gateway_client` 是 agent run,与 `hermes_native.py` **是两条独立的耦合线**
(它的文件头明写「不碰任何 `hermes_cli` 符号」)。退 kanban 不牵动它们。

## 2. 真正的判据:那条回滚路径**从来没有被验证过**

保留回滚路径的前提是它可用。实际不是:

- 11 个钉死 `OC_CARD_BACKEND=hermes` 的选测,在**没有 vendor 的机器上直接 SKIP** ——
  也就是说日常回归网**从不覆盖**那条路。
- `selftest_project` 的 Section B(集成档)因为缺一句 `import hermes_native`,
  `from hermes_cli import ...` **恒抛 `ModuleNotFoundError`**,整段**一次都没跑过**。
- 保留期内积累出的**跨后端串写**至少三处,全部静默:
  - `kanban_claim`:默认后端已是 backlog,而 `claim` 没有 Backlog 实现、`import *` 覆盖不到它
    ⇒ 这个按钮把 ready→running 写进 **Hermes 的 `kanban.db`**,而板上的卡在 Backlog 里;
  - `kanban_card` 的 run-id 守卫句柄读的是 Hermes 列名 `current_run_id`,新后端的卡上没有
    这个字段 ⇒ 恒取到 `None` ⇒ **`kanban_complete`/`block` 的 run-id 守卫恒空转**;
  - `adapters/kanban.pending()` 与 `work_api` 同样读错键(`current_run_id` 而非 `run_id`)
    ⇒ **陈旧待人项过滤从来没生效过**(诈尸的旧问题一直照常显示)。

**一条没人跑的回滚路径不是安全网,是一个让人以为有安全网的东西。** 而它的存在成本
不是"多几个文件",是**每个新功能都要在两套语义上都想一遍**,想漏的那一半就是上面这类静默失真。

## 3. 卡级 `priority`:同一类问题的小号版本

四条判据,逐条实测:

1. 新后端的 `ready_cards` / `awaiting_hand` / `list_cards` **没有一处按 priority 排序**
   —— Hermes 版的 `ORDER BY priority DESC` 没有被继承。
2. 座舱**故意不渲染它**。`cockpit/web/src/board-scope.ts` 原话:「刻意不引入一个带可选
   `priority` 的宽类型……将来谁渲染 `card.priority` 会顺利通过编译、然后对图来源的卡
   一律渲染空白」。
3. 真正在排序的那根轴在**上一层**:`workItemPriority(labels) = impact*4 + urgency`
   (`cockpit/web/src/work-item-labels.ts`),座舱按它排。卡这一层是重复概念。
4. Backlog 只有 High/Medium/Low **三档**,OC 是 0–5,映射**有损**(`2 → high → 读回 1`)。
   facade 的原注释自陈「有损是上游数据模型的事实,该被记录和上报」——
   **它确实被记录了,只是记在一个没人读的字段上。**

> ⚠️ Backlog 卡上**原生的** `priority` frontmatter 不受影响,人在 Backlog 自己的 UI/CLI 里
> 照常用。OC 只是不再解析、不再写、不再出境。`backlog_backend.STABLE_FIELDS` 同步去掉它 ——
> 继续解析一个没人读的字段,只会让下一个人以为它还在被用。

## 4. 放弃的选项

| 选项 | 为什么不 |
|---|---|
| **继续双持一段时间** | 双持的成本不是存储,是**每个新功能都要在两套语义上想一遍**;而漏想的那一半是静默失真(见 §2 三例)。且这次退役本身就是被那些串写逼出来的 |
| **先把回滚路径的选测修好,再决定退不退** | 修好意味着让 CI 常备 vendor(gitignored、按 pin 重建)。为一条**没有人打算走**的路付这个代价,是把成本花在维持选择权上,而不是花在系统上 |
| **`priority` 留着,只是不用** | 「留着不用」正是它今天的状态,而这个状态**有害**:它有损、它被写、它看起来像真相。留一个只写不读的字段,下一个人一定会去读它 |

## 5. 代价与已知缺口(明写,不藏)

- **失去回滚能力。** 出问题只能向前修。这是本决策明知接受的代价 —— 判据是那条路本来就没被验证过。
- **`decision_queue` 的 `severity` 失去输入轴。** 它此前唯一的输入是卡级 priority,现在恒给
  `medium`。**不是退化**(新后端里那个字段本来就极少被写,`_sev` 几乎总是走 `medium` 兜底),
  但接上真轴(WorkItem 的 `impact*4 + urgency`)是一次独立的设计裁决。见 `docs/TODO.md`。
- **run 回执断供。** `run_outcomes.sync()` 唯一的触发点是那趟被退掉的 sweep;**但它退役前就已经
  全量空转**(词汇表是 Hermes 的 attempt 词汇,而 OUTBOX 只给 `done`/`fail`;时间戳也一个收
  epoch 一个给 ISO 串)。三条断点任意一条单独成立,产出就是 0。见 `docs/TODO.md`。
- **`plan_tools` 仍在 Hermes 上。** 这是本轮**没能做完**的一件:`plan_tools.py`(WorkItem 拆卡
  那条路)至今直调 `kb.decompose_triage_task` / `create_task` / `link_tasks` / `recompute_ready`。
  因此 `execution_adapter.py` 与 `hermes_native.kb()` **这次没删**。见 `docs/TODO.md`。
- **项目 slug 与单元板 slug 粒度错配。** 新后端的板是 `<project>/<unit>` 两段,而
  `project_scope.resolve()` 从 roots 派生的仍是项目粒度的单段 slug。见 `docs/TODO.md`。
- **★ WorkItem 的 `board_ref` 与新后端的板 slug 结构不兼容(整个迁移剩下最大的一件)。**
  公民生成的是单段 `kanban://wi_<id>`,且 `workitem/model.py` 的 `BOARD_REF` pattern
  **不允许斜杠**;新后端的 `_split` 要求两段且明确「不猜」。于是每一件 WorkItem 的
  `bind_root` 都落 `binding_state="failed"`,**「WorkItem → 卡」这条路在新后端下不通**。
  ⚠️ 这条**早于本 ADR**(ADR 0110 阶段 D 翻默认后端时引入,已用 worktree 对基线复跑确认),
  但直到本次退役的收尾复查才被发现 —— 因为暴露它的三个 workflow 选测**不在任何闸里**。
  见 `docs/TODO.md` 两条同名条目。

> **后续兑现（2026-08-12，不改写本 ADR 当时的事实）：**上述 `plan_tools`、project/unit 粒度与
> `board_ref` 三项已全部收口。WorkItem/Context/Backlog 统一为 `<project>/<unit>`；planner 与
> Workflow 复用 `backlog_graph_writer`；`execution_adapter.py` 与 `hermes_native.kb()` 已删除，相关
> TODO 已按台账规则移除。现状以 `docs/design/{execution-model,workitem-execution,card-sources}.md` 为准。

## 6. 关联

- [ADR 0110](0110-backlog-markdown-carrier-ocdb-sequencing-card-mailbox.md) —— 卡的真相源换 Backlog + `oc.db`;本 ADR 是它的收尾。
- [ADR 0111](0111-deliberation-synchronous-and-folded-into-ask.md) —— 议事同步化,bridge 失去最后一件非 shim 职责。
- [ADR 0033](0033-narrow-hermes-internal-coupling-before-facade.md) —— `hermes_native` 反腐层。**它的价值在这次退役里兑现了**:import 站点收在一处,所以退 kanban 只动一个文件的一个函数,cron 那两个原样不动。
- [ADR 0097](0097-runtime-truth-in-sqlite-storage-and-backup-formats-split.md) W5 的连接复用优化随之失效 —— 不是被推翻,是它的对象(SQLite 连接)不存在了。
- 现状真相源:[`design/execution-model.md`](../design/execution-model.md)。
