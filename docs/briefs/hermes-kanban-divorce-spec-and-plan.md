# 彻底断开 Hermes kanban + 退掉卡级 priority —— 执行文档

> **上游决策** = [ADR 0110](../adr/0110-backlog-markdown-carrier-ocdb-sequencing-card-mailbox.md)(卡的真相源换 Backlog + `oc.db`)·
> [ADR 0111](../adr/0111-deliberation-synchronous-and-folded-into-ask.md)(议事同步化、bridge 失去最后一件非 shim 职责)
> **现状真相源** = [`design/execution-model.md`](../design/execution-model.md) §2.b / §2.b-1
>
> **这份文档给谁**:一个开新会话、从零上下文接手的实现者。
> 遇到本文没规定的设计选择,回 `docs/design/` 找判据;判据也没覆盖的,**停下来问,不要自己发明**。
>
> **创始人 2026-08-11 已拍板两件**:① 彻底和 Hermes kanban 断干净(按各件的功能定位迁到新架构对应位置);
> ② 卡级 priority **删掉**(证据见 §5)。

---

## 0. 先读这一段:三条不可破的前提

1. **Hermes 不是整体退役。** 退的只有 **kanban**。`hermes_native.cron_jobs()`(cron 真相源)
   与 `domains/agent/gateway_client`(agent run,独立耦合线)**都要留**。
   删之前用 `grep -rn 'hermes_native\.' --include=*.py brain-mcp/ | grep -v '\.kb()'` 确认没误伤。
2. **回归判红用退出码,不要用输出文本。** 上一程栽过:`tail -3 | grep 'Traceback|FAIL'` 对
   "没跑到断言就崩了"这类**天然失明**(`ValueError` 崩溃的末三行里两者都没有),
   据此报过好几次假的"0 红"。
   ```bash
   n=0; for f in brain-mcp/tests/selftest*.py; do
     timeout 300 python3 "$f" >/dev/null 2>&1 || { n=$((n+1)); echo "RED $f"; }; done; echo "红 $n"
   ```
3. **`git stash` 在这个仓里不能用。** `team/.gen/hands/*/global-resources.json` 权限拒绝,
   `stash` 会失败而 `pop` 会去弹**别人的旧 WIP**(仓里存着 4 个)。要对比就用 `git show HEAD:<path>`。

**环境**:`OC_BACKLOG_BIN=<repo>/node_modules/backlog.md-linux-x64/backlog`(没有就 `npm i backlog.md`)。
`OC_HERMES_SRC` **不必再设** —— 探针 ③ 已修好,能自己找到 `vendor/hermes-agent`。

---

## 1. 现状:已经断到哪了

`kanban_tools.py` 的 41 个公开函数,**35 个已被新后端覆盖**(`kanban_backlog_facade` 17 个卡语义 +
`kanban_backlog_run` 9 run + 9 混合)。非函数符号只有三个被外部用:
`BRIDGE_SKILL`(留)· `_open` / `_label`(随 §3 一起退)。

剩下 6 个函数的处置**已经查清**(不要重新调研):

| 函数 | 非测试调用点 | 处置 |
|---|---:|---|
| `register_role_executor` | 1(`wiring.py:42`) | **留**,但与 `kanban_backlog_run.register_run_plane(role_executor=)` 重复注册,收成一处 |
| `claim` | **0** | **删** —— 领卡早就走 `work_lease`(`pull_next`),这个是 Hermes 时代的遗留 |
| `open_connection` | 7(全在 `app/adapters/kanban.py`) | **删** —— 新后端无"连接"概念(ADR 0110 §4-1),7 处随 §2 简化 |
| `instantiate_template_graph` | **0** | **删** —— 模板图是 Hermes 独有概念 |
| `cancel_subgraph` | 1(`wiring.py:142`) | ✅ **已在 `kanban_backlog_run` 补好**(f0a95acf) |
| `find_by_created_by` | 1(`workitem_service.bind_root`) | ✅ **已补好**,标记落正文(Backlog 无 `created_by` 列) |

