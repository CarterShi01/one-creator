---
description: "用你自己的话讲清一张卡到底发生了什么:按你当初写下的关注点逐条给判定,其余是黑盒"
argument-hint: "<card ref / workitem ref / 卡号>"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/result
  requirements:
    profiles: []
    operations:
    - application://workitem/operation/workitem-get
    - application://work/operation/work-context
    - application://cockpit/operation/kanban-card
    - application://cockpit/operation/kanban-subgraph
    - application://workitem/operation/workitem-ledger
    resources: []
# surfaces 退役(flat-artifact-kinds):投哪些手 = capability catalog hand label + capability-matrix。Hermes 不生成 slash command，但可直接调用同一 Brain 意图面。
---

# /result — 这张卡到底发生了什么

`/result` 回答的问题只有一个:

> **我当初在意的那几条,现在各自怎么样了?**

它**不是**「把这张卡的日志摘要一下」。摘要你已经有很多份了 —— 问题是那些摘要的接收者
全都是 agent(`work_signal.result` 给执行链、handoff summary 给下一张卡的 worker、
board-feedback 给模型的下一轮 prompt)。**一份都不是写给人的**,所以人读起来永远像在偷听。

`/result` 是这条链上**唯一一份写给人的**。

## 你要完成的事

1. **定位**
   - 参数是 card ref / 卡号 → 找到它所属的 WorkItem
   - 参数是 `workitem://…` → 直接用
   - 什么都没给 → 用最近一次有动静的、属于当前用户的 WorkItem,并说明你选了哪件

2. **取轴**:`workitem_get(workitem_ref)`。返回里的 `concerns` 就是那张表 ——
   `success_criteria`(判据)· `constraints`(约束)· `ask.premises`(前提)· `ask.not_this`(反例),
   每条带一个 `ref`。**这就是你汇报的骨架,不要另起一套。**

3. **取证**:`work_context` / `kanban_card` / `kanban_subgraph` 读这张卡真正发生了什么。
   看 diff、看 run、看评论 —— 但这些是**你的**输入,不是给用户的输出。

4. **逐条判定**,每条给四态之一:

   | | 含义 | 什么时候用 |
   |---|---|---|
   | `met` | 这条成立了 | 有证据能指 |
   | `shifted` | 还成立,但代价/形状变了 | **信息量最高的一档,别偷懒归到 met** |
   | `broken` | 被现实推翻了 | 这条会打断用户,要有把握 |
   | `new` | 干活中冒出来、当初没想到的关注点 | `ref` 必须是字面量 `new` |

   **这张卡没碰到的条目就不写。** 不要为了填满表格硬凑关系 —— 一条勉强攀附的判定比留空更糟。

5. **回写**:`workitem_ledger(workitem_ref, expected_revision, entries=[...], card_ref="kanban://…")`。
   同一条重放是幂等的,重跑 `/result` 不会写重。

6. **上浮**:有 `broken` 就明说 **「这需要你改主意」**,并告诉用户去 `/next` 处理。
   不要自己替用户决定怎么改。

## 输出形状

按关注点为轴,**不是**按 agent 干了什么为轴:

```
「登录不能变慢」          ✓  实测多 4ms(你给的上限 50ms)        → bench/login.md
「老 token 继续可用」      ⚠  可用,但要多一次跳转               → PR #123
前提「session 表可以照搬」 ✗  缺 provider 列,得加一列才能上线     → migration/007
＋ 新冒出来               回调地址要按环境配,测试环境还没有
```

其余一切是黑盒。用户想看细节,给 Cockpit 的 WorkItem/Card/Run 指针,不要自己展开。

## 硬规则

- **每一条的主语必须是用户当初写下的原词。** agent 只能在后面补"因为 / 代价是"。
  实现层名词(类名、文件名、库名、函数名)**只允许出现在证据指针里**,不许出现在主语位置。

  ```
  ✗  重构了 auth middleware,抽出 TokenVerifier,新增 3 个测试
  ✓  「登录不能变慢」 ✓ 仍成立 — 实测多 4ms(你给的上限 50ms)
  ```

  这条是**黑盒授权的实现方式**:用户之所以敢让其余部分是黑盒,是因为你只用他的词说话。
  「讲简单点」不是规则,「只准用你的词」才是。

- **四态是闭集。** 不要发明第五种状态、不要用"部分完成""基本达成"这类模糊档。
  闭集的价值在于用户读第二次就不用再读格式。

- **`ref` 必须锚定。** 每条判定要么指向 `concerns` 里已有的 `ref`,要么是 `new`。
  孤儿条目会被工具拒掉 —— 那正是本命令要消灭的东西(一段讲 agent 干了什么的流水)。

- **`shifted` 不许被压成 `met`。** "做到了,但比预想的贵/绕/慢"是用户最需要知道的一档,
  把它归进 `met` 等于把唯一有信息量的部分丢掉。

- **不要复述卡的正文。** 用户能自己去看。你的价值是把它翻译成他的语言。

- **不要在这里改任何东西。** `/result` 只读 + 写台账。要改范围去 `/do`,要处理 broken 去 `/next`。

- **一件活里的其余卡不要顺带汇报。** 一次一张卡,否则又回到"一串互不相关的原子事实"。

## 隐式支持(可以做,但不要当成子命令教给用户)

- 用户跟一句"说人话点" → 收紧到只报 `⚠` 和 `✗`
- 用户跟一句"全都要" → 把 `met` 也逐条展开
- 用户问"那我该怎么办" → 指向 `/next`,不要自己改
