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
3. **真干不下去才停**:缺信息 / 环境不对 / 依赖拿不到 / 要创始人选方向 → `kanban_block`(带原因)。能自己判断的一律自己干。
4. **完成回写**:做完 `kanban_complete`(`→done` + 记 result,如 `PR #123`)。**这一步会自动 `recompute_ready` 放行下游卡**(ADR 0006 Q2,已在 `selftest_integration.py` 实证)——所以你只管完成,队列自己往前走。

## 已知缺口(诚实记)

- ~~**pending_gated → promote 缺口**~~ —— **整条已随 7 类硬门一起消失(2026-07-28)**。
  原文描述的是「plan 阶段撞门、升 `ready` 时没人再拦」这个洞,并说缓解靠 `governance_check`
  信号仍在。**那个函数已经不存在了**(执行层 2026-06-15 删空,文本层 2026-07-28 拆除;
  见 `docs/handoff/2026-07-28-gate-removal/`)。既没有门会撞,也就没有"升 ready 后漏拦"这回事。
  > ⚠️ 留这段是因为**删掉等于假装从没有过**。但别照它推理:现存保护只有
  > ① 结构性隔离(手拿不到 push 主干 / 钱 / prod 凭证)② 验证门(tests/CI/健康检查)。

- **人闸(`workflows` 的 `gate: human`)是另一回事,仍然有效**:它把卡钉在 sticky `blocked`,
  由 `kb.unblock_task` 放行。座舱侧的动作是 `kanban_unblock`(2026-08-03 补,ADR 0083 P3)。

## 怎么落地(两条路,coordinate with ADR 0007)

ADR 0007 正在重设计 team/skill 的"声明→投影"。这条纪律应作为**一个 capability/skill** 由 0007 的 projector 物化到各执行器(CC/Codex),**别自建第二套安装路径**。在 0007 落地前,过渡方案二选一:

- **A(过渡)**:把本约定浓缩成片段,放进各 project 的 `CLAUDE.md`(或 brain-mcp 工具的 docstring 指引),CC 进项目即读到。
- **B(目标)**:声明成 `team.yaml` 里一个 `kanban-worker` skill(SKILL.md 标准),0007 projector 投影成 CC 插件 / Codex skill。**与 0007 的 `my_work`(拉取入口)拼接**:`my_work` 决定"拉哪些卡",本纪律决定"怎么做一张卡"。

## 验收(待一次 live CC 会话)

离线已验的部分(`selftest_integration.py`):claim→comment→complete→自动推进→promote-time block 全链在真 kb 上跑通。
**仍待 live**:真 CC 接 brain-mcp 后,**在没有逐条提醒的情况下**,是否自动遵守 1–5(尤其 3 的自陈 blocked)。这要 dispatcher 关掉 + brain-mcp 服务起来后,真跑一个目标观察。
