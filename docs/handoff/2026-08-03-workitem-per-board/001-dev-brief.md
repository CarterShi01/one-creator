---
ticket: 2026-08-03-workitem-per-board
seq: 001
side: dev
---

# 一个 WorkItem 一块板(ADR 0087 修订)— 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 为什么有这张单

看板粒度从「**一个项目一块**」改成「**一个 WorkItem 一块**」。

Brain 侧的板行为**在开发机上一个字节都没验过** —— 这台机器没有
`brain-mcp/vendor/hermes-agent`,`import hermes_cli` 直接 `ModuleNotFoundError`。
契约层(5 个 selftest)本机全绿,但**真板会不会被建出来、手还能不能取到活,只有核心机知道**。
所以这张单的重点不是"部署",是**验四件事**。

## 🔴 先读:三条已知且已接受的代价

1. **板只增不减。** Hermes **没有删除/归档看板的原语**(全仓 `delete_board|archive_board` 零命中)。
   每个 accept/cancel 的活都会**永久**留下一个 `$HERMES_KANBAN_HOME/wi_*/` 目录。
   本轮的补偿是**让死板退出所有热路径**(见下),磁盘上的目录仍在长。已记入 `docs/TODO.md`。
2. **混合模式是永久的。** 没有跨板搬卡的原语,所以**存量 WorkItem 的 root card 永远留在项目板上**。
   新老两种归属都合法,座舱两条渲染路径都保留。这不是过渡期。
3. **`workitem/api.py` 的板等式被松掉了。** 原来是 `board_ref == 项目板`,现在是
   `board_ref ∈ {自己的板, 项目板}`。**不先松就会把存量 WorkItem 全部冻死**
   (每次 update/accept/cancel 都校验失败)。

## 改了什么(Brain 侧)

| 关注点 | 位置 |
|---|---|
| 板等式松成集合成员 | `workitem/api.py`(板归属校验) |
| 新活用自己的板 `kanban://<wi_id>` | `brain-mcp/native/workitem/workitem_service.py::compile()` |
| **活板集合**(唯一真相) | `brain-mcp/native/workitem/workitem_boards.py`(新)`live_boards()` |
| 四条投影扇出改吃活板 | `brain-mcp/projection/adapters/kanban.py::scan_boards()` |
| **5 分钟 cron 改吃活板** | `brain-mcp/bridge/housekeeping/housekeeping_tick.py::run_all()` |
| 用量账本改吃活板 | `team/materialize/state/oc_usage.py` |
| **手的取活面跨板合并** | `brain-mcp/intent/serve/recall_api.py::_mine_across_boards()` |
| `board_ref` 出境 | `brain-mcp/gate/egress.py::workitem_item()` |

**板不需要显式创建** —— `bind_root()` 里第一次 `kanban().create(board=...)` 会经
`connect()` 自动 provision。没有引入 `kb.create_board`(它也不在
`selftest_hermes_contract` 的契约符号表里)。

## 部署

```bash
cd ~/one-creator && git pull
git rev-parse --short HEAD          # ← 回报里请贴这个
```

Brain 侧是纯 Python,按你平常的方式重启 brain-mcp / 相关容器即可,无 schema 迁移、
无数据回填(存量记录一个字节都不用改)。

## 要验的四件事(这才是重点)

### ① 真板会不会被建出来

```bash
# 新建一个 WorkItem 并绑定 root(走你平常的 workitem_create 路径)
ls "$HERMES_KANBAN_HOME" | grep '^wi_'
```
**期望**:出现一个 `wi_<32位hex>` 目录;该 WorkItem 的 root card 落在它的 `triage` 列。
**要是没出现** → 说明 Hermes 的 `connect()` 不接受下划线开头/含下划线的 slug,
或 slug 校验比 `kanbanBoardRef` 严。**这是本单最可能翻车的地方**,请把报错原样贴回来。

### ② 存量 WorkItem 没被冻死

```bash
# 对一个**已存在**的 WorkItem 做一次 update(改标题即可)
```
**期望**:成功。
**若报 `runtime.board_ref must be the WorkItem's own board or the Project board`** →
说明 ① 的松绑没生效或项目板名对不上,立刻停手回报,**别再动其它存量记录**。

### ③ 手还能不能取到活(最严重的断点)

```bash
# 以打工手身份调 recall_board(view="mine")
```
**期望**:返回的 `cards` 里每张卡带 `board` 字段;`boards_scanned` 列出多块板
(项目板 + 各 `wi_*`)。
**若 `count: 0` 而看板上确实有派给该角色的卡** → 跨板合并没生效,手会拿不到活,
这条必须当场回报。

### ④ 死板有没有退出热路径

```bash
# 找一个已 accepted/canceled 的 WorkItem,确认它的板不在快照里
curl -s localhost:<port>/cockpit/snapshot | jq '[.boards_detail[].board]'
```
**期望**:只出现活 WorkItem 的板 + 项目板;终态活的 `wi_*` 板**不出现**。
顺带看一眼 housekeeping 的日志,确认它 sweep 的板数没有随历史膨胀。

## 回滚

`git revert` 本次 commit 即可,**没有任何持久化改动需要回退**:
- WorkItem 记录没被改写(存量记录本轮一个字节都没动);
- 已经被建出来的 `wi_*` 板会变成孤儿(没人枚举它们),留着不影响运行,
  要清就 `rm -rf $HERMES_KANBAN_HOME/wi_*` —— **但先确认那些活确实已终态**。

## dev 侧已跑过的门

```
brain-mcp selftest(本机无 Hermes,以下全绿):
  selftest_workitem_service / _store / _root / _workitems_projection / _projection_board
  validate_workitems
oc-cockpit:
  tsc(web + panel)0 · oxlint 0 · playwright 160 passed 0 failed
  panel projection smoke 216 过 0 败
  partner 套件 1 failed —— **已验证为既有**(在干净 master 上同样失败,
  是 ChatRail 的 LLM stub 断言,与本改动无关)
```

⚠️ 再说一遍:上面**没有一条**碰到过真的 Hermes 板。①③ 只有你能验。

## 配套

- Cockpit 侧改动在 `oc-cockpit` 的 `work/task-tab-audit` 分支(契约加 `board`、
  partner 可见板集合改从 WorkItem 推导、看板精确/近似两条路)。**部署顺序恒为 core 先。**
- 决策档案:`docs/adr/0087-runs-board-sliced-by-workitem.md`(本轮追加了物理分区那一节)。
