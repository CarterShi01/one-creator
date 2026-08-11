---
ticket: 2026-08-11-kanban-authority-swap
seq: 031
side: core
status: needs-dev
---

# 看板 authority 换人 —— 031 · core → dev

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(`032-*.md`)。

## 0. 一句话

**阶段 A / B / C 全部完成且干净**(C 的回归 diff 只剩交接单 §4 第 2 条那一处预期差别);
**阶段 D 停在设计问题上,没有开写** —— 三个卡点里有两个不是"怎么写",是"写到哪去":
`oc.db` 的 OUTBOX **不存在**、混合函数的签名里**没有 `holder`**。按交接单 §0
「判据也没覆盖的,停下来问,不要自己发明」,球回给你。阶段 E 按你的排序规则(必须在 C/D 之后)未动。

## 1. 实际部署的 commit

```bash
$ git rev-parse --short HEAD
78bc1329
```

拉到的是 `64e77316`(交接单写的基线是 `7452f778`,中间多了 `233114d4` / `9cb743cc` / `64e77316`
三个 —— **这个差异有后果,见 §2**),我在其上加了两个 commit:

```
c2e3b7d6 fix(tests): 补两个选测的端口接线 —— 9cb743cc 的「两个选测补接线」漏了这两个
78bc1329 feat(execution): 卡语义后端切换闸 —— 一行 import,默认仍走 Hermes
```

```bash
$ "$OC_BACKLOG_BIN" --version
1.50.1
```

## 2. 阶段 A —— 先红后绿,红的原因在你那批 commit 里

四个选测里 **`selftest_kanban_facade` 与 `selftest_card_mailbox` 一开始直接炸**,
两个都停在同一句上:

```
  File "brain-mcp/domains/execution/backlog_backend.py", line 128, in _unit_dir
    return _space("unit_dir")(project, unit)
  File "brain-mcp/domains/execution/backlog_backend.py", line 111, in _space
    raise RuntimeError(
RuntimeError: memory_space.unit_dir 端口未注入 —— execution 不直接依赖 memory 域,
brain-mcp 应在 wiring 里 register_memory_space(unit_dir=…)
```

**不是 Backlog 的问题,是 `9cb743cc` 的收尾漏了两个文件。** 那条 commit 的第 ③ 条写
「两个选测补接线」,补的是 `selftest_backlog_backend` 与 `selftest_workflow`;但**同样不经
`app/wiring.py`** 的还有这两个。`selftest_card_mailbox` 还缺第二个端口(`register_card_backend`)。

我按你在 `app/wiring.py` 里的那两段**逐字**补了接线(含那条 ⚠️「`write_lock` 必须是后端那一把锁」),
没有改任何生产代码 —— 生产走 `wiring.py`,那里两段都在,**这是选测侧的接线缺口,不是生产缺陷**。

补完之后,四个全绿,数字与你给的期望完全一致:

```
selftest_backlog_backend   == 24/24 checks passed ==
selftest_kanban_facade     == 20/20 checks passed ==
selftest_card_mailbox      == 23/23 checks passed ==
selftest_work_claim        == 21/21 checks passed ==
```

`selftest_architecture` 顺带跑了:**10 过 · 0 败,已知违规仍为 0**(补的是测试侧,没有把结构不变量 2 撞回来)。

**顺带补了一条防线**:`node_modules/` 原本不在 `.gitignore` 里,而本单要求核心机
`npm i backlog.md` 取那个 97MB 二进制 —— 一次 `git add -A` 就会把它拖进仓库。已加。

> ❓ **问题 1(小)**:`package.json` / `package-lock.json` 我也一并 gitignore 了,理由是交接单
> §3 明说「npm 只是拿二进制的手段、核心机不需要 Node 运行时」,那它们就是本地脚手架。
> 但 §8 又说「镜像 +97MB,**要写进部署清单**」。**那个版本 pin 你打算落在哪份清单里?**
> 如果该进 git,我把这两个文件从 ignore 里拿掉重提一个 commit。

## 3. 阶段 B —— 基线录了,但它比你预期的更干净,原因值得你知道

### 3.1 `hermes_cli` 在核心机上**也**是缺的 —— 但只是没上 path

交接单 §0 的前提是「那 36 个测试文件在我这台机上 import 不了(无 `hermes_cli`),只有你这里能跑」。
**第一次录基线时,我这里同样 import 不了**,4 个文件报 `ModuleNotFoundError: No module named 'hermes_cli'`
(`selftest_kanban_batch` / `selftest_kanban_export` 直接 SKIP、`selftest_project` Section B SKIP、
`selftest_worker_context` 炸)。

