---
doc: product-design
title: "OC Cockpit 产品设计 — WorkItem 业务分辨率 · Card 按需下钻 · 全局意图栏"
status: current
date: 2026-07-31
authority:
  - "one-creator: docs/design/README.md"
  - "one-creator: docs/design/20-modules/modules.md"
  - "one-creator: docs/design/30-interfaces/cockpit.md"
  - "one-creator: docs/design/20-modules/work.md"
  - "one-creator: docs/design/30-interfaces/cockpit.md"
  - "one-creator: docs/adr/0079-cockpit-bot-scoped-function-orchestrator-and-semantic-projection.md"
  - "one-creator: docs/adr/0081-workitem-business-context-hermes-single-task-authority.md"
  - "one-creator: docs/adr/0083-cockpit-hermes-kanban-native-board-surface.md"
---

# OC Cockpit 产品设计

Cockpit 是 OC 在人的吸收上限上的投影与受控动作面。它不持业务或执行真相，不复制 Hermes
WebUI，也不成为第二个规划脑。

## 1. 产品结构

```text
收件箱 Inbox   系统 → 人：现在为什么找我
运行 Runs      WorkItem：一次业务改变是否推进、哪里异常、下一步去哪
记录 Records   已发生：做成、改变、决定了什么
地图 Map       Context 索引：目标 / 项目 / 团队 / 基础设施
```

“问 / 定 / 派 / 控 / 记”是跨页面 Intent Rail 的动作，不做 tab。页面围绕人的生命周期组织；
Area/Goal/Project/Team/Infra 仍是 authority 索引，不被 UI 吞并。

## 2. 运行页对象

运行页的一等对象是 **WorkItem**：一次完整业务改变、Project 级共享 Context、执行约束、正式
Artifact 与整体验收。它不是 A2A Task，也不是 Backlog Card。

每行优先回答：

```text
业务目标 · 状态 · 影响/紧迫/风险 · root graph 摘要 · 当前异常/持球者 · 下一动作 · 证据
```

WorkItem 只带 `runtime.root_card_ref`。成员 Card、依赖图和 Run 不复制进业务 authority；Panel 从
Brain 的 metadata-only projection 构造 WorkItem 视图，保持 `null`（未知）、`[]`（已知为空）与 `0`
（已知为零）不同义。

## 3. Card 看板面

Board 是 WorkItem 下的执行下钻，不是另一个业务对象列表：

| 读面 | 来源 | 约束 |
|---|---|---|
| graph | `kanban_subgraph` / snapshot graph | metadata-only；root dependency closure |
| card detail | `kanban_card` 按需端点 | body/comments 不进 snapshot、不持久缓存 |
| full DAG/Run history | Hermes WebUI | Cockpit 只给受信 surface ref，不复制编辑器 |

公网动作恰好四个：`comment / complete / block / cancel`。`claim` 会和 dispatcher 抢 run，`sweep`
是 housekeeping，改依赖边等于改执行计划，均不进入人的动作面。

`complete/block` 必须携带 `expected_run_id`。Brain 返回 `stale:true` 时，Web 只刷新并提示，不自动
重试；否则取消/改派后的迟到写会击穿并发保护。

## 4. Intent Rail 与 Bot

Panel 持有有界 BotRun，并把三类 Context 编译给 provider：

- 当前 view/selection 与已 scope 的 snapshot；
- Semantic Catalog 检索出的少量概念/页面/动作卡；
- Brain `tools/list` 与本地 Registry 的交集。

模型一次只发一个严格 JSON Schema tool call。写动作先生成 preview，等待人确认后才执行；Web tool
暂停等待 Observation。动态正文只存在于当前 prompt，terminal compaction 删除 body-bearing 状态，
durable provenance 只留成功 tool refs 和 metadata。

Bot 不是 Founder 全控制面的透传。Panel 只连 cockpit-bot `:8933`，Gateway 只连 Founder `:8932`；
Brain 再按 principal/role 做最终 authority 判定。

## 5. Context 与 Records

- Snapshot 恒 metadata-only；Card body、Memory、Artifact 正文按需读取。
- Project/WorkItem owner Resources 受 Project exposure、principal scope 与整轮 byte budget 约束。
- Records 只保存 actor/outcome/target/evidence refs，不复制回答、Card body、Memory 或 Artifact 正文。
- WorkItem accepted receipt 是业务闭环，不等同于某一张 Card completed。

## 6. Partner 分辨率

Partner 的 Project 可见性在服务端裁剪，Web 不承担安全边界。不可见对象与不存在对象不泄漏差异；
Card detail 只允许属于可见 WorkItem root closure 的目标。Partner 可见动作由 Brain surface 决定，不能
借 Founder endpoint 或前端隐藏按钮绕过。

## 7. 不变量

1. Cockpit 不持 WorkItem/Card/Run/Record 的第二份 authority。
2. 本地 Task/DAG/Run 只来自 Hermes；冻结 A2A Task contract/adapter 已删除。
3. WorkItem 与 Card graph 正交：业务整体验收不由单卡状态替代。
4. 正文按需、瞬时、受预算；快照与 durable provenance 不含正文。
5. UI Effect 只能来自闭集，opaque key 不让模型合成。
6. 未知、空、零和源失败在契约与界面上保持可区分。
