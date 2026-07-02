---
doc: reference
title: "Kanban-worker 执行纪律(#2 草案)— 让'主厨边做边写'自动发生"
status: current
summary: "Kanban-worker 执行纪律(#2 草案)— 让'主厨边做边写'自动发生"
last_reconciled: "2026-07-03"
---

# Kanban-worker 执行纪律(#2 草案)— 让"主厨边做边写"自动发生

> **状态:🟡 草案,待落地。** 这是 ADR 0006「执行回流=主厨边做边写」要的那条**行为约定**:
> 没有它,回流通道(`kanban_claim/comment/complete/block`)有手没规矩——你得每次手把手叫 CC 认领/回写。
> 有了它,CC 接 OC 看板卡时**自动**边做边写,看板自然反映全局态。

## 为什么需要(问题)

ADR 0006 定了:看板是单一共享真相源,CC 执行时回写状态 → 创始人/① 只读即知全局。
但**回写靠 CC 自律**;现在没有任何约定让它这么做。结果:要么你每轮提醒,要么看板与真实进度脱节。
这条纪律把"边做边写"从"靠你提醒"变成"CC 默认行为"。

## 约定(CC 接 OC 看板卡时,必须照此)

1. **认领再做**:动手前先 `kanban_claim`(`ready→running`)——看板立刻显示"在做",且拿到所有权(防并发)。
2. **过程留痕**:关键进展/决策 `kanban_comment`——审计 + 让你/①事后能看懂为什么这么做。
3. **撞门即停**:命中 **7 类硬门**(merge/push 主干 · 删数据 · 花钱 · 对外发送 · 改凭证 · 民族语言/法务 · 改运行栈/上线)或**不可逆/拿不准** → **`kanban_block`(带原因)交回创始人,绝不自动执行**。可先 `governance_check` 自检。
4. **完成回写**:做完 `kanban_complete`(`→done` + 记 result,如 `PR #123`)。**这一步会自动 `recompute_ready` 放行下游卡**(ADR 0006 Q2,已在 `selftest_integration.py` 实证)——所以你只管完成,队列自己往前走。
5. **promote-time 复检门**(补 pending_gated 缺口):当一张卡**由依赖完成而新变 ready**时,先 `governance_check` 它的标题/动作;撞门 → 先 `kanban_block` 再说。因为 prepare 阶段对 todo 卡只能评论留痕、不能 sticky-block(见下"已知缺口")。

## 已知缺口(诚实记)

- **pending_gated → promote 缺口**:plan 阶段撞门但还是 `todo`(有未完依赖)的卡,只能评论留痕、无法 `block_task`(它只作用于 ready/running)。当其依赖完成、它升 `ready` 时,**没有任何东西自动再拦它**。
  - **缓解 = 约定第 5 条**(promote-time 复检)+ `governance_check` 信号仍在(`selftest_integration.py` 已实证:卡升 ready 后 `governance_check` 仍判它撞门)。
  - **彻底解(未来)**:在 `recompute_ready`/promote 处挂一个 hook,把"升 ready 且撞门"的卡自动 `block_task`。属基建改动,另议。

## 怎么落地(两条路,coordinate with ADR 0007)

ADR 0007 正在重设计 team/skill 的"声明→投影"。这条纪律应作为**一个 capability/skill** 由 0007 的 projector 物化到各执行器(CC/Codex),**别自建第二套安装路径**。在 0007 落地前,过渡方案二选一:

- **A(过渡)**:把本约定浓缩成片段,放进各 project 的 `CLAUDE.md`(或 brain-mcp 工具的 docstring 指引),CC 进项目即读到。
- **B(目标)**:声明成 `team.yaml` 里一个 `kanban-worker` skill(SKILL.md 标准),0007 projector 投影成 CC 插件 / Codex skill。**与 0007 的 `my_work`(拉取入口)拼接**:`my_work` 决定"拉哪些卡",本纪律决定"怎么做一张卡"。

## 验收(待一次 live CC 会话)

离线已验的部分(`selftest_integration.py`):claim→comment→complete→自动推进→promote-time block 全链在真 kb 上跑通。
**仍待 live**:真 CC 接 brain-mcp 后,**在没有逐条提醒的情况下**,是否自动遵守 1–5(尤其 3/5 的撞门停)。这要 dispatcher 关掉 + brain-mcp 服务起来后,真跑一个目标观察。
