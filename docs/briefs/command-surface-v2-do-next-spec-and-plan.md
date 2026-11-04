# 命令面 v2(`/do` × `/next`)—— 使用流程 · 规格 · 实施计划

> **状态:** implemented baseline;manual-first UX polishing is current priority(权威决策见 [ADR 0093](../adr/0093-command-surface-v2-do-next-two-faces.md))
>
> **写给谁:** 接力实现的 agent。**判据在 ADR,机械在这里。**
>
> **包含:** 全部使用流程(含操作预算)· `/do` 与 `/next` 的完整规格 · 双面分工与对账的实现 ·
> 后端要补的能力 · 一次性切换的迁移清单 · W0–W6。
>
> **不包含:** ① runner 本体(那是 [ADR 0094](../adr/0094-runner-acp-first-kanban-glue.md)
> 与 [`ocgo-runner-spec-and-plan.md`](ocgo-runner-spec-and-plan.md))② e2e 重构
> (那是 [`journey-e2e-spec-and-plan.md`](journey-e2e-spec-and-plan.md))③ 沙箱。
>
> ⚠️ **本计划要求一次性切换,不做长期并存。** `/work` `/team` 与 `/do` `/next` 并存期
> 会让 ADR 0093 §6 的「同一件事只有一个权威入口」当场失效 —— 用户会不知道该信哪个。
>
> **2026-11-04 后续修订：** [ADR 0148](../adr/0148-agent-source-reconciliation-unifies-agent-web-and-continuous-sync.md)
> 保留本文的 `/do`、`/next` 与双面同源；`/learn` 不再是永久命令，而是 Reconciliation 的一个 release
> 兼容 preset。以下“四命令恰好四个”是本计划当时的切换验收，不再是终态约束。

---

## 0. 度量单位:操作预算

> **操作预算 = 完成一件事,人必须做的「决定次数 + 输入次数」。** 不数点击,数认知动作。

每条流程都标了预算。**实现时如果某条流程做出来预算超标,那是设计没落地,不是"差不多就行"** ——
验证面会红(见 journey-e2e 的预算断言)。

---

## 1. 使用流程全集

### 1.1 三个使用深度(创始人原始抽象)× 并发环境

| | 手动 | 自动编排 | 自动执行 |
|---|---|---|---|
| **无结构**(不上板) | D1a | D1b | ~~D1c~~ **设计掉** |
| **WorkItem + Card** | D2a | D2b | D2c |
| **全套** | — | — | D3(ADR 0094) |

**并发环境(2 用户 × 2 机器 × N 项目 × N 活)不是第四根轴,是每一格的运行条件。**
它产出五条不变式,每条流程都要在它们下成立:

| # | 不变式 |
|---|---|
| **I1** | A 看不到、也领不到 B 的卡 |
| **I2** | 同一个人的两只手不重复劳动(租约) |
| **I3** | 多项目不串板 |
| **I4** | 多活不串板,且都领得到(ADR 0087) |
| **I5** | 异常必上浮,且不淹掉人 |

### 1.2 主流程

| 流程 | 触发 | 预算 | v1 的预算 | 备注 |
|---|---|---|---|---|
| **D1a** 咨询 | 直接说话:「这项目该配什么 skill?」 | **1** | 1(`/team <问题>`) | v2 **不给命令** |
| **D1b** 配队 | 直接说话:「把 frontend 加进来」 | **1** | 2(`/team enable`) | 溶进对话 |
| ~~D1c~~ | — | — | — | **负例:任何路径都不许在无 WorkItem 时自动执行到完成** |
| **D2a+b** 提事+拆图+配队 | `/do <一句话>` → 回车 | **2** | **6+** | 三件合一(§2) |
| **D2c** 处理注意力队列 | `/next` → 回车 | **1** | 1 | 人工 ready 卡 / HITL / 验收同一入口,实现见 §3 |
| **D3** 全自动 | `/do <一句话> 全交给你` | **1 + 升级次数** | 不存在 | 等低成本 CC/Codex ACP runner 可用后再作为主路径 |

### 1.3 横切流程(每个深度都要有,v1 覆盖最差的部分)

