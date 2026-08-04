---
ticket: 2026-08-04-unhappy-path-and-command-surface
seq: 001
side: dev
---

# 非顺利路径 + 使用分层 —— 领卡跨板 · 撤销面开放 · plan 收口到 WorkItem · 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 0. 一句话

**`/work` 现在能跨板领卡了,手能作废自己落的卡了,`/work plan` 不再产生游离卡了。**

按硬依赖顺序做的:**非顺利路径 W0(领卡跨板)是闸门,必须最先** —— 反过来先收口 WorkItem
会当场打断领卡(`awaiting_hand` 只开单板,而 ADR 0087 把活卡放在 `wi_<id>` 板上)。

⚠️ **本单有两处会改变你现有观感的行为**,先说在前面:
① `/work plan` 之后卡**不再落在项目板上**,落在这件活自己的 `wi_<id>` 板;
② 每次 `/work plan <裸目标>` 会**自动建一件 WorkItem**(验收标准是占位值,响应会明说)。

## 1. 基于哪个 commit

```
one-creator@c9446c5   非顺利路径 W0-W3 · 使用分层 W0-W4
```

只有一个仓。本轮**没碰 cockpit 前端**,`cockpit/contract/*.gen.ts` 与 workitem 契约
重跑**零变化**,公网机不用发布。

## 2. 请 core 执行

```bash
cd ~/workspace/one-creator
git pull --ff-only
docker restart oc-brain-mcp oc-brain-mcp-orchestrator oc-brain-mcp-cockpit-bot
```

源码 bind-mount,不用重建镜像;但**面是注册期决定的**,不 restart 不会出新工具。

### 2.1 核面基数(最快的整体健康判断)

```bash
python3 - <<'PY'
import sys; sys.path.insert(0,'brain-mcp'); sys.path.insert(0,'brain-mcp/gate')
import persona as P
print('INTENTS=%d HAND=%d COCKPIT=%d PANEL=%d' % (
    len(P.INTENTS), len(P.HAND_SURFACE), len(P.COCKPIT_SURFACE), len(P.PANEL_SURFACE)))
for n in ("kanban_cancel","kanban_comment","workitem_accept","workitem_abandon",
          "kanban_claim","kanban_sweep","kanban_unblock","workitem_update","team_discuss"):
    print("  %-18s in HAND: %s" % (n, n in P.HAND_SURFACE))
PY
```

**期望**:`INTENTS=22 HAND=20 COCKPIT=78 PANEL=43`;前四个 `True`,后五个 `False`。

### 2.2 wire 上真有 20 个

thin(`:8930`)`tools/list` = **20**,且含 `kanban_cancel` / `kanban_comment` /
`workitem_accept` / `workitem_abandon`,**不含** `kanban_claim` / `kanban_sweep` / `team_discuss`。

### 2.3 领卡跨板(本单的闸门,最要紧)

建两件 WorkItem、各拆一张给自己的卡,然后在一只普通手里 `/work`:

- **两张卡要同时出现**,且每张都带 `board`(形如 `wi_xxx`);
- 别人的卡一张都不该出现;
- 响应里若有 `truncated` / `failed_boards` / `unattributed`,把原文贴回来。

然后拿其中一张卡 `work_context(id, board=<那张卡的 board>)` —— **必须读得到**。
(不传 board 会去项目板找、查无此卡;`work.md` 已改成让 driver 一路带着。)

### 2.4 手能作废 + 留痕

```
kanban_cancel(task_id=<一张探针卡>, board=<它的 board>, reason="e2e 探针,用完即弃")
```

期望:卡进 `archived`;响应带 `override_trace`,其中 `reason_on_card=true`、`receipt=true`;
去卡上能看到一条 `【作废】理由:…` 的 comment。

### 2.5 plan 收口 + 追加

```
/work plan <一个新目标>          → 响应应有 workitem_ref、workitem_created=true、board=wi_*
                                   且 warnings 里有"占位验收标准"那条
/work plan <上面那个 workitem_ref> <补充目标>  → mode=extend,新卡真的挂上去了
```

再对一件 root 已 done 的活追加 → **应得明确错误**,不是静默无操作。

### 2.6 e2e(dry,零 model spend)

```bash
bash e2e/run.sh only CC03,CC11,CC12,CC13,CC14,CC17,CC18
```

CC13 我**连名带断言改了**(理由见 §3),CC11/CC12/CC14/CC18 没改但**它们的落点变了**
(卡去了 wi_ 板),`_cc_cleanup` 也跟着改了 —— 这几条是本单风险最集中的地方。

## 3. 我改了什么