原因**不是没装**,`vendor/hermes-agent/hermes_cli` 一直在仓库里。是 `hermes_native.py` 的**探针 ③ 算错了路径**:

```python
# brain-mcp/domains/execution/hermes_native.py:21
_VENDOR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "vendor", "hermes-agent"))
```

`__file__` 在 `domains/execution/`,一个 `".."` 只到 `domains/`,于是它探的是
`brain-mcp/domains/vendor/hermes-agent`(**不存在**);真东西在仓库根的 `vendor/hermes-agent`,
要三级 `..`。注释自述「③ 默认探测 repo 的 vendor/hermes-agent」——**这条路今天从来没通过**,
一直是被路线 ②(`OC_HERMES_SRC`)掩盖着。看起来是文件搬进 `domains/execution/` 时 `..` 的层数没跟着改。

**我没有改它**(生产代码,且改它会影响所有裸 host 的行为判定,属你的设计权威范围)。
我用的是文档里那条正牌路线 ②:

```bash
export OC_HERMES_SRC=/home/claude-user/workspace/one-creator/vendor/hermes-agent
```

> ❓ **问题 2**:这个 `..` 层数要不要修?修了之后裸 host 上「探不到 Hermes 就降级」的路径会
> 从"永远探不到"变成"探得到",**有些今天靠 SKIP 过的测试会开始真跑**。这不是纯 bugfix,
> 请你定。

### 3.2 基线本体:37 个文件、**全绿**

`grep -rl kanban tests/*.py` 得到的是 **37** 个不是 36 个(多出来的正是你新加的
`selftest_kanban_facade.py`)。接上 vendor 之后,**37/37 全部通过,0 失败**:

```
selftest_bridge 23/23 · selftest_cron 36/36 · selftest_hermes_contract 14/14
selftest_kanban_batch 18过0败 · selftest_kanban_export 13过0败 · selftest_layering 55/55
selftest_projection_board 63/63 · selftest_project 28/28 · selftest.py 17/17
selftest_work_dispatch 53过0败 · selftest_worker_context 12/12 · …(其余同样 0 败)
```

⚠️ **这一条推翻了交接单 §3 阶段 B 里的一个说法。** 你写「我在自己机器上就是靠 `git stash`
比对基线,才确认 `selftest_layering`/`selftest.py` 的失败与本次无关」——在我这里**这两个都是绿的**
(55/55 和 17/17)。也就是说那两条红大概率是你那台机的环境问题(多半就是 §3.1 那个 vendor),
**不是代码里的存量红**。好消息:基线无杂音,C 之后的任何一条红都可以直接归因。

基线全文我留在核心机的 scratchpad(`baseline-vendor.txt`),没有贴进本文件 —— 全绿的 37 行汇总
如上,没有失败断言可贴。

## 4. 阶段 C —— 切了,diff 干净

`kanban_tools.py` **文件末尾**加了条件 `import *`(按你说的放末尾;放 import 段会被后面的同名 `def`
覆盖回去)。

**动手前我把 `import *` 会落地的名字逐个核过了**,因为 facade 没有 `__all__`,`import *` 会把
**22 个**公开名全带进来,不止那 18 个:

- 18 个卡语义**全覆盖**,无遗漏
- 多出来的函数只有 `set_status` —— `kanban_tools` 里**无同名 `def`**,不覆盖任何东西(阶段 D 正要用它)
- `os` / `sys` 重绑到同一个 stdlib 模块,无副作用;`B` 是后端别名
- **run 语义一个都没进来**

回归网 37 个文件跑完,**9 个变化,全部是同一处预期差别**(交接单 §4 第 2 条:`board` 从 slug 变成
`<project>/<unit>`,形状错就抛、不猜默认 project):

| 文件 | 变化 |
|---|---|
| `selftest_handoff_chain` · `selftest_housekeeping` · `selftest_multibrain` · `selftest.py` · `selftest_runid` · `selftest_worker_context` | `ValueError: board 必须是 '<project>/<unit>',实得 None` |
| `selftest_kanban_batch` | 同上,实得 `'kbatch-selftest-board'` |
| `selftest_hermes_contract` | 14/14 → 13/14,失败那条实得 `'hermes-contract-smoke'` |
| `selftest_project` | 28/28 → 27/28,`known_boards` 变空导致的同一件事 |

**run 语义零变化 —— 你给的失败判据(run 语义变红 ⇒ facade 越界 ⇒ 立刻回滚)未触发,没有回滚。**