| 流程 | 触发 | 预算 | 权威面 | v1 现状 |
|---|---|---|---|---|
| **X1 处理上浮** | `/next` 或座舱收件箱 | 每条 **1** | **两面对等** | 🔴 收件箱只覆盖单板;颗粒度是卡不是活 |
| **X2 验收 / 打回** | 活干完 | **1** | **两面对等** | 🟡 手面已有 `workitem_accept`/`abandon`,但 `work.md` 明文劝退 |
| **X3 撤销** | 发现拆错了 | **1** | **两面对等** | 🟡 `kanban_cancel`/`comment` 已开,命令面没教 |
| **X4 接一台机器** | 座舱「添加机器」→ 粘贴 | **2** | **座舱** | ✅ 全系统最好的一条,其余向它看齐 |
| **X5 停摆升级** | 手静默 | **0**(应当) | 系统 | 🟡 7 天 max-wait 太长;ADR 0094 的 runner 心跳解决 |
| **X6 面间对账** | 进入 `/do` 或 `/next` | **0** | 系统 | ❌ **完全没有** |

---

## 2. `/do` 规格

### 2.1 签名

```
/do <一句话>                    最常见
/do <workitem-ref> <补充>       在已有的活上继续(系统也会自己认出来)
```

**没有子命令。** `new` / `plan` / `items` 全部消失。

### 2.2 流程(模型侧)

```
① 对账      —— 先打印 X6 的对账行(§4.2)。没有改动就不打印。
② 判断      —— 这件要不要上板?(card-sources §0:跨时间 / 跨手 / 跨视野)
                不上板 → 直接做,不落任何东西,结束。预算 1。
③ 定位      —— 新活?还是往已有活追加?(参数形态 + 语义匹配)
④ 起草      —— WorkItem 6 字段从会话上下文推,**不问人填空**
⑤ 拆图      —— 路由到编排器视角拆 subtasks
⑥ 配队      —— 缺的角色顺手 enable(报出来,不静默)
⑦ 预演      —— plan_preview:算覆盖率,**不落卡**
⑧ 摊开      —— 一屏输出(§2.3),等一次回车
⑨ 落地      —— workitem_create → team_commit(同一次点头)
⑩ 启动      —— 立即 kick execution:当前 session 先推可安全执行项;runner 明确可用时才作为后台补充
⑪ 回执      —— 卡号 + 活 ref + 座舱链接 + 已启动/等待人的说明
```

**关键:⑦ 在 ⑧ 之前。** v1 的覆盖率是 `team_commit` 之后才算的(`dispatch.py::_coverage`),
那时人已经点过头 —— 交还晚了一步。v2 必须把它拆成一个**不落卡的预演**。

### 2.3 输出格式(硬规格)

```
⟳ 自你上次:座舱上 #3 已改派给 @dev            ← 有才打印(§4.2)

▸ 要上板 —— 跨时间(改不完)+ 跨手(要 frontend)   ← 判断 + **理由**,必须有

  活   把登录接口重构成 OAuth
       验收  旧 token 登录路径全部下线,现有会话不中断
       目标  ⚠ 本项目还没有 goal,先不挂 —— 已记一条待办

  图   5 张 · 点头后我先做 #1/#2 · 1 张等你
       ⚠ #3 前端接入          @frontend    本机没这只手
       ✓ #1 设计 OAuth 流程   @architect   (+3 张已折叠,说「展开」看全部)

  队   @frontend 不在本项目 squad,已开

  档位 人工优先(我拆好,当前 session 先做)· 低成本 runner 可用后再升级自治

  推进 点头后当前 session 立刻启动 #1/#2 · #3 留到 /next

  [回车] 落板并启动   [说话] 改   [Ctrl-C] 算了
```

四条硬规则:

1. **每一处判断都带理由**(ADR 0093 §4.1)。没有理由,人只能整体推翻。
2. **默认折叠 `✓自动` 的卡,只展开 `⚠需要你` 的。** 10 张卡不许刷 30 行屏。
3. **推进计划那一行("点头后我先做 #1/#2 · 1 张等你")在回车之前。**
4. **绝不因为敲了 `/do` 就自动落板。** 软分派只决定草案,真写等人看过。
5. **点头后不是只落板。** 确认动作必须同时启动执行推进;不能要求用户再敲 `/next` 才开始。
6. **当前阶段人工优先。** runner 等未来低成本 CC/Codex ACP 底座建好后再成为主路径;现在不要把贵的全自动体验承诺给用户。

### 2.4 后端要补的三件