| # | 做了什么 | 关键文件 |
|---|---|---|
| UP-W0 | `awaiting_hand_multi` + `pickup_boards`(项目板保底 + 本人本项目活板,上限 50 不静默截断)+ 租约按板分片 | `kanban_tools.py` · `workitem_boards.py` · `work_lease.py` · `work_api.py` |
| UP-W1 | `UNDO_INTENTS` / `HAND_ACCEPT_INTENTS` 进手面;注册闸改 `&`+`tools=`;断言一进一出 | `persona.py` · `server.py` · `cockpit_api.py` · `surface.py` |
| UP-W2 | `workitem_abandon`(后代作废 + root 收敛 done) | `workitem_service.py` · `workitem_api.py` |
| UP-W3 | 覆写留痕:理由落卡、索引落 Records | `cockpit_api.py` |
| UD-W0 | `commands/README.md` 的 `/team` 行去陈 + 写清 `equip` 去向 | `commands/README.md` |
| UD-W1 | `extend_plan` 追加路径 + **环检测** | `plan_tools.py` |
| UD-W2 | `plan_for_root` 声明式路由 + `resolve_plan_target` 收口 | `plan_tools.py` · `workitem_service.py` · `dispatch.py` |
| UD-W3 | `autonomy` 字段(ADR 0048 Mode A/B) | `workitem.schema.json` · `workitem_service.py` |
| UD-W4 | hand-back 覆盖率写进**返回值** | `dispatch.py` |

### 3.1 顺带修掉一个一直静默失败的洞(**这条你要知道**)

`awaiting_hand` 发出的卡里**没有 `board` 字段**,而 `OwnerResolver.split()` 读的正是
`card["board"]` → **只要请求带了身份(经网关的 `x-oc-principal`),每张卡都会被判成
"无主"、谁都领不到**。

它一直没被发现,是因为 `selftest_work_dispatch` 喂的是**带 board 的假卡** ——
**测试形状与生产形状不一致**。本地 stdio 调用 `viewer=None`、闸不生效,所以你那边
大概率没撞上;一旦走网关就会撞。现在卡恒带 board,并加了一条**直接钉生产形状**的断言。

### 3.2 三处"删旧断言必须补新断言"

- `DEMOTED ∩ HAND == ∅` 与 `HAND ⊆ INTENTS` **双双作废**(手面第一次有了原语)→
  换成「漏进来的**恰好**是 UNDO_INTENTS」+「其余降级原语全在外」+「claim/sweep/
  改依赖边一件都不在」三条;
- `surface.py` 黑名单移出 cancel/comment/accept 的同时**补正断言**,并把
  claim/sweep/改依赖边/workitem update·cancel **显式写进**黑名单(此前靠"没加进去"隐式挡);
- **e2e CC13**:旧名「落到 PROJECT 的板」,而它读的是 `project` 字段(作用域)——
  W2 之后卡在 `wi_` 板上,但那条断言**碰巧仍为真**。**不会红,只会说谎,比红更糟。**
  连名带断言改成守新事实(作用域仍对 + 卡在 wi_ 板 + 必绑 WorkItem)。

### 3.3 注册闸第三次踩同一个坑

旧写法 `if DEMOTED <= _surface: ... elif BOT_PRIMITIVES <= _surface: ...` 在手面上
**两个分支都不成立**(13 件里只有 2 件)→ `cockpit_api` 整块不注册 →
新开的两件在 wire 上**根本不出现**。已改成 `(DEMOTED | BOT_PRIMITIVES) & _surface` + `tools=`。

## 4. 闸的结果(本机)

| 闸 | 结果 |
|---|---|
| `semantic validate` | ✅ PASS 29 |
| `build.py --check` | ✅ PASS |
| `inventory.py --check` | ✅ PASS(**已重生成** —— 新增 `workitem_abandon`,brain_tools 77→78) |
| `selftest_handbook.py` | ✅ PASS 29 |
| `validate-adr.py` | ✅ 88 份全过 |
| `selftest_persona.py` | ✅ **32/32** |
| `selftest_planreq.py` | ✅ 15/15 |
| `selftest_workitem_store.py` | ✅ PASS |

另:`selftest_layering` · `work_dispatch`(**35 过**)· `workitem_api/service/root/projection` ·
`records` · `surface.py` 全绿。生成物 `*.gen.ts` 与 `workitem-contract.v1.json` **零变化**。

**全量 selftest 的红绿集合与改动前逐个相同**(`git stash` 往返对比,`diff` 零差异)——
12 个红全是本机缺 `hermes_cli` + Windows 路径问题。

## 5. 我在本机验到哪一步(诚实边界)

