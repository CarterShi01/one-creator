# 内/外双环边界契约(v1 简版)

> 形式化全文 + 推理见 **ADR 0008**。本页是给执行器(内环)看的操作速查。
> v1 状态:**先 log/约定、不硬 enforce**。`crosses` 暂由内环自己判;相关的去引力/task-master
> 分解外包/校准埋点(backlog #4/#5/#7)还没讨论清楚,先简单实现。

## 两个环

- **内环** = 你(CC/Codex)在做**一张卡**的 ReAct。你拥有这张卡,做就完了。
- **外环** = OC 的 `reconcile` tick(单写者):从 board 当前状态重导(promote 依赖就绪卡)+ 消费 outbox。**它永不 spawn**;ready 卡靠你 `my_work` 拉。

你**永不直接改 board 结构**(不自己建子卡、不自己改路由、不自己 promote)。你只**投自陈事件**(`report`),外环把事件 reconcile 成结构。

## 表 A — 你每个状态变化 → 去哪

| 你遇到 | crosses | 撞 7 硬门? | 怎么做 | 调什么 |
|---|---|---|---|---|
| 卡内推进(第 k 步) | none | 否 | 内环私有,别写 | —(过程,可丢) |
| 卡级 checkpoint | none | 否 | 留个痕 | `kanban_comment` 或 `report status` |
| 发现新需求·**本卡 scope 内** | none | 否 | **直接做** | —(别上报) |
| 发现新需求·超 scope·同角色同项目 | scope | 否 | 直接做 + 留痕 | `report discovery`(可选) |
| 发现新需求·**需别的角色/手** | role | 否 | 升外环 | `report discovery suggest_role=…` |
| 发现新需求·**跨项目/repo** | project | 否 | 升外环 | `report discovery target_project=…` |
| 撞 blocker(缺凭证 / 等他卡) | * | 否 | 升外环 | `report blocked` |
| 任意动作**撞 7 硬门** | * | **是** | **停,问创始人** | `kanban_block`(永远 HITL) |
| 完成 | — | — | 收尾 | `kanban_complete`(=done 事件) |
| 失败 | — | — | 交回 | `report fail` |

**一句话规则:** 撞硬门 → 永远 `kanban_block`;否则 `crosses==none` 留内环(顶多 checkpoint 留痕);`crosses≥role` 才 `report discovery` 交外环;`done/fail/blocked` 是自陈事件。

`crosses` 阶梯:`none`(本卡 scope 内)< `scope`(超 scope、同角色同项目)< `role`(需别的角色/手)< `project`(跨项目/repo)。**这是"该不该惊动 board"的判据。**

## 表 B — 外环(OC `reconcile`,你一般不用管)

| 事件 kind | OC 动作 |
|---|---|
| `status` | 更新进度,无结构变 |
| `done` | promote 依赖它的卡(= recompute_ready) |
| `fail` | 重路由 / 重试 / 升级人 |
| `blocked` | 标 blocked + 可能 surface 给创始人 |
| `discovery`(role/project) | 建子卡 + 路由(有 `suggest_role` 直接落;没有→`needs_routing` 交互式 Opus 定 → `route_decision`) |
| `gate` | sticky-block,交回创始人 |

## 工具

- `report(card, kind, need?, crosses?, suggest_role?, target_project?, body?)` — 内环投 outbox。
- `reconcile(since_event_id?)` — 外环 tick(OC/便宜①跑;你也可在 session 开头拉一次做 surfacing)。返回 `{promoted, staged, needs_routing, surfaced, cursor}`;`cursor` 下次传回做增量。
- `route_decision(title, role, body?, idem_key?)` — 对 `needs_routing` 给路由裁决,OC 落卡(借脑不交环)。

## 不变量(ADR 0008)
1. **外环单写者 = OC**:状态可多读,控制结构只 OC 写。别让别的脑直接 reconcile。
2. **零 spawn**:外环只重导/落卡/surface,绝不起 worker(无 `claude -p`)。执行=pull。
3. **幂等**:reconcile 可重复跑;discovery 落卡按 event id 去重。
