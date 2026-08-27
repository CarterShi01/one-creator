---
description: "把当前需要人的事压缩成可决项:先对账,再给出人工卡/HITL/team draft/验收"
argument-hint: "(通常直接回车即可)"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/next
  requirements:
    profiles: []
    operations:
    - oc-app://tool/work-execution/work-changes
    - oc-app://tool/work-execution/pending-work
    - oc-app://tool/workitem/list-workitems
    - oc-app://tool/work-execution/next-work
    - oc-app://tool/work-execution/card-context
    - oc-app://tool/work-execution/respond-work
    - oc-app://tool/team/ops/list-drafts
    - oc-app://tool/team/ops/get-draft
    - oc-app://tool/team/ops/decide-draft
    - oc-app://tool/workitem/acknowledge-workitem-ledger
    resources: []
---

# /next — 现在轮到你什么

`/next` 也是**单入口**,不是一组子命令。它回答的问题只有一个:

> **现在轮到我处理什么?**

当前默认按人工收件箱工作。runner 未来只会抢先消费不需要人的 ready 卡;`/next` 的定义不随 L3 前后改变。

## 你要完成的事

收到 `/next` 后,按这条顺序做:

1. **先对账**:如果本地有上次水位,先调
   `contexture_invoke_read_only(ref="work-execution/work-changes", arguments={project: <slug>})`
   看"自上次离开后,另一面有哪些改动影响了我的卡或活"。只报影响当前用户的,不要报全局 changelog。

2. **再只读预览当前需要人的东西**:
   - 待人项(HITL):`contexture_invoke_read_only(ref="work-execution/pending-work", arguments={project: <slug>})`
   - **被推翻的判断**:`contexture_invoke_read_only(ref="workitem/list-workitems", ...)` 里 `ledger[]` 中 `verdict=="broken"` 且 `acked` 不为真的条目
   - **team 资源待决项**:`contexture_invoke_read_only(ref="team/ops/list-drafts", arguments={status: "pending"})`
   - 等验收 / 打回 / 撤销 / 接手的 WorkItem 或 Card
   - 必须人亲自干的 ready 卡
   - runner 停摆、离线、超预算、环境缺失这类执行异常
   先形成 inbox,**不要一上来就调 next-work 领卡**。

3. **压缩输出**:默认只展示最值得人现在处理的那几件,不要把全部状态平铺出来。

4. **保持同一命令**:
   - 用户说"继续" → 处理当前第一条可决项
   - 用户说"先看第 2 个" → 聚焦那件
   - 用户说"我来验收这个" → 仍然在 `/next` 里处理
   - 用户说"批准/驳回这个候选" → 仍然在 `/next` 里处理同一条 team draft

注意力优先级:阻塞 live run 的 HITL → 未 ack 的 `broken` 判断 → 验收/打回/撤销/接手 →
待批准的 team draft → 执行健康异常 → 必须人亲自执行的 ready 卡。
这是默认排序,用户点名某项时以用户点名为准。

## 人工卡怎么做

1. 先只读预览:`contexture_invoke_read_only(ref="work-execution/pending-work", arguments={project: <slug>})`
   结合 work-changes 解释为什么轮到用户。
2. 如果没有任何可决项,明确说"现在没有需要你处理的卡/HITL/team draft/验收项"。
3. 如果有人工卡:
   - 先给一行对账
   - 再给 1–3 条当前最该处理的项,并说明为什么没被 runner 消费
4. 用户确认后,继续执行:
   - `contexture_invoke(ref="work-execution/next-work", arguments={project, claim: true})` 取实际可执行卡与 `run_id`
   - `contexture_invoke_read_only(ref="work-execution/card-context", arguments={card_id, board})`
   - 起收窄 subagent
   - `contexture_invoke(ref="work-execution/complete-card", ...)` 或 `contexture_invoke(ref="work-execution/block-card", ...)`

## 待人项(HITL)怎么做

**两个工具,不要自己扫评论。**

1. **读**:`contexture_invoke_read_only(ref="work-execution/pending-work", arguments={project: <slug>})`
   跨板、只回你自己的、已经扣掉答过的。
   每项带 `request_id` / `kind` / `question` / `options` / `tool_call` / `card` / `board` / `asked_at`。

2. **答**:`contexture_invoke(ref="work-execution/respond-work", arguments={task_id, request_id, option_id | text})`

形状**照抄 ACP**:

- `kind="permission"` → 给用户看 `options`(每项 `{optionId, name, kind}`,
  kind ∈ `allow_once` / `allow_always` / `reject_once` / `reject_always`),
  用户选哪个就把那个 `optionId` 回给 `respond-work`。
  **不要自己编选项、也不要把 optionId 猜出来** —— 猜错可能等于批准一个有 shell 的 agent 去装东西。
- `kind="input"` → 用户给一段话,`text=` 回去。
- `tool_call` 里是"它想干什么"(ACP ToolCall 摘要),**这是人做判断的依据,要展示**。

`respond-work` 内部会按 `source` 自己分派:live ACP run 还在就顺带 respond 回去让它接着跑,
不在就只落答复留痕由 runner 之后 durable resume。**你不需要知道执行体是谁,也不要自己调
任何 agent_run_* 类工具** —— 那会绕开唯一真相、并且座舱那一面拿不到同样的结果。

解阻、留痕、relay 结果都由 `respond-work` 一次做完,**不要另行写评论或手动解锁**。

用户选"我接手"时:先不 respond,让这张卡保持 blocked 作为可见留痕；人工处理完成后再用
`respond-work` 回填结果并恢复同一张卡。