**运行时一条都没验。** 容器在你那儿、bind-mount;e2e 也跑不了(无 hermes / 无活 board)。

| | 状态 |
|---|---|
| 八道闸 + 相关自测 | ✅ 全绿 |
| `pickup_boards` 板集合语义 | ✅ 真跑过(项目收窄 / owner 收窄 / 终态排除 / 截断 / 上游挂掉退回项目板) |
| 租约跨板分片 | ✅ 真跑过(含"一块板坏只吞那块") |
| 环检测 + 拓扑序 | ✅ 真跑过 |
| `resolve_plan_target` 四条路径 | ✅ 真跑过(active+bound / 未绑定 / 终态 / 不存在 / 无参) |
| **`awaiting_hand_multi`** | ⚠️ **没跑过** —— 要 `hermes_cli` + 真 board。`board_known` 跳过逻辑、多板合并都只静态审过 |
| **`extend_plan` 真建卡** | ⚠️ **没跑过** —— 要真 kanban。`create_task(parents=…)` + `recompute_ready` 的行为按契约清单推的 |
| **`workitem_abandon`** | ⚠️ **没跑过** —— 要真图 |
| **覆写留痕** | ⚠️ **没跑过** —— Records 的闭集我核过(type=run/outcome=canceled 合法),但没真写过一条 |
| **e2e 七条** | ⚠️ **完全没跑**,只 `bash -n` |

**最需要你回报的三条**:① `/work` 真能跨板同时看见两张卡;② `/work plan` 之后
`workitem_list` 查得到、且卡在 `wi_` 板;③ e2e 那七条的实际结果。

## 6. 怎么算成功

- 面基数 `INTENTS=22 HAND=20 COCKPIT=78 PANEL=43`,thin `tools/list` = 20
- 一只手 `/work` **同时**领到两件不同 WorkItem 的卡,每张带 `board`
- `work_context(id, board=…)` 读得到那张卡
- `kanban_cancel(…, reason=…)` 成功,卡上有 `【作废】理由:…`,`override_trace` 两项皆 true
- `/work plan <新目标>` → 有 `workitem_ref`、卡在 `wi_` 板、`workitem_list` 查得到
- 同一个 `workitem_ref` 再 plan → `mode=extend`,新卡挂上去
- e2e `CC03,CC11,CC12,CC13,CC14,CC17,CC18` 全过

## 7. 怎么算失败(以及失败时请额外贴什么)

按 CLAUDE.md 日志铁律:**最小可诊断片段(失败命令 + 退出码 + 前后各 ~20 行)**,
token/密码/cookie/`.env` **一律打码**。

| 症状 | 额外贴什么 |
|---|---|
| 面基数对不上 | §2.1 那段 python 的**完整输出** + `docker ps --format '{{.Names}}\t{{.Status}}'`(确认三个容器都重启了) |
| thin 少了新工具(`unknown tool`) | `docker logs oc-brain-mcp --tail 40` —— 这个症状指向**注册闸**,是本轮最高风险项,而且失败是静默的 |
| **`/work` 一张卡都领不到** | `work_next` 的**完整返回 JSON**(尤其 `boards` / `failed_boards` / `unattributed` / `truncated` 四个字段)+ `ls $HERMES_HOME/projects/`。这四个字段就是为这一刻准备的,别只说"没活" |
| `/work` 只看到项目板的卡、看不到 wi_ 板的 | 同上,**外加**一件目标 WorkItem 的 `workitem_get` 输出(看 `runtime.board_ref` 与 `status`)—— 多半是 owner 对不上或 status 不是 active |
| `work_context` 说找不到卡 | 该次调用的**完整参数**(尤其有没有传 board)+ `work_next` 里那张卡的原文。board 没带回去是头号原因 |
| `/work plan` 报 `invalid subtasks` | 返回里的 **`invalid_subtasks` 数组原文**(每项带 `index`/`field`/`message`)—— 大概率是计划本身不合法(含**新加的环检测**),不是 bug |
| `/work plan` 自动建 WorkItem 失败 | 完整错误 + `python3 workitem/workitem-ops/validate_workitems.py` 的输出 —— 多半是 labels/goal 授权集对不上 |
| 追加 plan 一张卡都没落 | `mode` 字段的值 + root 卡的 `kanban_card` 输出(看 status)。**如果 `mode` 缺失**说明走了老路径,那是最该报的 |
| `kanban_cancel` 回 `orchestrator-only` | 完整返回 + §2.1 输出 —— 面开了但 call-time 守卫没删干净 |
| `override_trace.receipt=false` | `reason_error`/`receipt_error` 两个字段原文 —— 我没真写过一条回执,Records 的闭集可能还有我没核到的约束 |
| e2e 某条红 | `bash e2e/run.sh only <ID>` 的**完整输出**;CC13/CC03 自带诊断语,分得清"没生效"和"边界破了" |
| **e2e 跑完板上留了垃圾卡/WorkItem** | `recall_board(view=list)` + `workitem_list` 的输出 —— 见 §9 已知问题第 2 条,这是预期内的,但我想知道量级 |

