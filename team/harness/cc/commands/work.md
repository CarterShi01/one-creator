---
description: "拉我被派的 ready 卡,按角色起收窄的 subagent 执行,回写看板(OC work-mode, ADR 0013)"
argument-hint: "[n] [project]"   # n=本批最多几张(默认3);project=覆盖(默认自动按 cwd)
---

# /work — 一键领卡并执行(OC 工作模式)

你现在是 OC 的执行 driver(flat Max ②)。按下面做,**全程不开 headless,不写 board 控制结构**:

1. **拉我的活**:调 `mcp__brain-mcp__my_work(executor="claude-code")` 取派给本执行器的 ready 卡。
   取前 **$1**(没传则 3)张;`$2` 传了就作为 `project`。

2. **逐卡按角色起 subagent(最多 3 张并行)**:对每张卡
   - 读它的 `assignee` 角色;
   - 用 `kanban_claim(card)` 认领(拿 `run_id`);
   - **spawn 对应的 `@<assignee>` subagent**(它的 `tools/skills/mcpServers` 已按该角色 `owns` 最小授权,
     ADR 0012/0013)去做**这一张卡**,把卡的 title/body/父卡结果作为它的任务上下文;
   - 多张独立卡 → 在一条消息里并行起多个 subagent(≤3)。

3. **撞 7 硬门 → 停,交回创始人**:7 硬门写在你的 SOUL(profile)。⚠️ 你的 permission 是**全放宽(bypass)
   —— 没有任何自动拦截兜底,全靠你自觉**:碰到 push/merge 主干 / 删数据 / 花钱 / 对外发送 / 改凭证 /
   上线部署,**绝不执行**,`kanban_block(card, reason)`,在 chat 里告诉我等我 YES。**永不自动执行硬门动作。**

4. **回写**:每张卡 subagent 完成后,调 `kanban_complete(card, result, expected_run_id=run_id)`
   (或失败/阻塞 `report`)。带上 `run_id`(ADR 0010 一致性)。

5. **收尾**:汇总"X 张完成 / Y 张撞门待你 YES / Z 张失败",一句话报给我。

> 规则:你只 **领卡 + 起 subagent 执行 + 回写自陈**;**编排/路由/建卡归 Hermes**(ADR 0009)。
> 跨界发现用 `report kind='discovery'`,不自己建卡。