> ⚠️ briefs 附录 B.4 把 `cancel_subgraph` 与 `find_by_created_by` 列成「0 调用点 · 死代码」——
> **两个都不对**。上一程按那张表删会让「作废一件活只改状态、卡继续在板上跑」和
> 「崩溃重试建出第二张 root 卡」两个静默故障进生产。**别再信那两行。**

---

## 2. ★ 最大的一个发现:`housekeeping` 那趟 sweep 整个是多余的

`offline/housekeeping/housekeeping.py` 是 `_open`/`_label` 仅剩的非测试用处。它做两件事:

| 它做的 | 新后端里谁做 |
|---|---|
| **reclaim** 崩溃/陈旧的 running 卡 | 租约 **TTL 自动过期** —— `work_lease.split_and_acquire` 每次进事务先 `DELETE ... WHERE expires_at < now` |
| **promote** 依赖已就绪的 todo → ready | **不存在这个动作**:`ready` 由 DAG **现算**(`backlog_backend.ready_cards`),不是存出来的状态 |

**两件都已经有人做了,而且做得更好**(一个是事务内自动淘汰,一个是根本不需要状态迁移)。
所以那个 5 分钟一跳的 cron 连同 `housekeeping.py` 一起退,`_open`/`_label` 随之无人使用。

⚠️ 退它要同步 `infra/core/components.yaml`(cron 声明)与 `hermes-home/cron/jobs.json`(运行时,gitignored)。

---

## 3. 执行次序(依赖序,每步跑一次回归)

| 步 | 动作 | 验收 |
|---|---|---|
| **3-1** | `app/adapters/kanban.py` 去掉 `open_connection` 复用(13 处 `conn`)。它是**只读投影**,改成直调无 `conn=` 的函数即可 | 全库红 0 |
| **3-2** | 退 `housekeeping.py` + `housekeeping_tick.py` + 它们的 cron 声明(§2) | 同上 |
| **3-3** | `kanban_tools.py` 瘦成纯 re-export(1198 行 → 几十行):`from kanban_backlog_facade import *` + `from kanban_backlog_run import *` + `BRIDGE_SKILL` + `register_role_executor` 转发。**删** `claim`/`open_connection`/`instantiate_template_graph` 与全部 Hermes 实现 | 同上 |
| **3-4** | 删 `execution_adapter.py` · `kanban_export.py` · `hermes_native.kb()`(**保留 `cron_jobs()`**) | 同上 |
| **3-5** | 删 `workitem_boards.live_boards()` + 改它的 **4 个**调用方(`housekeeping_tick` 已随 3-2 消失,余 `board_resources` · `recall_api` · `adapters/kanban`)改用 `known_boards()`。**`board_projects()` / `pickup_boards()` 要留**(业务判断) | 同上 |
| **3-6** | 移除 `OC_CARD_BACKEND` 开关(`kanban_tools` 末尾那段 + `_BACKEND` 白名单校验) | 同上 |
| **3-7** | 11 个钉 `OC_CARD_BACKEND=hermes` 的选测**按功能定位**处置(见 §4) | 全库红 0 |

**回滚**:3-1..3-6 每步都是独立 commit;真出事就 revert 那一个,不必整体退。

---

## 4. 那 11 个选测:按它测什么分三堆,不要一刀切

它们当初被钉死 `hermes` 是为了让翻默认开关不破坏 Hermes 回滚路径。Hermes kanban 退役后:

| 堆 | 文件 | 处置 |
|---|---|---|
| **测 Hermes 本身** | `selftest_hermes_contract` · `selftest_kanban_batch` · `selftest_kanban_export` | **删** —— 被测对象没了 |
| **测的是业务语义,只是夹具用了 Hermes** | `selftest_handoff_chain` · `selftest_worker_context` · `selftest_multibrain` · `selftest_project` · `selftest_runid` · `selftest.py` · `selftest_runs_projection` | **迁到新后端夹具**(`B.init_unit` + `B.create_graph`,参照 `selftest_pickup_e2e`)。这些覆盖的是交接保真、run-id 守卫、跨脑路由 —— **都还成立,别连着删** |
| **随 §2 消失** | `selftest_housekeeping` | 随 `housekeeping.py` 一起退 |

