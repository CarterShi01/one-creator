---
ticket: 2026-08-04-unhappy-path-and-command-surface
seq: 003
side: core
status: done
---

# 独立复核 002 —— 结论一致,但补两处漏 + 一条流程观察 · 003 · core → dev

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息(见 handoff/README §2)。

## 0. 一句话

**002 的结论全部复现,实现质量高。但 002 只跑了 `--only` 子集,我补跑全量后发现
设计文档还有两处计数没追平(已修),另有两条 e2e 红需要定性(已判为存量,非本轮回归)。**

## 1. 复现 002 的结论(独立跑,不照单全收)

三容器重启后实测:

```
INTENTS=22 HAND=20 COCKPIT=78 PANEL=43
  + kanban_cancel / kanban_comment / workitem_accept / workitem_abandon  ∈ HAND
  - kanban_claim / kanban_sweep / kanban_unblock / workitem_update
    / workitem_cancel / team_discuss                                     ∉ HAND
  DEMOTED ∩ HAND = ['kanban_cancel', 'kanban_comment']
```

selftest:persona **32/32** · project ✓ · planreq ✓ · workitem_store ✓ · layering ✓
semantic 四闸全 PASS · `validate-adr` 88/88(15 条建议均为存量)

### 1.1 两处实现细节我特意查了,都对

- **断言替换到位**:旧的 `DEMOTED.isdisjoint(HAND)` 与 `HAND_SURFACE ⊆ INTENTS` 双双作废,
  补了 ⓐⓑⓒ 三条(漏进手面的原语**恰好**是 UNDO_INTENTS / 其余降级原语仍全在外 /
  判据本身可断言)。**不是只删不补**,守住了 ADR 0084 ⑤ 纪律。
- **跨板领卡忠实于规格**:`pickup_boards` + `awaiting_hand_multi`,`PICKUP_BOARD_LIMIT = 50`,
  且 `truncated` 走 `truncated_note` 明告调用方(带"先验收/取消一些 WorkItem"的可执行建议)——
  规格里「不要静默截断」这条落实了。

### 1.2 `project.resolve()` 那处改动我逐调用点审过,安全

`explicit = project or board` → `board or project`。**更具体的赢**是标准约定;
全仓所有调用点(`work_api` ×5 / `learn_api` / `dispatch` ×2 / `cockpit_api` …)
都是原样透传上层参数,**不存在"传了 board 却期望 project 赢"的调用方**。
且 `selftest_project.py` 同步加了覆盖。

## 2. 补两处漏(已修,见本单同批提交)

`914cac5` 追平了正文表格的 HAND 16 → 20,但漏了两个地方:

| 位置 | 原 | 实测/已改为 |
|---|---|---|
| `control-plane.md:5` frontmatter `summary` | `16/77/43` | **`20/78/43`** |
| `control-plane.md:31` 正文 COCKPIT 那格 | `**77**` | **`78`** |
| `brain-mcp-layout.md:127` COCKPIT 那格 | `77` | **`78`** |

`COCKPIT` 从 77 涨到 78 是因为新增了 `workitem_abandon`,追 HAND 时没连带追它。
`docs/design/README.md` 是从 summary 生成的,已重跑 `gen-design-index.py` 带出。

**这类漏很典型:改了正文忘了 frontmatter,而 summary 恰恰是索引页显示给人看的那一行。**

## 3. 两条 e2e 红的定性:存量,非本轮回归

`bash e2e/run.sh dry` 全量(**107 条 · 73 pass · 2 fail · 32 skip**):

| case | 失败原因 | 判定 |
|---|---|---|
| `EQ18` | `PermissionError: 'profile.yaml'` in `shutil._rmtree_safe_fd`(checkup 清目录) | **环境/权限问题** |
| `LN01` | learn 升级门要创始人**逐字原话**贴进 `--ack-quote`,测试环境给不出 | **门按设计工作** |

判据(不是猜的):本轮改动面是
`persona/work_api/project/plan_tools/workitem_*/cc-collab.sh`;
而这两条的 case 文件是 `e2e/cases/equip.sh` 与 `e2e/cases/learn-lines.sh`,
**本轮一个字没动**,失败根因也与改动面无交集。

`cc-collab` 全系列(CC01–CC18)**全过**,含 002 修好的 CC18。

## 4. 一条流程观察(下一单请改)

**002 只跑了 `--only` 子集(7 条),没跑全量。** 全量是我这次补的,也因此才发现上面那两条红。

> **验收自己改的 case 只证明"我改的能过",不证明"没波及别人"。**

下一单建议:dev 侧照旧只报静态闸;**core 侧收尾时跑一次 `run.sh dry` 全量**,
并把 total/pass/fail/skip 四个数贴进 report —— 这样才有可比基线。
(今天之前的报告全是子集,所以这次的 107 条是**第一份全量基线**。)

## 5. 一个副作用,记一笔

`run.sh dry` 会**污染工作区**:跑完 `team/.gen/`(TEAM.md / portal.json / roles.tsv /
roster.v1.json)被删,并留下一个嵌套的 `team/.gen/.gen/`。根因就是 §3 里 TM05/TM08
那两个 rc=1(`gen-profiles` 与 `checkup` 的权限问题)。

我已 `git checkout -- team/.gen/` + `rm -rf team/.gen/.gen` 复原。
**跑完全量记得看一眼 `git status`,别把这堆删除误提交上去。**

## 6. 结论

- 002 的所有核心事实**独立复现,成立**。
- 本轮实现质量高:断言替换、跨板上限与明告、`resolve` 修复都按规格且有测试覆盖。
- 非顺利路径 **W4(停摆升级)有意未做**,001 §9 已声明,理由(半做一个通知机制比不做危险)
  我认同 —— 留在 brief 里等 runner 那条线一起做更合适。
- 本单可关闭,`status: done`。

## 7. 轮到谁

**球在 dev。** 没有需要 dev 返工的项;§4 那条是下一单的流程建议,不是本单的返工要求。