| # | 能力 | 落点 | 为什么 |
|---|---|---|---|
| B1 | `plan_preview(subtasks, project)` → 覆盖率 + assignee 改写预告,**零副作用** | `brain-mcp/intent/control/dispatch.py`(把 `_coverage` 抽出来复用,**不要抄第二份判据**) | ⑦ 在 ⑧ 之前 |
| B2 | `workitem_create` 的 `goal_refs` 可省;省了则落一条 `type=todo` 的 Record 并进收件箱 | `workitem_service.py` + `records` | §5 goal 不阻塞 |
| B3 | `autonomy` 进 `workitem_create` 入参、进 `workitem_get/list` 投影、可 `workitem_update` | `workitem_api.py` / schema | 档位要能在 `/do` 一屏里设 |

> ⚠️ B1 必须复用 `_coverage` 的**同一套**判据：`role_hand` 表示真实 Hand，
> `external_executor` 非空表示 CC/Codex 拉卡面。Hermes 只是 resident-triggerable，不因卡存在自动启动。
> 另立一套"哪些角色算自治"迟早漂。

---

## 3. `/next` 规格

### 3.1 签名

```
/next              轮到我什么
/next <n>          只取前 n 件(默认 3)
/next <card>       干指定那张(等价于今天的 /work <卡号>)
```

### 3.2 单一语义:现在需要我处理什么

`/next` 不分 L3 前/后。runner 出现后只会抢先消费不需要人的 ready 卡,从而让队列更短;
它不会改变命令定义。来源按优先级聚合:

1. ACP/Hermes live run 投影到 Kanban 的 pending approval/clarify。
2. 等验收 / 打回 / 撤销 / 接手。
3. runner 离线、超预算、driver 不可用等执行异常。
4. 必须人亲自执行的 ready 卡。

**没有 runner 或 runner 不覆盖时:**

```
⟳ 自你上次:座舱上 #3 已改派给 @dev · #5 已取消

等你处理 3 件:
  ① #2 实现授权端点     @dev
  ② #4 迁移现有会话     @dev
  ③ #7 补 e2e           @qa
[回车] 全干   [1] 只干第一张
```

**未来有 runner 时:**

```
等你决 2 件:
 ① 「OAuth 重构」#3 —— Hermes ACP 请求批准安装依赖
    [1] 批准  [2] 拒绝并说明  [3] 我自己来
  ② 「用户维度」全部干完,等验收
    [4] 验收  [5] 打回

在跑 3 件(一行摘要,全景去座舱)
```

两段输出只是来源不同,不是两套命令心智。

### 3.3 执行机械(沿用今天的,但预览必须只读)

展示 inbox 时先 `work_changes` + `recall_board(view=mine)`,不要一上来 `work_next`。
用户确认“继续/处理第 N 个”后,才进入执行链:

`work_next` → `work_context` → 起收窄 subagent → `work_signal`。三条纪律**原样保留**:

- **卡的 `board` 一路带着**(ADR 0087);**绝不猜板名**(`connect()` 对未知 board 静默新建空库)
- **手不直接改卡状态** —— 只 `work_signal`,bridge 做原生 complete/block(ADR 0010)
- 响应里的 `truncated` / `failed_boards` / `unattributed` **如实转达**,别当成"没活了"

### 3.4 注意力动作闭集(两面对等,ADR 0093 §6.1 / ADR 0094)

| 动作 | 手面工具 | 座舱 |
|---|---|---|
| 批准升级 | `agent_run_approve` + Kanban `hitl.resolved` comment + `kanban_unblock` | 同 |
| 拒绝并说明 | `agent_run_approve(choice=deny)` + Kanban `hitl.resolved` comment | 同 |
| 我自己来 | 转成普通领卡 | 同 |
| 验收 | `workitem_accept` ✅ 已在手面 | ✅ |
| 打回 | `kanban_unblock` / 重开 root | ✅ |
| 撤销 | `kanban_cancel` / `workitem_abandon` ✅ 已在手面 | ✅ |

**HITL 的 truth 不在 runner 私有状态里。** live run 交互走 ACP/Hermes Gateway;
pending item 必须持久投影到带 `OC_HITL_REQUEST` marker 的 Kanban comment + blocked,
所以 `/next` 与 cockpit 任一入口回答都等价。

---

## 4. 双面分工与对账

### 4.1 分工表(实现时按这个切,别再讨论)

| 操作 | 权威面 | 另一面 |
|---|---|---|
| 提事 / 拆图 / 配队 | **CLI `/do`** | 座舱看图;可微调单卡(改派、优先级) |
| 处理人的注意力项 | **CLI `/next` 与座舱对等** | 人工执行卡可由 CLI 领取;HITL/验收/撤销两面等价 |
| 升级裁决 | **两面对等** | |
| 验收 / 打回 / 撤销 | **两面对等** | |
| 全局视野 | **座舱** | CLI 只给「等你决的」 |
| 改 goal / area / 项目声明 | **座舱** | CLI 不做 |

