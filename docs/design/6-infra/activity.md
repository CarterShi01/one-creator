---
doc: design
title: "Activity — 声明的席位现在真的在跑吗"
status: current
domains: [activity]
canon_ref: infra
summary: "Infra 声明期望的席位，Activity 记录实测：谁在哪儿、在做什么，以及哪些目录有真实 agent 活动却还不是 OC 项目。陈旧一律读作 unknown，观测永不成为任何东西的权威。"
last_reconciled: "2026-08-18"
---

# Activity

## 它解决什么问题

[`infra.md`](infra.md) 把期望状态声明成一张图：有哪几台机器、哪几个执行席位。
但一张期望表答不了两个每天都在问的问题：**这些席位此刻真的在跑吗、在做什么**，
以及**我在哪些目录里干着活，而那些目录根本没进过 OC**。

两个问题的答案都是**观测**，而观测在这个系统里此前没有主人：
容器归 compose、定时归 crontab、卡归 Backlog，而"某台机上某只手正在动"谁都不拥有。
没有主人的事实的下场是它只存在于人的印象里。

Activity 就是这个主人。一句话：**Infra 说应该有什么，Activity 说它们实际在干什么。**

## 三条不可破的性质

**观测永不成为权威。** 卡的状态在 [Backlog](../glossary.md#backlog)，租约在 `work_lease`，项目声明在 `project/core/`。
这里每一行都只是"某台机在某个时刻自报的一次观测"。

**陈旧是 unknown，不是 offline。** `activity/api.py:118` 的判定给出三态。
"没听到它说话"和"它没在干活"是两个不同的断言，而只有后者能据以行动——
把前者画成后者，会让人去重启一台其实好好的机器。

**它不创建任何业务对象。** 域里四个操作没有一个能建出 [Project](../glossary.md#project)/[Goal](../glossary.md#goal)/[WorkItem](../glossary.md#workitem)
（`activity/activity-ops/validate.py` 逐条守）。候选变成项目要走 project 自己
要人确认的写口。

## 两个对象，按谁有资格说话切

| 对象 | 拥有什么 | 谁写 |
|---|---|---|
| `AgentNode` | 一个执行席位的在场 | 那个席位自己 |
| `MachineActivity` | 一台机的会话清单 + 人的 dismissal 台账 | 机器写清单，人写台账 |

**都不带 `revision`**（`activity/model.py:10` 起）。这是刻意的：在场是有 TTL 的一次性遥测，
两次心跳不是需要仲裁的冲突——后到的就是答案。给它套 CAS 只会逼探针在每次打点前先读一次，
换不到任何被保护的东西。声明类公民（project/goal/workitem）的 CAS 一动不动。

**一台机的会话清单是整体替换的**，而 dismissal 只增。判据是谁有资格说：
机器是自己磁盘的唯一权威，所以全量上报既幂等又自愈——删掉的会话文件自然不再出现；
而"这个目录不会变成项目"是人的决定，机器碰不到它。

**`projects` 与 `project` 永不合并。** 前者是 [Runner](../glossary.md#runner) 的允许清单（派卡预过滤读它），
后者是交互席位此刻所在的项目。把前者读成"正在做什么"是这份数据最容易犯的错，
所以它们是两个字段、两个名字。

## 在场是派卡的输入，但判据不在派卡那边

`brain-mcp/domains/work/runner_routing.py:50` 只做属于 work 的那半：角色层级、板策略、
"该不该是我这台领"。**"这个席位能不能用"（够不够新鲜、健不健康、有没有余量）
是在场自己的判据**，由 `activity/api.py:167` 给出，派卡向它要已经过筛的席位。

一条规则两份实现必然漂，而漂了之后的表现是 Runner 要么被饿死、要么拿到跑不了的卡。

**交互席位在两处都被拒**：在场层永不把它报成可调度（`capacity` 恒为 0，模型上有不变式），
派卡再按 `kind` 拒一次。这里唯一"派错了撤不回来"的失败是把无人值守的活丢进人正在用的会话，
所以它是这份设计里唯一刻意的冗余。

**在场读不到 ≠ 没有可用席位。** 端口未注入或读取失败时派卡整体停下并如实报
`presence_unavailable`——看不见和看见了没有，只有前者该让整条派发停摆。

## 观测怎么来：一个只读探针

每台装了手的机器上有一份 stdlib-only 的探针（`activity/probe/__main__.py`），
它只做两件事、且都只读：

- **在场**：会话钩子在启动时打一拍，60 秒内不重复。这一句放在钩子的活卡 gate **之前**——
  gate 在"板上没有活卡"时静默退出，而最该被看见的恰恰是那类会话：人正在探索、还没有卡。
- **会话痕迹**：每天一次，只读每个会话文件的首尾加 `stat`。实测一台机 211 个文件 / 122 MB，
  整文件读会把探针变成一个人们要关掉的东西。

**失败一律静默 exit 0**，缓冲进有上限的 outbox，下次成功时先补发。
观测绝不能弄坏被观测的工作。

**归属只认锚。** 目录属于哪个项目由 `.oc/project` 读出（复用 [Distribution](../glossary.md#distribution) 已经装在
每台机上的那份策略），不猜目录名、不看 git remote——猜错会把一个会话绑到别的项目的状态上。

## 候选是一次差集

```
观测到有活动的工作目录
  − 有 .oc/project 锚的
  − 人已经明确拒绝过的
  = 候选
```

与 [`infra.md`](infra.md) 里"`produces` 减去现状"是同一个惯用法，换一组集合而已。
差集每次重算，所以不会像一张存起来的待办清单那样漂——接入了或拒绝了，它自己就消失。

**同一个会话合法地横跨多个文件**（真实数据：一台机 280 个会话里有 12 个），
所以域侧归并而不是拒收；OC 自己的 per-card 执行副本占观测总量约九成，
按 `activity/core/scan.yaml` 的清单在服务端滤掉——否则真实目录会被挤出一份有上限的文档。

**会话正文不进 OC。** 唯一例外是候选目录最近一次会话的首句人类输入（≤200 字），
因为一个人面对两条绝对路径无从判断；已接入项目的行一个字都不取，模型上有不变式守着。

## 谁在看着这个看着别人的东西

`activity/governance/doctor.py` 报四种缺口，每一种否则完全不可见：
声明了却从没上报过的席位（装完就坏了，系统别处不会注意到）、上报了却没被声明的席位、
扫描过期的机器（候选清单悄悄冻住，"没有新东西"开始等于"没人看过"）、以及积压的候选。
它只报不修——每一条的补救都在另一台机器上，由人执行。

## 它不拥有什么

不拥有席位与机器的声明（那是 [`infra.md`](infra.md)）、不拥有卡与租约（那是
[`../2-citizens/workitem.md`](../2-citizens/workitem.md)）、不拥有项目声明（那是
[`../2-citizens/project.md`](../2-citizens/project.md)）、不拥有角色放置（那是
[`../2-citizens/team.md`](../2-citizens/team.md)）。它引用这四者，一份都不复制。

它也**不是 `infra/` 的一部分**：那一枝的定义性约束是零写口、纯声明、"这里的东西都有别的权威"，
而观测有真写入、有保留期、有陈旧度。混进去会毁掉 infra 最值钱的那条清晰性——
没有断言就是没人看着，缺口能被数出来。

实现锚点：`oc_app/capabilities/activity/role.py:45`、
`oc_app/modules/activity/application/service.py:10`、
`oc_app/modules/activity/adapters/objectdb_repository.py:14`、`oc_app/tests/check_activity_domain.py:1`。
