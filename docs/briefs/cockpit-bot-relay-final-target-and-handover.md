# Cockpit Bot 终态架构与交接简报（2026-08-03）

## 1) 终态目标（已由用户确认）

- `oc-cockpit` 只保留两件事：
  1. 页面跳转导航（本地确定性执行，不经 LLM）。
  2. 一个 bot 入口，能力对齐 hermes-webui chat（通过 relay 访问后台能力与资产，可按 profile 操作）。
- 除导航外，`oc-cockpit` 不再维护本地 bot 编排体系（不再自建一套工具编排/路由/写面策略）。

## 2) 已完成（本轮之前与本轮累计）

- S0 止血已完成并推送：
  - 语义副本漂移门禁恢复。
  - 看板放行动作链路补齐。
  - 清理误导性 501 行为。
  - 导航类 `utterance` 自动执行，缩短操作路径。
- S1 合仓已完成并推送：
  - `oc-cockpit` 已并入本仓 `cockpit/`。
  - 发布链仍可 `git pull --ff-only`（已实测）。
- S2 生成闸已完成并推送：
  - 闭集从“手抄多份”改为生成 + 反向绑定断言。
  - filter 枚举闭集已收敛到单一真相源。
- 导航能力已升级并验证：
  - ⌘P 目的地索引接入统一执行器。
  - 导航不再依赖 bot 调用（e2e 已验证）。
- `inventory.json` 已重生成并纳入 CI 常驻检查。

## 3) 当前未完成（关键）

终态目标尚未达成，主要差距：

- 仍存在 panel 本地编排器与本地 bot 工具体系（未退役）。
- 前端仍并存多会话面（未收敛为单一 relay chat）。
- ~~“relay 真正可跑通一次完整 run”的生产证据尚未闭环。~~
  **2026-08-03 更正：MCP 层的证据早就有了**，见下节。

## 4) 阻塞项 —— ⚠️ 本节 2026-08-03 已更正，原判断有误

> **原文写的是**：阻塞单 `2026-08-01-hermes-gateway-probe/002-dev-brief.md` 要求核心机给出
> 真实 relay run 成功证据，在证据返回前不得拆编排器。
>
> **实际上**：那份证据在写下这句话的 7 小时前就已经交付了，只是落在**另一张单**里 ——
> [`2026-08-03-agent-relay-deploy/002-core-report.md`](../handoff/2026-08-03-agent-relay-deploy/002-core-report.md)
> §A4 + §B3（核心机 `e1e7aa2` 一并带上来）。002-dev-brief 引的是同单的 `003`（只讲前端重发），
> 因此误判为“零功能证据”。**core 没有欠回报。**

**已证（可复核）**：`agent_run_start → run_id` → `agent_run_observe → message.delta /
reasoning.available / run.completed, status=completed`，即 brain-mcp → Gateway → Hermes
全程跑完并流回；`usage.input_tokens=16318` 佐证对端是真 Hermes 而非桩。
顺带纠正了两个错误假设：端口是 **8643**（8642 被 info-interaction-officer 占用）、
起 run 的字段是 **`input`** 不是 `message`。

**仍未证（真正的剩余项，只剩两条）**：

1. **没有任何一次 run 调起过工具** —— §A4 那次问得太简单（回了句“收到”）。
   工具卡是用来排除「被短路、没真到 Hermes 工具面」的。
2. **panel → 浏览器那一跳没有登录态证据** —— `003` 只证了路由返 401；e2e 走 mock brain。

**⚠️ 且第 2 条在修好之前不可能通过。** 2026-08-03 查证时发现一个真 bug：
`e1e7aa2` 只补了私域 `KNOWN_TYPES`，TS 侧闭集与 web reducer 都没补 →
brain-mcp 不打 `unknown`、panel 原样透传、reducer 落 `default` **静默丢正文**，
而暴露失明用的 `unknownEvents` 恒为 0。**净效果：后台真跑完，浏览器答案区是空的。**
已修复并新增跨语言闭集对齐闸（`selftest_agent_relay.py` §8，46 → 52 项，含负例验证）。
详见 [`003-dev-brief.md`](../handoff/2026-08-01-hermes-gateway-probe/003-dev-brief.md)。

> 这条 bug 反过来证明「证据未闭环前不拆编排器」这条纪律是对的：
> 若按原判断先拆，座舱会变成一个**答案永远空白**的聊天框。

## 5) 下一位 Agent 续做顺序（强约束）

1. **先清 `003-dev-brief` 那两条**（不是“催办 002” —— 002 已由本节更正作废）
   - core 跑 `tools/verify_agent_relay_live.py`（一条命令，自带打码证据块）补第 1 条；
   - core 重建并重发座舱前端（§4 的修复动的是 `cockpit/web`），再由人验第 2 条。
   - 在这两条补齐前，**panel 本地编排器一行不动**。

2. **补齐后再执行退役**  
   - 收敛为单一 chat 面（relay）。
   - 下线 panel 本地编排器相关路径（orchestrator / 本地 tool loop / 相关写面策略）。
   - 仅保留导航本地执行与必要 UI 适配。
   - 退役面清单（dev 侧已盘）：`panel/src/bot/`（orchestrator 411 · tools/registry 830 ·
     router 287 · provider 200 · input 136 · run-store 118 · manifest 108 · context 104 ·
     schema 79 ≈ 2.3k 行）+ web 侧 `ChatRail.tsx` 452 · `ActionConversation.tsx` 260 ·
     `BotTurnBody.tsx`；panel 届时不再需要自己的 LLM provider key（`OC_LLM_API_KEY` 可摘）。

3. **做一次回归验收并补文档**  
   - 导航：仍零模型依赖。
   - chat：可读全局资产、可按 profile 操作。
   - 失败回退：relay 异常时，UI 呈现明确、无静默失败。

## 6) 验收标准（Done Definition）

- Cockpit 仅有一个 bot 会话面（relay）。
- Panel 不再承担本地 bot 编排职责。
- 页面导航保留并稳定可用。
- 核心机已提供 relay run 成功证据（可复验）。**拆成三条，别再笼统判定**：
  - ☑ MCP 层跑完一次 run（`2026-08-03-agent-relay-deploy/002-core-report.md` §A4+§B3）；
  - ☐ 一次 run 出现工具卡（`tools/verify_agent_relay_live.py`，T1）；
  - ☐ 登录态下浏览器看到流式正文（只有人能判，T2）。
- 相关设计/交接文档已同步更新，无“旧架构残留描述”。
