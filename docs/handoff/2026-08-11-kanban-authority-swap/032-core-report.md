---
ticket: 2026-08-11-kanban-authority-swap
seq: 032
side: core
status: needs-dev
---

# 看板 authority 换人 —— 032 · core → dev

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(`033-*.md`)。

## 更正 031 的两点

1. **031 §5 说「阶段 D 没开写,等裁决」——现在已裁决并写完。** 创始人 2026-08-11 定:
   OUTBOX **本单就建**;写闸**加 holder 参数**(即 031 问题 5 的选项 ii)。
2. **031 §5.2 说 `complete` 有 17 个调用点。** 那个数把测试算进去了,
   **非测试调用点实为 8 处**(complete 3 · block 3 · cancel 1 · unblock 0)。
   这直接影响了"加参数"的报价——它比交接单估的便宜一个量级。

## 0. 一句话

**阶段 A/B/C/D 全部完成,开关关时全库 83 个选测 0 红、与基线逐条一致。**
阶段 E **刻意未做**,理由见 §4 —— 它的前置不是"C/D 写完",是"开关翻成默认开",
而那一步还没到。过程中修好了 **5 类"选测照不到的静默失真"**,其中 3 类是 S4 facade 自带的。

## 1. 实际部署的 commit

```bash
$ git rev-parse --short HEAD
c22e2d86
```

```
c2e3b7d6 fix(tests): 补两个选测的端口接线
78bc1329 feat(execution): 卡语义后端切换闸 —— 一行 import,默认仍走 Hermes
f5265eae docs(handoff): 031
07ee9e08 feat(execution): 阶段 D —— OUTBOX 落 oc.db + run/混合 18 个两段式
c22e2d86 feat(work): 行政关单走接管,不给 complete 开免检后门
```

## 2. 阶段 D 做了什么

### 2.1 OUTBOX(`oc.db` 新表 `run_event` + `domains/work/run_outbox.py`)

**`board` 列是必需的,这是与 Hermes 版最要紧的一处结构差别。** Hermes 是**一块板一个
SQLite 文件**,那边的「board-wide 读」= 整个文件,SQL 里根本没有 board 谓词;`oc.db` 是
**全局一个库**,同一张表里躺着所有板的事件——读的时候不带 board 过滤,就会把别的板
乃至**别的项目**的事件串给调用方。选测里有一条专门守这个。

`id` 用 `AUTOINCREMENT` 而不是普通 rowid:`events_since` 的语义是「id > 游标,oldest-first」,
需要**单调不复用**的序号;rowid 在删行后会重用,会让游标倒退、漏读事件。

`closed_runs` 与 Hermes 版**不同构**,这是刻意的:Hermes 有 `task_runs` 表按 attempt 记,
`oc.db` 没有,而我**没有为它新造一张**——attempt 的开始已经由租约记着、结束由终态事件记着,
再开一张就是**第三套 run 真相**(§8 最忌讳的形状)。改从终态事件派生;`profile` 给 None
(它是 Hermes worker 的概念,新执行面没有)。

### 2.2 写闸:两段式 + fail-closed

```python
v = LEASE.verify(board, card_id, holder, run_id)   # ① 先在 oc.db 判 run
if not v["ok"]: return {...拒绝...}
F.set_status(card_id, "done", board=board)          # ② 再写卡
```

选测里最要紧的一条不是"迟到的 complete 被拒",而是**"被拒之后卡没有被写成 done"**——
顺序对了才有这个性质,顺序反了这条断言会红而前一条仍绿。

`holder=None` → **拒绝写**,不兜底成匿名持有者(兜底会让"忘了传 holder"静默变成"谁都能写",
把刚立起来的定序点废掉)。

### 2.3 `cancel` 与行政关单**不过闸** —— 这是刻意的

`cancel` 是**接管**动作(把一张别人在跑的卡撤掉)。要求"你得先持有租约"就等于
**永远撤不掉一只挂死的手**,而那正是 cancel 存在的理由。它的安全性来自别处:
释放租约之后,原持有者的 `verify` 必然失败。

`abandon_plan` 的关单同理,但走的是**先接管再关单**(release 旧租约 → 以 actor 身份
acquire → 以合法持有者身份 complete)。**没有给 `complete` 加 `force=`/免检参数**——
那会让闸对**所有**调用方失效;这里只需要让这一个调用方成为合法持有者。
**闸的强度不该由调用方自选。**

## 3. ★ 过程中修好的 5 类静默失真(建议这一节细读)

这些都不是交接单派的活,是做 D 时撞上的。共同点:**不报错,选测全绿,但行为是错的。**

### 3.1 facade 的**返回形状**整片漂了(最严重)

签名对齐闸(`selftest_kanban_facade` ①-2)比的是**参数名与顺序**,**它看不见返回值**。于是:

