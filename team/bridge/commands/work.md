---
description: "拉我被派的卡(bridge 已代持)→ 起收窄 subagent 执行 → work_signal 回看板(OC work-mode)"
argument-hint: "[n] [project]"   # n=本批最多几张(默认3);project=覆盖(默认按 cwd 自动)
surfaces: [cc]   # per-hand 物化;不进 Hermes(Hermes 执行=dispatcher 自动派 worker,原生,见 README)
---

# /work — 一键领卡并执行(OC 工作模式)

你现在是 OC 的执行 driver(交互式 ②)。按下面做,**全程不开 headless、不直接写 board 结构**。
⚠️ `run_id` / `work_signal` / `board` 这些是机制细节,**你内部处理掉,别要用户管、别打印给用户**——用户只敲了 `/work`。

1. **拿我的活**:调 `mcp__brain-mcp__work_next(project=$2)`(没传 $2 就不带,按 cwd 自动)。
   它列出**已被 bridge 代持、正等人干**的卡,每张带 `id` / `title` / `run_id`。取前 **$1**(没传则 3)张。
   - 空 → 一句"现在没有等我的卡",结束。
   > (这些卡状态是 running、被 bridge 占着,所以**不在** ready 队列里——这就是为什么用 `work_next` 而不是 `recall_board`。)

2. **逐卡按角色起 subagent(最多 3 张并行)**:对每张卡
   - `work_context(id)` 取完整上下文(body + 父卡 handoff summary;要某附件内容传 `fetch=<filename>`);
   - 读它的 `assignee` 角色,**spawn 对应的 `@<assignee>` subagent**(它的 tools/skills/mcp 已按该角色
     `owns` 最小授权,ADR 0012/0013)去做**这一张卡**,把卡的 title/body/父卡结果作为它的任务上下文;
   - 多张独立卡 → 在一条消息里并行起多个 subagent(≤3)。

3. **撞 7 硬门 → 停,交回创始人**:7 硬门写在你的 SOUL(profile)。⚠️ 你的 permission 是**全放宽(bypass)
   —— 没有任何自动拦截兜底,全靠你自觉**:碰到 push/merge 主干 / 删数据 / 花钱 / 对外发送 / 改凭证 /
   上线部署,**绝不执行**;改调 `work_signal(task_id=id, run_id=<那张卡的>, sig="blocked", reason=…)`,
   在 chat 里告诉我等我 YES。**永不自动执行硬门动作。**

4. **回写(经 bridge,不直接改卡)**:每张卡 subagent 完成后,调
   `work_signal(task_id=id, run_id=<work_next 给的那个>, sig="done", result="<一句话结果>")`
   (失败 `sig="failed", reason=…`)。bridge 下一拍读到 signal 就**由它原生 complete/block**(run-id 守卫,
   ADR 0008/0010)。**run_id 必须用 work_next 给本卡的那个**;若 work_next 是带 project 调的,
   work_signal 也带同一个 `project`(或 `board`),免得落错板。**手不直接 complete / 不写 board 结构**(complete/block 是座舱原语,手只 work_signal)。

5. **收尾**:汇总"X 张完成 / Y 张撞门待你 YES / Z 张失败",一句话报给我。

> 规则:你只 **领卡 + 起 subagent 执行 + work_signal 自陈**;**编排/路由/建卡归 Hermes**(ADR 0009)。
> 跨界发现用 `work_report kind='discovery'`,不自己建卡。
