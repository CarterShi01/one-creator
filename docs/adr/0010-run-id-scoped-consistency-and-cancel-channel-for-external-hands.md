---
id: "0010"
title: "外部手的 run-id 作用域一致性 + cooperative cancel 通道(嫁接 Hermes 已解的 run-id 守卫)"
status: accepted
date: 2026-06-11
deciders: [founder, architect]
consulted: [dev]
informed: [qa]
tags: [architecture, consistency, run-id, kanban, cancel, async-hands, hermes-reuse]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-11 调研 Hermes 原生 chat↔kanban 一致性机制"
trigger: "异步外包给外部手后,'计划中途变 vs 活在飞'怎么不乱;调研发现 Hermes 早用 run-id 守卫解了"
supersedes: null
superseded_by: null
depends_on: ["0008", "0009"]
related_to: ["0002"]
kanban: ""
---

# 0010. 外部手的 run-id 作用域一致性 + cooperative cancel 通道

> **Y-statement**:在"把执行外包给人触发的异步外部手(ADR 0009)后,人会在 chat 里中途改计划,
> 需要'计划变了 vs 活在飞'的一致性"的背景下,我们决定**不自造一致性,直接嫁接 Hermes 已解的
> run-id 守卫**:claim 时创建 run 并回传 `run_id`;手在 complete/report 携带 `expected_run_id`/
> `run_id`(run-scoped);**计划变更走 supersede(archive→关 run)**,任何过期完成被
> `complete_task ... WHERE current_run_id=?` 原子拒绝(无过期写入);并补一条**外部手专属的
> cancel 通道**——板侧 `cancel`(=archive,关 run)+ 手侧 `check_run`(手在内环 checkpoint 轮询,
> 发现 run 被 supersede 即自停)。放弃"自己写一套取消/一致性协议""把在飞的活原地改";以达成跨
> 执行者一致(无重复 done、无幽灵写),接受"archive 让远程手的结果作废但不停其进程,靠 check_run
> cooperative 自停,浪费上限=轮询间隔"。

## Context and Problem Statement

ADR 0009 把执行外包给人触发的异步外部手。随之而来的问题:**你在 chat 里调整方向 / 撤销一个正在跑的
节点,板和在飞的手怎么保持一致?** 调研 Hermes 原生机制(`vendor/hermes-agent`)发现它早已解决,核心是
**run-id 作用域的完成守卫**:

- **claim 即开 run**:`claim_task`(kanban_db.py:2976-3026)ready→running,INSERT 一条 `task_runs`
  拿到 `run_id`,写 `current_run_id`,返回带 `current_run_id` 的 Task。
- **完成守卫**:`complete_task(expected_run_id=…)`(kanban_db.py:3588-3604)
  `UPDATE … WHERE id=? AND status IN(...) AND current_run_id=?`;run 被关/换 → `rowcount=0` → 返回
  False,**过期完成被原子拒绝**。
- **supersede 即关 run**:`archive_task`(4486-4509)关 run(`current_run_id→NULL`)+ recompute 解阻;
  `running` 卡**不可改 body/assignee**(reassign 要先 reclaim,3342;edit 仅 done,3923),
  re-decompose 只接受 `triage`(4362)——**在飞一律不可变,只能 supersede**。

> **唯一与 Hermes 的区别 = 执行者身份**(Hermes worker → 外部手)。一致性机制原样可用——这正是创始人
> 的判断:"running 从 Hermes 执行变成外包异步手,其他 Hermes 都解过,包括一致性。"

唯一净增问题:`_terminate_reclaimed_worker` 只 SIGKILL **host-local** worker(4958),**够不到远程外部手**。

## Decision Drivers

- **不重造轮子**(CLAUDE.md glue-only):一致性接 Hermes 现成。
- **跨执行者正确性**:撤销/改计划后,过期手的完成绝不污染板。
- **远程手可取消**:Hermes 杀不到远程进程,需一条 cooperative 通道。

## Decision Outcome

### 一、run-id 接缝(brain-mcp 薄手层补两处)
1. **claim 回传 `run_id`**(`kanban_tools.claim` → 取 `Task.current_run_id`)——手拿到自己的 run 句柄。
2. **complete/report 携带 run-id**:`complete(expected_run_id=…)` 透传给 `complete_task`(过期→`{stale:true}`,不写);`emit_event(run_id=…)` 让 outbox 事件 run-scoped。

### 二、cancel 通道(两半)
| 半边 | 工具 | 作用 |
|---|---|---|
| **板侧(命令)** | `cancel(task_id)` = `archive_task` | supersede:关 run、解阻依赖;过期完成据此被拒 |
| **手侧(信号)** | `check_run(task_id, run_id)` | 手在内环 checkpoint 轮询;`alive=False`(被 archive/reclaim/re-plan)⇒ **停手** |

→ 撤销在飞的活 = `cancel`(板瞬间一致)+ 手靠 `check_run` 自停。**拉式**(够不到远程手,故 cooperative)。

### 三、沿用 Hermes 纪律
- **在飞不可变**:不原地改在跑的卡,要变就 supersede(archive)+ 新建。
- **重规划=增量 + supersede**,非 mutate。

## Considered Options

| 选项 | 优点 | 缺点 |
|---|---|---|
| **A(选中)嫁接 Hermes run-id 守卫 + cooperative cancel** | 一致性现成、跨执行者正确、最小代码 | archive 不停远程进程(结果作废、进程靠 check_run 自停) |
| B 自写取消/一致性协议(锁、版本号、心跳裁决) | 完全自控 | 重造 Hermes 已有的轮子;更多代码/bug 面 |
| C 允许原地改在飞的卡 | 看似灵活 | spec 在 worker 脚下变;状态撕裂——Hermes 正是为此禁止 |

## Consequences

- **好**:撤销/改计划后,过期外部手的完成被 run-id 守卫原子弹回——**板永远一致,无重复 done / 幽灵写**;远程手有了 cooperative cancel;几乎零新机制(接现成)。
- **坏 / 代价**:`archive` 让远程手的**结果**作废,但**不停其进程**;手靠 `check_run` 在 checkpoint 自停,**浪费上限 = 轮询间隔**(可接受;比自造杀进程通道简单得多)。
- **落地**(本轮已完成):`kanban_tools` 加 `run_id` 回传 / `expected_run_id` 透传 / `emit_event run_id` / `cancel` / `check_run`;`server.py` 加 `kanban_cancel` / `kanban_check`、`kanban_complete(expected_run_id)`、`report(run_id)`、`kanban_claim` 回传 run_id;**selftest_runid 12/12**(过期完成弹回 + cancel 通道 + 板一致 全验)。
- **后续**:外部手(CC kanban-worker 指引)按此用——claim 拿 run_id、checkpoint `check_run`、complete 带 expected_run_id。

## Links

- depends_on: [[0008]](inner/outer + outbox,事件现 run-scoped)、[[0009]](外部手=异步 subagent 的定位)
- related_to: [[0002]](执行在 ②/外部,无 ③)
- 代码:`brain-mcp/kanban_tools.py`、`brain-mcp/server.py`、`brain-mcp/selftest_runid.py`
- Hermes 机制源:`vendor/hermes-agent/hermes_cli/kanban_db.py`(claim 2976、complete 守卫 3588、archive 4486)