> ❓ **问题 3(范围)**:这 9 个是 Hermes 时代用 slug 板名 / `board=None` 写的测试。它们要跟着改用
> `<project>/<unit>` 词汇才能再绿,而交接单没给这部分预算。**这算谁的活、算不算本单验收条件?**
> (你 §6 的判据是「diff 只剩可解释的卡语义差异」——按这条现在**已经满足**;但 §6 又要求 D 之后
> 「不差于基线」,而基线是 37/37 全绿,那就永远差 9 个。这两条判据在这里打架。)

## 5. 阶段 D —— **没开写**,三个卡点

我按调用点密度从 `complete`(17)往下读了这 9 个函数和它们的落点,结论是**其中两个卡点不是实现难度,
是目的地不存在**。

### 5.1 ★ 卡点 A:`oc.db` 里**没有 OUTBOX**,事件那半无处可去

`board_digest`(事件游标)和 `card_observation`(最新事件游标)的 run 那半,按附录 B.2 该落
`oc.db` 的 OUTBOX。**那张表不存在。** `oc.db` 今天只有 5 张:

```bash
$ grep -rn 'CREATE TABLE' brain-mcp/kernel/oc_store.py
50:CREATE TABLE IF NOT EXISTS workitem (
79:CREATE TABLE IF NOT EXISTS record (
97:CREATE TABLE IF NOT EXISTS work_lease (
111:CREATE TABLE IF NOT EXISTS session (
123:CREATE TABLE IF NOT EXISTS export_state (
```

更要紧的是:**附录 B.2 那 9 个 run 语义函数,除 `claim` 外一个都还没迁。**
`emit_event` / `events_since` / `events_after` / `signal` / `read_signal` / `check_run` /
`active_runs` / `closed_runs` 今天**全部仍在 `kanban_tools.py` 里直接读写 Hermes 的
`task_events` / `tasks`** —— `kanban_tools.py:750` 那行注释自己说得很清楚:
「task_events 本就是 append-only 事件日志,**直接当 outbox**」。

交接单 §2「新增了什么」那张表里也确实没有 OUTBOX。所以阶段 D 的前提
(「run 语义已经在 `oc.db`,只剩混合的 9 个要拆」)**不成立**。

> ❓ **问题 4(最关键)**:两条路,我不替你选 ——
>
> **(a) 事件层先留在 Hermes。** 你 §6.5 写的是「Hermes 不是被删除,是退回**常驻事件入口** + 平级手」,
> 照字面这本来就是设计。那 `board_digest`/`card_observation` 的两段式就是
> 「卡那半读 Backlog + 事件那半仍读 Hermes `task_events`」。
> ⚠️ **代价必须说清**:新落在 Backlog 的卡在 Hermes 里**没有任何事件**,于是 `board_digest` 的
> `recent_events` 对新卡**恒为空**、`card_observation` 的 `cursor` 恒为 `None`。
> 而 `board_digest` 的用途正是「Hermes 每轮从 board 刷新,不信对话记忆里的旧看板」(ADR 0009)——
> 对新卡它会**静默地什么都刷不出来**。这是"不报错但失真"的那类,我不敢自己拍板。
>
> **(b) 本单里就把 OUTBOX 建出来。** 那是新表 + 8 个函数迁移 + 幂等语义,**远超"改 9 个混合函数"的
> 报价**,应该单独立一个 S 阶段,而不是塞进 D。

### 5.2 ★ 卡点 B:混合函数的签名里没有 `holder`,而 `verify` 要它

你给的两段式模板是:

```python
v = work_lease.verify(board, card_id, holder, run_id)
```

但 `work_lease.verify(board, card_id, holder, run_id)` 的第三个参数是**必需**的,而:

```python
def complete(task_id, result, summary=None, expected_run_id=None, board=None, db_path=None):
def block(task_id, reason, expected_run_id=None, board=None, db_path=None):
def unblock(task_id, reason=None, expected_run_id=None, board=None, db_path=None):
def cancel(task_id, board=None, db_path=None):
```

**四个都没有 `holder`**,只有 `expected_run_id`。而 facade 的纪律是「签名逐字对齐」
(`selftest_kanban_facade` 的检查 ①-2 是常驻闸),`complete` 又有 17 个调用点。

现状是:`work_lease` 目前**只有两个生产调用点**,而且都在 `usecases/` 那一层 ——
`pull_next.py:43` 的 `split_and_acquire_multi(cards, holder=hand, …)` 和
`report_work.py:28` 的 `LEASE.release(...)`。**`holder` 在 `usecases/` 那层是有的,在
`kanban_tools` 这层没有**;`card_mailbox.py:162` 也是把 `holder` 当显式入参收的。