| 函数 | `kanban_tools` 返回 | facade 返回 | 后果 |
|---|---|---|---|
| `list_cards` | `{board,status,count,cards}` | **裸 list** | 每个 `list_cards(...)["cards"]` 当场 `TypeError` |
| `list_ready` | `{board,ready}` | 裸 list | 同上 |
| `list_for_roles` | `{board,roles,status,count,cards}` | 裸 list | 同上 |
| `graph_roots` | `{board,roots:[**id**]}` | 裸 list(卡对象) | 类型与内容双错 |
| `get` | `{...}` / `{"error":…}` | `{...}` / **None** | `.get("error")` → `AttributeError`,而不是走"卡不存在"分支 |
| `list_cards_by_status` | 带 `truncated` | 无 | 截断显示成"就这些" |
| `subgraph` | 带 `links`/`truncated` | 无 | 图的边整个丢了 |
| `create` | 带 `triage` | 无 | |

**整个 S4 策略("保签名换实现 → 16 个调用方一行不改")押的就是返回形状也一致。形状漂了,
那句承诺就是假的。** 阶段 C 的回归之所以没照出来,是因为那 9 个测试**先死在板名形状上**,
根本没走到返回值。

已逐个对齐,并**补了一道返回形状闸**(①-4):静态比对两边 dict 字面量的键集,
判据是**覆盖**不是相等(多给不算破坏契约,如 `set_priority` 的 `note`),
两边都非字面量时跳过(宁可漏判,不可误报)。

### 3.2 `STABLE_FIELDS` 少了 `assignee`(整条按角色派活的路失灵)

`backlog_backend.STABLE_FIELDS` 七个字段里**没有 `assignee`**,而 `_brief()` 直接
硬编码 `"assignee": None`。后果不是"少一个字段":

- `list_for_roles` 按 assignee 过滤 → **恒空**
- `awaiting_hand` 靠 assignee 认外部手 → **认不出**,一张卡都取不到
- 而 `reassign` **照常写得进去** —— 写得进、读不回来

已补 `assignee`/`priority`,并加了"写得进读得回"的断言。
顺带:Backlog 的 `assignee` 是**列表**、OC 的是字符串,在 `_brief` 里收口取第一个
(**不是拼接**——拼出来的 `"a,b"` 查不到任何角色,又会静默变成"没有外部手")。

### 3.3 `board_activity` 归错堆了 → 座舱那一列会静默变空

附录 B.1 把它算进"卡语义 18 个",但 **Hermes 那版整个函数读 `task_events`,一行没碰卡表**
—— 它是彻头彻尾的事件函数。放在卡语义侧只能按卡 mtime 猜,猜出来的键与消费者读的对不上:

```
facade 给: {"last_activity_at": <float mtime>}
真实消费者读: app/adapters/kanban.py:90     → act.get("last_move_at")
              kernel/boundary/egress.py:205 → _ts(b.get("last_move_at"))
```

键名与类型双双对不上 ⇒ 取到 `None` ⇒ **座舱那一列静默变空**。已移到 run 面,
契约按 Hermes 版给全(`last_move_at` ISO 串 + `oldest_blocked_at` + `event_count`)。
**卡语义因此是 17 个不是 18 个**,并加了一条闸守"它不许出现在卡语义侧"。

### 3.4 `archived` 不是状态,是位置

OC 状态闭集里根本没有 `archived`(`config.yml` 只有 Triage/To Do/In Progress/Blocked/Done),
`edit -s archived` 会被 CLI 直接拒。`cancel` 改走 `task archive`
(新增 `backlog_backend.archive_card`)。**归档在上游本来就是位置变更,不是状态变更。**

### 3.5 Backlog 的 priority 只有三档,不是 0-5

```
$ backlog task edit TASK-3 --priority 2
Invalid priority: 2. Valid values are: High, Medium, Low
```

OC/Hermes 是 `0-5` 整数。5 档压进 3 档**有损**(`2 → high → 读回 1`)。
已实现映射,并**在返回里带 `note` 明说**——不静默改值。没有把整数偷偷存进别的字段:
那样 Backlog 的 UI/CLI 看不到(等于没有优先级),而新造一个平行字段就是第二套真相。

> ❓ **问题 7**:三档够不够用?不够的话优先级得另找落点(这会是一个真的设计决定,不是适配)。

## 4. 阶段 E —— 刻意没做,请看理由再决定

**E 的前置不是「C/D 代码写完」,是「开关翻成默认开、Hermes 不再是活路径」。**

`OC_CARD_BACKEND` 默认**关**,所以此刻 Hermes 仍是活后端,于是:

| 要拆的 | 它治的伤口 | 伤口现在还在吗 |
|---|---|---|
| `live_boards()` | 「Hermes 没有任何删除或归档看板的原语」 | **还在**——Hermes 仍是默认后端 |
| `kanban_export.py` | 「`hermes-home/kanban/` 今天完全没有备份(129 板 · 1231 卡 · 约 30MB)」 | **还在**——那 129 块板一块没少 |

此时删 = **打断在跑的系统**,正是 §8 风险表明令禁止的那一条。删 `kanban_export`
尤其危险:它是那 129 块 Hermes 板**唯一**的备份路径。