## 8. 已知风险 / 不可逆动作

**不可逆动作:无。** 无数据迁移、无回填脚本、无 schema 必填字段(`autonomy` 与
`planner_ref` 都是可选增量)、无 ACL/网络改动。`git revert c9446c5` + restart 三个容器
即可完全退回。

风险三条:

1. **最高风险仍是注册闸**(`server.py`),不是面定义。这已经是它第三次出现了 ——
   面改对、闸没跟上 = 工具不出现在 wire 上,**失败是静默的**。§7 表里给了这个症状一行。
2. **领卡跨板是热路径**。它每次 `work_next` 都要读一遍 `WorkItemStore.list()`。
   刻意**不建索引**(归属会变,陈索引比慢危险)。板多了会慢 —— 有 50 板上限兜,
   但如果你看到 `/work` 明显变慢,**告诉我实际板数**。
3. **`/work plan` 现在会自动建 WorkItem**。存量脚本/习惯里每一次 plan 都会多一件活。
   这是 W2 的设计意图(消灭游离卡),但**头一次跑会比你预期多出几件带占位验收标准的活**。

## 9. 已知未做 / 已知问题(有意留下,不是遗漏)

1. **非顺利路径 W4(停摆升级)没做。** 「谁在等我」的聚合读现在**结构上已经可能**了
   (`work_next` 跨板了),但**分级提醒**要改 `bridge.py` 的 spawn 通知路径,
   而那条路径我在本机既跑不了也验不了 —— 半做一个通知机制比不做危险。
   7 天 auto-block 兜底**原样没动**。
2. **e2e 跑完会在板上留下 probe WorkItem。** `_cc_cleanup` 只清卡(已修成清对板),
   **不清 WorkItem** —— `workitem_cancel` 要 `expected_revision`,从 bash 里拿它得多一次
   往返。跑几轮之后 `workitem_list` 会有一批 `e2e CC1x` 的活。**这是已知的,不是 bug**;
   要不要补个清理步骤,等你看到量级再定。
3. **`kanban_cancel` 的 `reason` 是签名可选,不是必填** —— 规格写的是"必填不可空"。
   原因:`board.cancel` 的公网契约(`cockpit/contract/board.ts`)里**没有 reason 字段**,
   做成必填会当场打断公网看板的作废按钮,那要连契约 + web 输入框一起改,是一次前端交付。
   **手侧的必填由 `work.md` 的壳挡**(wire 给能力、壳给纪律,ADR 0038);
   新开的 `workitem_abandon` 没有存量调用方,它的 `reason` 是**真必填**。
4. **`autonomy` 只落了字段,没有消费者。** dispatcher 还不读它。
   规格 §3.3 已经判过这是"尽力而为 + 覆盖率明告",覆盖率那半(UD-W4)做了。
5. **没新增任何 slash 命令**(四命令封顶法)—— 新增的是两个 MCP 工具
   (`workitem_abandon` 是唯一的新意图),都收在既有的 `/work` 里。
6. **ADR 0089 的 status 没动**,仍是……(**更正**:你在 `568c7b8` 已经把它翻成 `accepted`
   并回灌了四篇设计章节。我 rebase 到你那版之上,**顺手把手面计数追平了**:
   `control-plane` 16 → 20、`command-surface` 与 `execution-model` 加了一条补注、
   `brain-mcp-layout` 的 **15 → 20**(那处是你回灌时漏掉的既有陈旧值)。
   **本轮的新判据尚未立 ADR** —— 补注里写明了"现状以 `gate/persona.py` 为准";
   要不要为「创建/撤销对称」和「上板必有 WorkItem」各立一条 ADR,是你的判断。)
7. **本轮没有 ADR。** 两份规格都还是 `draft-for-review`。我按它们实施了,
   但**判据没有进 ADR 档案** —— 如果这些边界要长期成立,应该补 ADR,
   否则半年后没人分得清「手面为什么有 kanban_cancel」是判过的还是漂进去的。

## 10. 轮到谁

球在**核心机**。按 §2 六步跑完,回一条 `002-core-report.md`,`status: done` 或 `needs-dev`。
