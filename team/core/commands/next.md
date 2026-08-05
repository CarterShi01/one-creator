---
description: "把当前需要人的事压缩成可决项:先对账,再给出现在该你处理的人工卡/HITL/验收"
argument-hint: "(通常直接回车即可)"
# surfaces 退役(flat-artifact-kinds):投哪些手 = resources.yaml 的 hand label + hands.yaml capability-matrix,不再写 frontmatter。绝不物化进 Hermes:动词在 Hermes 是原生。
---

# /next — 现在轮到你什么

`/next` 也是**单入口**,不是一组子命令。它回答的问题只有一个:

> **现在轮到我处理什么?**

当前默认按人工收件箱工作。runner 未来只会抢先消费不需要人的 ready 卡;`/next` 的定义不随 L3 前后改变。

## 你要完成的事

收到 `/next` 后,按这条顺序做:

1. **先对账**:如果本地有上次水位,先用 `work_changes` 看"自上次离开后,另一面有哪些改动影响了我的卡或活"。只报影响当前用户的,不要报全局 changelog。
2. **再只读预览当前需要人的东西**:
   - ACP/Hermes approval 或 clarify 的 pending request
   - 等验收 / 打回 / 撤销 / 接手的 WorkItem 或 Card
   - 必须人亲自干的 ready 卡
   - runner 停摆、离线、超预算、环境缺失这类执行异常
   用 `recall_board(view=mine)`/对账结果先形成 inbox,不要一上来就 `work_next` 领卡。
3. **压缩输出**:默认只展示最值得人现在处理的那几件,不要把全部状态平铺出来。
4. **保持同一命令**:
   - 用户说“继续” → 处理当前第一条可决项
   - 用户说“先看第 2 个” → 聚焦那件
   - 用户说“我来验收这个” → 仍然在 `/next` 里处理

## 人工卡怎么做

1. 先用只读视图把人工卡放进 inbox:优先 `recall_board(view=mine)`,结合 `work_changes` 解释为什么轮到用户。
2. 如果没有任何可决项,明确说"现在没有需要你处理的卡/HITL/验收项"。
3. 如果有人工卡:
   - 先给一行对账
   - 再给 1–3 条当前最该处理的项,并说明为什么没被 runner 消费
4. 用户确认后,继续执行:
   - `work_next` 取实际可执行卡与 `run_id`
   - `work_context`
   - 起收窄 subagent
   - `work_signal`

## HITL 怎么做

HITL 的真相来自 Kanban 上的 pending human item。若来源是 ACP/Hermes live run,
优先按 ACP 的 approval/clarify 语义回答;若 live session 已不在,答案仍写回 Kanban,
由 runner 后续 durable resume。

识别规则:

- runner 投影的 HITL comment 必须带 `OC_HITL_REQUEST` marker 和 JSON payload。
- payload 里的 `source/gateway_run_id/request_id/request_type/card/board/run_id/status` 是处理依据。
- `status != pending` 的项只用于解释历史,不要再作为当前可决项展示。

常见动作闭集:

- approval:批准一次 / 批准本活 / 拒绝并说明 / 我接手
- clarify:回答 / 我接手
- acceptance:验收 / 打回
- takeover:我来干 / 取消接手

回答路径:

1. 对 `source=acp` 的 pending 项,先用 `agent_run_status` 查 live run 是否还在。
2. approval:用户选“批准一次/批准本活/拒绝”时,分别调用 `agent_run_approve(choice=once/session/deny)`。
3. clarify:用户给出答案时,调用 `agent_run_clarify(response=...)`。
4. 回答成功后,用 `kanban_comment` 写 `hitl.resolved` 摘要,再 `kanban_unblock` 让 card 回到依赖重算后的状态。
5. live run 不在或 Gateway 不可达时,不要丢答案:用 `kanban_comment` 记录回答和失败原因,保持 card blocked,说明将由 runner durable resume 或 cockpit 继续处理。
6. 用户选择“我接手”时,用 `kanban_comment` 记录 takeover,不要 respond ACP;这张卡转成人工 ready/blocked 的后续处理。

## 硬规则

- **没有 `enable` / `disable` / `discuss` 这类子命令。**
- **不要让用户先理解 workitem/card/team 的分层,再决定怎么操作。**
- **对账永远先于正文。**
- **预览永远只读。** 展示 inbox 时不要先 `work_next`;只有用户确认“继续/处理第 N 个”后才进入领取执行。
- **只报影响当前用户的变化。**
- **不要按 L3 前后切两套心智。** ready 人工卡和 runner 上浮都是同一类"需要我处理"。
- **不要把 runner 内部事件直接拿来问用户。** 只有已经投影到 Kanban 的 pending item 才是 `/next` 要处理的事。
- **如果当前项需要切去座舱看全景,给指针;但不要把本来能在这里处理的事强制踢走。**

## 隐式支持(可以做,但不要当成子命令教给用户)

- 如果用户跟了一个 card ref,可聚焦那张卡
- 如果用户跟了一个数字,可只看前 N 项
- 如果用户直接写一句补充说明,按自然语言理解

这些都是**同一个 `/next`** 的窄化,不是命令树。