**座舱侧不新增拆图入口** —— 那会诱导人在没有代码上下文的面上做重决策。

### 4.2 对账(X6)—— 本轮全新的东西

**契约:**

```
work_changes(since: str|null, project: str|null) -> {
  "since": "<ISO>",              # 回显实际用的水位
  "now":   "<ISO>",              # 客户端下次传这个
  "changes": [
    {"kind": "reassigned|canceled|unblocked|priority|accepted|commented",
     "card": "t_ab12", "board": "wi_x", "workitem": "workitem://p/wi_x",
     "title": "前端接入", "by": "principal://founder", "at": "<ISO>",
     "summary": "已改派给 @dev"}
  ],
  "truncated": false
}
```

**三条规则:**

1. **只报影响你的** —— 卡或活的 owner 是 caller。跨用户的改动一条都不出(I1)。
2. **跨板** —— 项目板 + 本人 active WorkItem 的 `wi_*` 板。**复用 `workitem_boards.pickup_boards`**,
   不要另写一份板集合逻辑。
3. **水位存在手侧** —— `~/.oc/last-seen`(按 project 分键)。**服务端不存每个客户端的游标**
   (那是 N 个客户端 × N 个水位的状态爆炸)。

**实现落点:** `brain-mcp/intent/control/work_api.py` 新增 `work_changes`;
数据源是各板的 `events_since`(已有)+ Records(已有),**不建新表**。

**⚠️ 已知边界要明说:** `since` 太老时事件可能已被截断 → 返回 `truncated: true`,
CLI 打印「更早的改动请去座舱看」。**静默截断会让人以为"没改过"**,那比不报更糟。

### 4.3 互为指针

- 座舱每张卡带 `card://<board>/<id>`;CLI 的 `/next <card>` 吃这个形状
- `/do` 落板并启动后打印座舱链接
- **不复制状态**,只放指针(座舱内部已在执行这条)

---

## 5. goal 缺失不阻塞

**v1:** `goal_refs` 必填 → 无 goal 时 create 失败 → 手面没有 `goal_upsert` → 人被踢去座舱。
**v2:** 先落活 → 标「未挂目标」→ 收件箱出一条待办 → 人有空了在座舱补。

实现:B2(§2.4)。判据与既有的「带占位验收标准的 WorkItem 可见可改,游离卡不是」同源 ——
**本轮要消灭的失败模式是"活看不见",不是"元数据不完美"。**

---

## 6. 一次性切换:迁移清单

**不做长期并存。** 逐项:

| 对象 | 动作 |
|---|---|
| `team/core/commands/work.md` · `team.md` | **删**,换成 `do.md` · `next.md` |
| `team/core/commands/README.md` | 四轴改为 `/do`=提事 · `/next`=轮到我 · `/learn`=回流 · `/brain`=理解 |
| `capability/core/catalog.yaml` 的 `kind:command` 条目 | 改 name + argument_hint |
| hooks 里对 `/work` `/team` 的引用 | 全仓 grep 换掉 |
| `docs/design/3-surfaces/surfaces.md` | 重写;`adrs` 加 `0093` |
| `docs/design/opc-cockpit.md` | 补 §双面分工与对账;`adrs` 加 `0093` |
| `e2e/cases/*` 里引用旧命令的断言 | 见 journey-e2e brief(该套件同期重构) |
| `docs/briefs/usage-depth-…md` | 顶部加指针:§2/§3.1 已被 ADR 0093 取代,二维网格与 L1c 保留 |
| ADR 0038 | 翻 `superseded`,`superseded_by: "0093"` |

**兼容别名要不要留?** 建议留**一个发布周期**的 `/work` → 提示「已改名 `/next`,
`/do` 用来提事」然后退出(不执行)。**不要做真正的转发** —— 那就是并存。

---

## 7. 实施步骤

### W0 —— 前置:修三个会让双面设计失效的存量 bug

双面对等要求**座舱那一面是对的**。今天它不对:

1. **收件箱只覆盖单块板** —— `projection/snapshot.py:159` 的 `decision_queue` 来自
   `A_kanban.digest(board=None)` = 单板(`kb.get_current_board()`),而 ADR 0087 之后
   活卡都在 `wi_*` 板。**手 blocked 的卡不进收件箱。**(破 I5)
   → 改成跨活板聚合,并**卷成 WorkItem 粒度**(「活 X 有 3 张卡卡住」),
   否则条数随卡数涨,恒定尺寸法则守不住。