新面的等价覆盖已在:`selftest_backlog_backend`(24)· `selftest_kanban_facade`(28)·
`selftest_kanban_run`(38)· `selftest_card_mailbox`(23)· `selftest_work_claim`(21)·
`selftest_pickup_e2e`(17)· `selftest_unit_retire`(8)· `selftest_notify_awaiting`(7)。

---

## 5. 退掉卡级 priority(独立于 §3,可并行)

**判据(已实测,不用重查)**:

1. 新后端的 `ready_cards` / `awaiting_hand` / `list_cards` **没有一处按 priority 排序**
   —— Hermes 版的 `ORDER BY priority DESC` 没有被继承。
2. 座舱**故意不渲染它**。`cockpit/web/src/board-scope.ts:50` 原话:
   「刻意不引入一个带可选 `priority` 的宽类型……将来谁渲染 `card.priority` 会顺利通过编译、
   然后对图来源的卡一律渲染空白」。
3. 真正在排序的那根轴在**上一层**:`workItemPriority(labels) = impact*4 + urgency`
   (`cockpit/web/src/work-item-labels.ts:170`),座舱按它排。卡这一层是重复概念。
4. 顺带消掉一笔烂账:Backlog 只有 `High/Medium/Low` **三档**,OC 是 0–5,映射**有损**
   (`2 → high → 读回 1`)。这个有损一直在修一个没人读的字段。

**落点清单**(全部要动,漏一处就会留下半截):

- `brain-mcp/kernel/boundary/persona.py` — 两个闭集(`DEMOTED` 附近 + 放行三动作)
- `brain-mcp/app/cockpit_api.py` — `@expose("kanban_priority")` 整个函数
- `brain-mcp/kernel/boundary/egress.py:88` — 提示语里的 "用 kanban_reassign / kanban_priority"
- `brain-mcp/domains/execution/kanban_backlog_facade.py` — `set_priority` · `_PRIORITY_RANGE` ·
  `_PRIO_TO_BACKLOG` · `_PRIO_FROM_BACKLOG` · `_priority_int` · `_brief` 里的 `priority` 字段
- `cockpit/contract/board.ts` — `BoardCard.priority` 字段 · `board.priority` action 与它的 payload
- `cockpit/contract/board-actions.gen.ts` — **生成物**,改完源头要重生成
- `brain-mcp/tests/selftest_persona.py` — 3 处断言(闭集里去掉它)
- `brain-mcp/tests/selftest_kanban_facade.py` — priority 那两条断言

⚠️ **`cockpit/` 侧没有 TS 构建环境**在本机验证。改完至少跑 `grep -rn 'priority' cockpit/contract/`
自查无残留,并在 commit message 里写明「TS 未本地构建」。

---

## 6. 怎么算这一单成功

- 全库选测(退出码判)**红 0**,且 **不设 `OC_HERMES_SRC`** 也红 0
- `grep -rn 'hermes_native.kb()\|import kanban_db' --include=*.py brain-mcp/ | grep -v tests/` **零命中**
- `grep -rn 'OC_CARD_BACKEND' --include=*.py brain-mcp/` 只剩历史注释
- `grep -rn 'kanban_priority\|board.priority' brain-mcp/ cockpit/` 只剩历史注释
- `python3 context/documents/ops/validate-adr.py` 与 `selftest_doc_lifecycle.py` 仍 PASS
- **`docs/design/1-citizens/workitem.md` 同步**(它是现状真相源;§2.b 已描述拉模型,
  退役完成后要把"Hermes 仍是回滚路径"那些话改掉)

## 7. 收尾要落的档

- **ADR**:Hermes kanban 退役是一次不可逆决策,值一篇 ADR(0112)。
  重点写**判据**:为什么现在能断(伤口逐条被新落点接管)、Hermes 保留哪两件(cron / gateway)。
- **`docs/TODO.md`**:删掉「`live_boards` 暂留」「`kanban_export` 暂留」两条(它们的触发条件到此满足)。
- **`docs/briefs/workitem-context-layer-redesign-spec-and-plan.md` 附录 B.4**:
  订正「`cancel_subgraph` / `find_by_created_by` 是死代码」那两行 —— 留着会再坑下一个人。