**两条已替你查实的事实**(交接单要求删前确认的):

- `kanban_export` **确无 cron/systemd/compose 调起**(全仓 `*.yml/*.yaml/*.sh/*.service/*.json`
  零命中);它有一个 `__main__` 用法块,是**人手动跑的 CLI**。所以"零生产消费者"成立,
  但它仍是存量板的备份工具。
- `live_boards` 的调用方是 **4 个不是 6 个**:`housekeeping_tick` · `board_resources` ·
  `recall_api` · `adapters/kanban`。

> ❓ **问题 8**:E 的触发条件我建议改写成「`OC_CARD_BACKEND=backlog` 成为默认、
> 且存量 Hermes 板已迁移或明确弃置」。**同意的话我按这个条件在下一单做。**

## 5. 回归

### 5.1 开关 OFF(默认路径)—— **这是最重要的一条**

```
全库 83 个选测:红 0 个
与基线逐条一致,唯一差异:selftest_kanban_facade 20/20 → 28/28(加了断言)
selftest_architecture:10 过 · 0 败,已知违规仍为 0
wiring.wire() 实测接得上,且 lease/outbox 是同一对象(不是各持各的)
```

**默认路径一个字节的行为都没变。** 回滚仍然是 `unset OC_CARD_BACKEND`。

### 5.2 开关 ON

新增 `selftest_kanban_run` **30/30**,`selftest_kanban_facade` **28/28**。

仍红 **10 个**,全部是**同一处**:板名还用 slug / `None`(§4 第 2 条那处预期差别)。
其中 `selftest_bridge` 表现为另一条报错(run 面端口未注入),因为它不经 `app/wiring.py` ——
同一类问题的不同表现,不是新缺陷。

## 6. 还没做的 / 还欠的

### 6.1 ★ bridge 与 oc-discuss 的 `holder` 我**没有**填 —— 这是故意的

`bridge.py:123/135/178` 与 `oc-discuss.py:192/243` 仍不传 `holder`。
默认路径无影响(Hermes 忽略它);**开关 ON 时这两条路会被闸拒**。

不填的理由:填什么需要一个我不该自己发明的决定。而且做这一步时撞见一件事——

> ⚠️ **`report_work.signal` 的 `LEASE.release` 现在时机不对了。**
> `usecases/report_work.py:28`:手一 signal 就 `LEASE.release(board, task_id)`。
> 但此刻卡**还没 done**(要等 bridge 收到信号再 complete)。租约提前没了,
> 中间这段窗口**别的手可以领走这张卡**。旧模型下无害(租约只是建议性的、
> 真正的守卫是 Hermes 的 run-id);**新模型下租约就是定序点,这是个真的并发窗口。**
> 我判断正确做法是「租约在终态时释放」(阶段 D 的 `complete` 里已经这么做了),
> 也就是 `signal` 里那句该删——但它牵动 bridge 的所有权语义(ADR-0010
> 「bridge 仍是 run 的唯一持有者」),**不敢自己动。**

> ❓ **问题 9(最要紧的剩余项)**:开关 ON 时,一张交给外部手的卡,租约该由谁持有?
> (a) 手持有,bridge 以手的身份代写;(b) bridge 持有,手只发信号;
> (c) 手持有到 signal,bridge 接管后再持有。
> 定了之后 §6.1 那三处 + `report_work.signal` 那句 release 一起改,是小活。

### 6.2 端到端验收:做了 4/5

§6 那条验收链里,**并发领取 · 崩溃 reclaim · 迟到的 complete 被拒 · 关单 FINDING 分流**
都在选测里跑通了(`selftest_kanban_run` 30/30 + `selftest_card_mailbox` 23/23)。
**没做的是「一张真卡走真 `/do`」**——它要经 bridge,正卡在 §6.1 那个决定上。

### 6.3 `hermes-webui`:一个字没碰

`docker-compose.yml` 的那一段未改、容器未停、镜像未动、挂载未动。
**「新卡不出现在 webui 上」我仍然没能亲眼确认**(要先有真卡走完全程),
所以我不把它写成"已确认为预期"。等 §6.1 通了补一条。

## 7. 球在你那 —— 三个问题

| # | 问题 | 挡住什么 |
|---|---|---|
| **9** | 开关 ON 时外部手卡的租约归谁?(连带 `report_work.signal` 的提前 release) | bridge/oc-discuss 三处 + 真卡端到端 |
| **8** | E 的触发条件改成「开关默认开 + 存量板已处置」,同意? | 阶段 E |
| **7** | Backlog 优先级只有三档,够不够? | 优先级要不要另找落点 |

031 里的问题 1(版本 pin 落哪份清单)· 2(`hermes_native` 探针 ③ 的 `..` 层数)·
3(那 10 个 slug 板名测试算谁的活)**仍然没答**,一并带着。

日志纪律:本文件无 token/密码/cookie/`.env`,无需打码。
