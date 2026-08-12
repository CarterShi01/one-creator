---
description: "把当前需要人的事压缩成可决项:先对账,再给出现在该你处理的人工卡/HITL/验收"
argument-hint: "(通常直接回车即可)"
# surfaces 退役(flat-artifact-kinds):投哪些手 = capability catalog 的 hand label + hands.yaml capability-matrix,不再写 frontmatter。Hermes 直接使用同一 Brain MCP 面，不生成 slash command。
---

# /next — 现在轮到你什么

`/next` 也是**单入口**,不是一组子命令。它回答的问题只有一个:

> **现在轮到我处理什么?**

当前默认按人工收件箱工作。runner 未来只会抢先消费不需要人的 ready 卡;`/next` 的定义不随 L3 前后改变。

## 你要完成的事

收到 `/next` 后,按这条顺序做:

1. **先对账**:如果本地有上次水位,先用 `work_changes` 看"自上次离开后,另一面有哪些改动影响了我的卡或活"。只报影响当前用户的,不要报全局 changelog。
2. **再只读预览当前需要人的东西**:
   - 待人项(HITL):`work_pending` 给出的 pending request(执行体无关)
   - **被推翻的判断**:`workitem_list` 里 `ledger[]` 中 `verdict=="broken"` 且 `acked` 不为真的条目
   - 等验收 / 打回 / 撤销 / 接手的 WorkItem 或 Card
   - 必须人亲自干的 ready 卡
   - runner 停摆、离线、超预算、环境缺失这类执行异常
   用 `work_pending` + `workitem_list` + `board://{project}/mine` + 对账结果先形成 inbox,
   不要一上来就 `work_next` 领卡。
3. **压缩输出**:默认只展示最值得人现在处理的那几件,不要把全部状态平铺出来。
4. **保持同一命令**:
   - 用户说“继续” → 处理当前第一条可决项
   - 用户说“先看第 2 个” → 聚焦那件
   - 用户说“我来验收这个” → 仍然在 `/next` 里处理

## 人工卡怎么做

1. 先用只读视图把人工卡放进 inbox:优先 `board://{project}/mine`,结合 `work_changes` 解释为什么轮到用户。
2. 如果没有任何可决项,明确说"现在没有需要你处理的卡/HITL/验收项"。
3. 如果有人工卡:
   - 先给一行对账
   - 再给 1–3 条当前最该处理的项,并说明为什么没被 runner 消费
4. 用户确认后,继续执行:
   - `work_next` 取实际可执行卡与 `run_id`
   - `work_context`
   - 起收窄 subagent
   - `work_signal`

## 待人项(HITL)怎么做

**两个工具,不要自己扫评论。**

1. **读**:`work_pending(project=…)` —— 跨板、只回你自己的、**已经扣掉答过的**。
   每项带 `request_id` / `kind` / `question` / `options` / `tool_call` / `card` / `board` / `asked_at`。
2. **答**:`work_respond(task_id=…, request_id=…, option_id=… | text=…)`。

形状**照抄 ACP**:

- `kind="permission"` → 给用户看 `options`(每项 `{optionId, name, kind}`,
  kind ∈ `allow_once` / `allow_always` / `reject_once` / `reject_always`),
  用户选哪个就把那个 `optionId` 回给 `work_respond`。
  **不要自己编选项、也不要把 optionId 猜出来** —— 猜错可能等于批准一个有 shell 的 agent 去装东西。
- `kind="input"` → 用户给一段话,`text=` 回去。
- `tool_call` 里是"它想干什么"(ACP ToolCall 摘要),**这是人做判断的依据,要展示**。

`work_respond` 内部会按 `source` 自己分派:live ACP run 还在就顺带 respond 回去让它接着跑,
不在就只落答复留痕由 runner 之后 durable resume。**你不需要知道执行体是谁,也不要自己调
`agent_run_*`** —— 那会绕开唯一真相、并且座舱那一面拿不到同样的结果。

解阻、留痕、relay 结果都由 `work_respond` 一次做完,**不要再手动 `kanban_comment` + `kanban_unblock`**。

用户选"我接手"时:先不 respond,让这张卡保持 blocked 作为可见留痕；人工处理完成后再用
`work_respond` 回填结果并恢复同一张卡。不要写已经退役的自由评论流。

## 被推翻的判断怎么做(第 5 类)

这一类跟其余四类**不是一回事**:那四类都在问"要不要你动手",这一类在说
**「你当初写下的一条判断,被现实推翻了」** —— 它不要你动手,它要你**改主意**。

它是「一开始就问错了问题 / 搞错了主次」在执行期唯一的现形机会,所以它必须打断人,
即使这张卡本身跑得好好的。

1. **读**:`workitem_list` → 每件活的 `ledger[]` 里 `verdict=="broken"` 且没有 `acked` 的条目。
   一条长这样:`前提「session 表可以照搬」 ✗ 缺 provider 列 — migration/007`。
2. **展示**:说清**被推翻的是哪一条**(用用户当初的原词)+ 现实是什么 + 证据指针。
   **不要**顺带汇报那张卡还干了别的什么 —— 那是 `/result` 的事。
3. **给用户三条路,别替他选**:
   - 「知道了,继续」 → `workitem_ledger(workitem_ref, expected_revision, ack=[<下标>])`
   - 「那得改验收/约束」 → 先 `approval_prepare(source="command:/next", confirmation_id="<wi_id>-r<revision>-update", target_refs=[workitem_ref])`,
     再 `workitem_update`(改 `success_criteria` / `constraints` / `ask`)并带返回的三个 approval 参数
   - 「那这件活不做了」 → 同样先准备 approval,`confirmation_id` 用
     `"<wi_id>-r<revision>-abandon"` 或 `"<wi_id>-r<revision>-cancel"`,再 `workitem_abandon` 或 `workitem_cancel`

**ack 只是"我看过了",不是"问题解决了"。** 别把 ack 说成修复。

想看这张卡的完整判定(四态全表),那是 `/result <card>`,不在这里展开。

## 硬规则

- **没有 `enable` / `disable` / `discuss` 这类子命令。**
- **不要让用户先理解 workitem/card/team 的分层,再决定怎么操作。**
- **对账永远先于正文。**
- **预览永远只读。** 展示 inbox 时不要先 `work_next`;只有用户确认“继续/处理第 N 个”后才进入领取执行。
- **只报影响当前用户的变化。**
- **不要按 L3 前后切两套心智。** ready 人工卡和 runner 上浮都是同一类"需要我处理"。
- **`broken` 台账条目不许被压成普通通知。** 它排在 HITL 之后、健康异常之前:
  它不阻塞执行,但它会让后面的活白做。只有用户 ack 或改了活,它才从队列里消失。
- **不要把 runner 内部事件直接拿来问用户。** 只有 `work_pending` 回的项才是要处理的事。
- **不要自己扫评论找 HITL、也不要自己调 `agent_run_*`。** 读走 `work_pending`、答走 `work_respond`
  —— 真相源一个、触发点两个(你这里,和 oc-cockpit),绕开就等于造了第二份实现。
- **如果当前项需要切去座舱看全景,给指针;但不要把本来能在这里处理的事强制踢走。**

## 隐式支持(可以做,但不要当成子命令教给用户)

- 如果用户跟了一个 card ref,可聚焦那张卡
- 如果用户跟了一个数字,可只看前 N 项
- 如果用户直接写一句补充说明,按自然语言理解

这些都是**同一个 `/next`** 的窄化,不是命令树。
