---
id: "0036"
title: "workflow 失败回流走 reflux/lark,不接 Hermes 原生 cron 回调"
status: accepted
date: 2026-06-20
deciders: [founder, architect]
consulted: [dev]
informed: [qa, devops]
tags: [architecture, workflow, reflux, lark, observability, anti-corruption]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "Sprint 4.P0 — Loop 增强复用度盘点接缝裁决"
trigger: "Loop 增强 plan 复用度盘点:Explore 实证 workflows/SCHEMA.md / workflow.py 0 个 on_failure 字段命中;P0 接缝裁决"
supersedes: null
superseded_by: null
depends_on: ["0009", "0018", "0019", "0021", "0033"]
related_to: ["0008", "0010"]
kanban: ""
---

# 0036. workflow 失败回流走 reflux/lark,不接 Hermes 原生 cron 回调

> **Y-statement**:在 Sprint 4 Loop 增强 plan 复用度盘点的 context 下,面对"workflow 跑挂了创始人怎么知道、教训怎么沉淀"的接缝问题,我们决定**workflow.yaml 故意不声明 `on_failure` 字段、不接 Hermes 原生 cron 失败回调**,改让失败信号经 **bridge 自动 deposit(Sprint 3.C)→ reflux pending → weekly reflect 沉成 role-private skill(ADR 0021)** + **lark_notify 实时推送(ADR 0018,零 token)** 两路覆盖。放弃"对每条失败路径都接 vendor cron callback"。以达成**单一通知通道、单一学习闭环、零 vendor 耦合**,接受**失败 telemetry 不进 Hermes 原生 dispatcher 自身的事件流**。

## Context and Problem Statement

Loop 增强 plan(`loop-hermes-oc-hermes-hand-agile-scott.md`)在复用度盘点阶段提出"P0 真接缝":`workflows/SCHEMA.md` 与 `workflows/scripts/workflow.py` 是否声明 `on_failure` 字段,是否接到 Hermes 原生 cron 失败回调通道。

**Explore 实证**(2026-06-20):
- `grep -n "on_failure\|on_fail" workflows/SCHEMA.md workflows/scripts/workflow.py workflows/*.yaml` → **0 命中**
- workflow 引擎当前职责限于:声明式 DAG 模板(yaml)→ 实例化拓扑序 → 写卡 → 由 Hermes 原生编排链消费
- 失败发生时,卡转 blocked/failed → outbox 事件 → Hermes chat 读 board 决定怎么 reroute。但**创始人不主动看 webui 就不知道**;workflow.yaml 也没有任何"on_failure: notify/retry/escalate"声明

P0 是真接缝,但**不是缺一个 callback,而是缺"失败通知 + 失败学习"两条通道是否需要**。

## Decision Drivers

- **单一通知通道**:创始人接收 OC 实时通知统一走 lark(ADR 0018 已确立"飞书 = 零 token 通道"),避免多条通知路径并存
- **单一学习闭环**:失败教训沉淀统一走 reflux(ADR 0021 reflux v2 = 学习平面回流回脑),避免多条学习路径并存
- **零 vendor 耦合**:接 Hermes 原生 cron 失败回调 = 让 OC 失败处理路径依赖 vendor 实现细节,撞 ADR 0033 反腐层
- **glue-only**:能用现有 reflux + lark 覆盖的事,不造第三条路

## Considered Options

| 选项 | 通知 | 学习 | vendor 耦合 | 风险 |
|---|---|---|---|---|
| **A·失败 → reflux + lark(选中)** | lark_notify(实时)| reflux deposit → reflect(每周)| 零 | 需 bridge 端真捕到失败信号 |
| B·workflow.yaml 加 on_failure 字段 + cron 回调 | 自建 | 自建 | 高(接 Hermes cron 内部 API)| 接缝难维护;Hermes 升级风险 |
| C·什么都不接,创始人主动看 webui | 无 | 无 | 零 | 失败长时间无感知,教训不沉淀 |
| D·webhook 注册到 Hermes outbox | 中 | 自建 | 中 | 第三条通道,违 glue-only |

## Decision Outcome

**选 A**。具体接法:

1. **bridge 自动 deposit 失败**(Sprint 3.C 已落地,`brain-mcp/bridge.py:90` 周边):
   - `tick()` 收到 `sig in (blocked, failed)` 时,自动调 `reflux.deposit(content=f"[{kind}] {reason}", role=assignee)`
   - 免手自觉(以前 advisory hook,不强制);失败绝不阻塞 bridge 关 run(reflux 异常静默吞)
   - 落 `hermes-home/projects/<slug>/memory.md`(git-backed)+ `.reflux/pending.md` 排队周反思
2. **lark_notify 实时通知**(ADR 0018 已建,零 token):
   - 业务自动化 workflow 失败:`housekeeping.sweep_runaway_cards` / `sweep_mcp_health` 发现挂掉时 lark 推
   - 系统自动化失败(cron workflow 跑挂):housekeeping 周期扫到长时间 blocked 卡时 lark 推
3. **workflow.yaml SCHEMA 不加 on_failure 字段**:声明显式失败处理 = 增 schema 表面 + 增 workflow.py 复杂度,**无收益**(reflux/lark 已覆盖)

**反向声明**:任何"按理应该接 Hermes 原生 cron 失败回调"的 PR 必须先废止本 ADR。任何"workflow.yaml 加 on_failure 字段"的 PR 必须先废止本 ADR。

## Consequences

- ✓ **失败通知零 token**:lark 走 tenant_access_token + IM API,不烧 LLM 配额(参 ADR 0018 验证)
- ✓ **失败学习自动**:bridge 自动 deposit,免手自觉(命题 1 残留点之一,Sprint 3.C 解掉)
- ✓ **零 vendor 耦合**:workflow.yaml + workflow.py 不引用 Hermes cron 内部 API,vendor 升级零成本
- ✗ **失败 telemetry 不在 Hermes dispatcher 自身事件流**:若以后接 Grafana/Sentry 类 telemetry,需经 outbox 单独 export(可接受,本身就该 OC-side 自控)
- ✗ **跨 workflow 共享失败处理逻辑**没有 schema 层抽象:每个 workflow 的"重试/降级/告警"靠 reflux/lark 两条通道,**不集中**(可接受,真出现需要时再立 ADR)

## Validation

- `brain-mcp/selftest_bridge.py` 已含 `S3.C: blocked → pending.md 被自动写`(2026-06-20 24/24 全过)
- `housekeeping.py` `sweep_runaway_cards` + `sweep_mcp_health` 失败时调 `lark_notify.send_text`(失败静默吞,绝不影响 sweep)
- workflows 中 `0` 个 `on_failure` 字段(grep 已实证)

## Links

- ADR 0009(Hermes-centric orchestration:大脑 chat 是唯一控制写者)
- ADR 0018(mobile-cc-feishu-notify-vs-interactive-remote-drive:零 token 通道)
- ADR 0019(workflow definition layer:声明式 DAG)
- ADR 0021(learning-plane-reflux-to-brain:reflux v2)
- ADR 0033(narrow-hermes-internal-coupling-before-facade:反腐层方向)
- 实施:`brain-mcp/bridge.py`(Sprint 3.C)、`brain-mcp/housekeeping.py`(Sprint 1.A + 4.E)
- 真相源 plan:`/home/claude-user/.claude/plans/loop-hermes-oc-hermes-hand-agile-scott.md`