2. **项目卡计数与徽标只看项目板** —— `cockpit/panel/src/project.ts:565` 取 `rec.board ?? rec.slug`,
   attention 靠 `href.includes('/<board>/')` 匹配 → 0087 之后常年 0、徽标永不亮。(破 I5)
   → 聚合「项目板 + 该项目 active WorkItem 的 wi_ 板」。
3. **座舱快照零归属裁剪** —— ADR 0091 §6.4.1 删 `scopeCockpit()` 的论据是「大脑侧快照
   本来就按 principal 裁」,但 `projection/snapshot.py::_build` 的 docstring 自己写着
   **「★ 它不做过滤」**,`principal` 只做缓存分键;`WorkItemStore.list()` 也不按 owner 过滤。
   **两层都以为对方在过滤,实际都不过滤 → partner 能看到创始人全部的活。**(破 I1)
   → 在**大脑侧**补真实过滤(符合 0091「同一份真相不留第二份实现」),
   并**同步改掉 ADR 0091 §6.4.1 那句错的论据** —— 不改它,下一个人还会照着它做判断。

**验收:** 一件 `wi_*` 板上的活里有 blocked 卡 → 座舱收件箱出现**一条**(活粒度);
项目卡计数非 0;partner 登录看不到 founder 的任何 WorkItem/卡/记录。

### W1 —— 后端能力(B1/B2/B3 + `work_changes`)

**验收:** `plan_preview` 零副作用且覆盖率与 `team_commit` 之后算的**逐字相同**;
无 goal 的项目能建活并在收件箱出待办;`autonomy` 可写可读可改;
`work_changes` 跨板、只回自己的、`truncated` 如实。

### W2 —— `/do`

写 `team/core/commands/do.md`(prompt 本体)。**输出格式按 §2.3 死抠**,
尤其:理由必须有、覆盖率在回车前、默认折叠。

**验收:** 「把登录接口重构成 OAuth」这句话 → 一屏 → 一次回车 → 活+图+队全落地。
**预算实测 = 2。**

### W3 —— `/next`

写 `next.md`。实现统一注意力队列:对账 + 人工 ready 卡 + 已有验收/撤销入口。
ACP/Hermes HITL 投影随 ADR 0094 runner W2 接入,但命令心智现在就按同一套写。

**验收:** 座舱上改派一张卡 → `/next` 第一行报出来;人工领卡执行闭环与今天等价(不许退化);
runner 上浮项接入后与人工卡出现在同一个队列。

### W4 —— 座舱侧对等 + 指针

验收/打回/撤销在座舱是既有的;补的是 **CLI 与座舱的动作闭集一致**、
以及 `card://` 指针两边互通。

### W5 —— 一次性切换(§6 全表)

**验收:** 全仓 grep 不到 `/work` `/team` 的活引用;`/do` `/next` `/learn` `/brain` 恰好 4 个。

### W6 —— 文档收口

设计章节重写 + ADR 0093 翻 accepted + 0038 翻 superseded + usage-depth brief 加指针。

---

## 8. 闸

```
python3 docs/adr/scripts/validate-adr.py
bash brain-mcp/run-selftests.sh
python3 team/materialize/api.py validate
bash e2e/run.sh dry                       # 旅程套件,见 journey-e2e brief
```

> ⚠️ `selftest_mounts.py` 在本文写作时(2026-08-05)**已经是红的**,与本计划无关:
> 它仍断言 `4eb22cd` 里退役掉的 `brain-mcp` compose 服务。**先收掉它**,
> 否则你后面每一步的"全绿即无回归"都不成立。

---

## 9. 相关文档

- 权威决策:[ADR 0093](../adr/0093-command-surface-v2-do-next-two-faces.md)
- 验证面(同期重构):[`journey-e2e-spec-and-plan.md`](journey-e2e-spec-and-plan.md)
- runner(D3 依赖它):[`ocgo-runner-spec-and-plan.md`](ocgo-runner-spec-and-plan.md) · [ADR 0094](../adr/0094-runner-acp-first-kanban-glue.md)
- 保留的部分:[`usage-depth-and-command-surface-spec-and-plan.md`](usage-depth-and-command-surface-spec-and-plan.md) §1(二维网格)· §1.4(L1c 设计掉)