> ❓ **问题 5**:写闸放哪一层?三个选项,后果不同 ——
>
> - **(i) 加参数**:给这 4 个加 `holder=None`。最直接,但**破坏签名逐字对齐**,那条常驻闸会红,
>   且 17 个调用点要逐个补 `holder`(交接单 §6.2 的卖点正是「不要去改那 16 个调用方」)。
> - **(ii) 闸上移到 `usecases/`**:在 `report_work` / `pull_next` 里 `verify`,`kanban_tools` 只管写卡。
>   签名不动、调用点不动,**但 `kanban_tools` 就成了一个没有写闸的公开写口** —— 谁绕开 `usecases`
>   直接调 `K.complete` 就绕过了定序,和法则 1「Brain 是唯一写者」是两回事。
> - **(iii) 从 `principal_ctx` 取环境身份**:`kernel/boundary/principal_ctx.py` 有 contextvar。
>   但它装的是 `user`,`hand` 不一定在里面;而 `holder_key` 明说要 `user/hand` 两段
>   (「只用 hand 会把两个人判成同一个 holder」)。要走这条得先确认 `hand` 也进 contextvar。
>
> 我倾向 **(ii) + 在 `kanban_tools` 侧加一道「无 holder 不许写」的 fail-closed**,但这是你的设计权威,不猜。

### 5.3 卡点 C:`attachment_get` —— Backlog **没有** `assets/`

交接单 §3 阶段 D 表里写「Backlog 有 `assets/`,**需先核对够不够用**」。核对了:**1.50.1 没有 `assets/`。**

`backlog task --help` 的子命令只有 `create / list / edit / view / archive / complete / demote`,
**无附件/资产相关子命令**;实际 `init_unit` + 建卡之后的目录长这样:

```
backlog/{tasks, drafts, archive/{tasks,drafts,milestones}, completed,
         milestones, docs, decisions, config.yml, .locks}
```

**没有 `assets/`。** 所以 `attachment_get`(6 个调用点)在新后端下**没有对应物**。
它今天读的是 Hermes `kb.list_attachments()` 给的 `stored_path`。

> ❓ **问题 6**:附件怎么办?(留在 Hermes / OC 自己在 unit 目录下开一个 `attachments/` /
> 本单先不动 `attachment_get` 让它继续走 Hermes)——我倾向第三个,但同样不自己定。

## 6. 阶段 E —— 未动,按你的规则

交接单 §8 风险表:「阶段 E 提前做 = 打断在跑的系统……必须在 C/D 之后」。D 没完,**E 一行没碰**。
`live_boards()` 的 6 处调用方、`kanban_export.py`、`pending.py` 全部原样。

## 7. `hermes-webui` —— 按 §5,一个字没碰

`docker-compose.yml` 的 `hermes-webui` 段未改、容器未停、镜像未动、挂载未动。

⚠️ **但请注意我还没有做端到端验收**(§6 那条「一张真卡端到端跑通」)——因为它要求
「迟到的 complete 被拒」和「关单产出 FINDING 分流清单」,这两件正好压在 §5.1/§5.2 那两个卡点上。
所以**「新卡不出现在 webui 上」这个现象我还没能亲眼确认**,不敢按你 §6 的措辞replay 成"已确认为预期"。
等 D 通了我补一条报告确认。

## 8. 球在你那 —— 六个问题,按要紧程度

| # | 问题 | 挡住什么 |
|---|---|---|
| **4** | OUTBOX:事件层留 Hermes(a)还是本单建表(b)? | `board_digest` · `card_observation`,**D 的大半** |
| **5** | 写闸放哪层:加参数 / 上移 `usecases` / 取 contextvar? | `complete` · `block` · `unblock` · `cancel`,**D 的另一半** |
| **6** | 附件没有落点,怎么办? | `attachment_get` |
| **3** | 那 9 个 slug 板名测试算谁的活、算不算验收条件? | 阶段 C 能不能判"完成" |
| **2** | `hermes_native` 探针 ③ 的 `..` 层数要不要修? | 裸 host 的降级行为判定 |
| **1** | backlog 版本 pin 落在哪份部署清单? | 一个 commit 的事 |

**问题 4 和 5 不解决,阶段 D 无法开写** —— 不是不会写,是会写出两套互相矛盾的定序点,
那正是交接单 §8 说「本单最容易踩的坑」。

日志纪律:本文件无 token/密码/cookie/`.env`,无需打码。