## Team resource draft 怎么做

Team draft 是**共享 team as-code 的待决变更**,不是学习任务、WorkItem 或 Card。runner 不消费它,
`/next` 也不为它建卡;这里只读取并裁决 `/learn`、cockpit 或人工操作写入的同一条 Team DraftDecision 队列。

1. **只读收件**:
   - `contexture_invoke_read_only(ref="team/ops/list-drafts", arguments={status: "pending"})` 取待批准项。
   - inbox 预览只展示 `draft_id`、`kind`、`title`、`reason`、`effect`、`name`、`target_scope` 与状态;
     用户聚焦某条或准备裁决时才调 `contexture_invoke_read_only(ref="team/ops/get-draft", arguments={draft_id})` 读完整 `body`,不要把所有正文灌进上下文。

2. **展示成一个可决项**:说清来源、为什么要变、影响哪些角色/资源/hand/project scope、批准后写哪些 target。
   不要把后端应用机制变成用户必须学习的操作步骤。

3. **给三条路**:
   - 批准晋级
   - 要求修改(附一句 note)
   - 驳回(附一句 note)

4. **用户明确批准后才裁决**:
   调 `contexture_invoke(ref="team/ops/decide-draft", arguments={draft_id, decision: "approve"})`。
   当前 principal 由 Contexture 请求身份提供,确认与授权由宿主边界统一处理,不进入 Team 业务参数。
   `approve` 只生成允许开 PR/apply 的 Decision receipt；成功时说“已批准，下一步按 receipt 开 PR”，
   不能说声明已经同步生效。

5. **要求修改/驳回**:用户明确选择后直接调
   `contexture_invoke(ref="team/ops/decide-draft", arguments={draft_id, decision: "revise"|"dismiss", note: ...})`。
   `revise` 只把 draft 标成 `revision_requested`,不要声称已经替用户改好草稿。

正常路径只用 `decide-draft`；不要绕过 draft 直接写 Team declaration，
更不要 Edit/Write `oc_app/capabilities/team` 下的 Profile、Skill、Tool 声明。

## 被推翻的判断怎么做(第 5 类)

这一类跟其余四类**不是一回事**:那四类都在问"要不要你动手",这一类在说
**「你当初写下的一条判断,被现实推翻了」** —— 它不要你动手,它要你**改主意**。

1. **读**:`contexture_invoke_read_only(ref="workitem/list-workitems", ...)` → 每件活的 `ledger[]` 里 `verdict=="broken"` 且没有 `acked` 的条目。
   一条长这样:`前提「session 表可以照搬」 ✗ 缺 provider 列 — migration/007`。

2. **展示**:说清**被推翻的是哪一条**(用用户当初的原词)+ 现实是什么 + 证据指针。
   **不要**顺带汇报那张卡还干了别的什么 —— 那是 `/result` 的事。

3. **给用户三条路,别替他选**:
   - 「知道了,继续」 → `contexture_invoke(ref="workitem/acknowledge-workitem-ledger", arguments={workitem_ref, expected_revision, ack: [<下标>]})`
   - 「那得改验收/约束」 → `contexture_invoke(ref="workitem/update-workitem", arguments={workitem_ref, expected_revision, success_criteria|constraints|ask, request_id})`
     确认由 Contexture 宿主边界统一处理,不另传 approval 参数
   - 「那这件活不做了」 → `contexture_invoke(ref="workitem/cancel-workitem", arguments={workitem_ref, expected_revision, reason, request_id})`

**ack 只是"我看过了",不是"问题解决了"。** 别把 ack 说成修复。

想看这张卡的完整判定(四态全表),那是 `/result <card>`,不在这里展开。

## 硬规则

- **没有 `enable` / `disable` / `discuss` 这类子命令。**
- **不要让用户先理解 workitem/card/team 的分层,再决定怎么操作。**
- **对账永远先于正文。**
- **预览永远只读。** 展示 inbox 时不要先调 next-work;只有用户确认"继续/处理第 N 个"后才进入领取执行。
- **列出 team draft 不等于批准。** list-drafts/get 是只读;没有用户针对某条 draft 的明确选择,
  不得调 `decide-draft` 或任何 apply/write 路径。
- **Team draft 不转任务。** 不建 WorkItem/Card、不交给 runner;`/next` 与 cockpit 只是同一 draft ledger 的两个触发面。
- **只报影响当前用户的变化。**
- **不要按 L3 前后切两套心智。** ready 人工卡和 runner 上浮都是同一类"需要我处理"。
- **`broken` 台账条目不许被压成普通通知。** 它排在 HITL 之后、健康异常之前。
- **不要把 runner 内部事件直接拿来问用户。** 只有 `pending-work` 回的项才是要处理的事。
- **不要自己扫评论找 HITL。** 读走 `pending-work`、答走 `respond-work` —— 真相源一个、触发点两个(你这里,和 oc-cockpit),绕开就等于造了第二份实现。
- **不要另造 team draft 审批状态。** 读走 `list-drafts/get-draft`、答走 `decide-draft`。
- **如果当前项需要切去座舱看全景,给指针;但不要把本来能在这里处理的事强制踢走。**

## 隐式支持(可以做,但不要当成子命令教给用户)

- 如果用户跟了一个 card ref,可聚焦那张卡
- 如果用户跟了一个数字,可只看前 N 项
- 如果用户直接写一句补充说明,按自然语言理解

这些都是**同一个 `/next`** 的窄化,不是命令树。
