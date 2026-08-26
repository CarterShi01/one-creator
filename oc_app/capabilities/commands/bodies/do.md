---
description: "把一句意图放大成结构:系统判断要不要上板/建活/拆图/配队,一次摊开、一次点头落地,当前 session 立即推进"
argument-hint: "<一句话>"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/do
  requirements:
    profiles: []
    operations:
    - oc-app://tool/workitem/create-workitem
    - oc-app://tool/workitem/get-workitem
    - oc-app://tool/workitem/list-workitems
    - oc-app://tool/work-execution/commit-plan
    - oc-app://tool/work-execution/work-changes
    - oc-app://tool/team/ops/scope-roster
    resources: []
---

# /do — 把一句话变成一件可推进的事

`/do` 是**单入口**,不是一组子命令。用户只需要表达**意图**:

- `"/do 把登录接口重构成 OAuth"`
- `"/do 帮我继续 workitem://one-creator/wi_x 这件活,补前端接入"`
- `"/do 先别上板,直接把这个 README 改完"`

**不要把 WorkItem / Card / 配队 / 拆图这些内部层次反问给用户。**
那是系统要判断的,不是用户要先给自己分类的。

## 你要完成的事

收到 `/do <一句话>` 后,按这条顺序做:

1. **先对账**:如果本地有上次水位,先调
   `contexture_invoke_read_only(ref="work-execution/work-changes", arguments={project: <slug>})`
   看"自上次离开后,另一面有哪些改动影响了这件事"。只报**影响当前用户**的变化;没变化就不说。

2. **判断要不要上板**:沿用 card-sources §0 的三条判据,但**不要反问用户**:
   - 跨时间
   - 跨手
   - 跨视野
   结论必须带**理由**。判断错了也没关系,用户一句话能推翻;但你必须先给出判断。

3. **不上板就直接做**:如果判断为单人、当场、一气呵成,就直接在当前会话里完成,**不要**创建 WorkItem、不要拆卡、不要要求切到别的命令。

4. **要上板就一次摊开**:把下面四件事合成**一次预演**,而不是拆成多次命令:
   - 这是新活,还是已有活的追加
   - WorkItem 草案(标题 / 目标 / 验收 / 约束 / goal 挂靠 / **关注点三件**)
   - 执行图草案(DAG)
   - 这次需要哪些角色/能力顺手进入流程

   **关注点三件**(`ask`)= 用户**原话** `verbatim` · 这件事成立所依赖的**前提** `premises` ·
   验收的**反例** `not_this`(「什么算做错了」——它和 `success_criteria` 是红绿两侧)。
   刚跑过 `/ask` 就原样带过来;没跑过就**你自己先给一版**,和别的草案字段一样等用户一句话推翻。
   **推不出来不阻塞** —— 与 goal 缺失同一条纪律,如实说"这件活先落,关注点没锚全"。
   > 它不是给用户填的表:这三件是 `/result` 后面逐条汇报的那张表的锚。没有它,
   > 卡做完时只能汇报"agent 干了什么",汇报不了"你在意的那几条现在怎样了"。

5. **goal 缺失不阻塞**:推不出 `goal_refs` 时,不要硬失败把人踢走。要如实说"这件活先落,但目标未挂靠,后续要补"。

6. **拆图前先读路由面**:调
   `contexture_invoke_read_only(ref="team/ops/scope-roster", arguments={project: <slug>})`
   取本项目 roster,按角色描述路由到合适的编排视角;需要按属性筛选时再传 `scope` 参数。
   这是角色【交付物】/【不做】边界的**唯一权威来源**——路由面 live 查 roster,零漂移。
   需要拆卡时,可以经 `contexture_invoke(ref="work-execution/commit-plan", ...)` 落地,但**落地前必须先给人看草案**。

7. **人工推进计划在确认前说**:落板前就告诉用户:
   - 点头后当前 session 立刻做哪一张/哪几步
   - 哪些会交还给人
   - 为什么会交还
   - Runner Node 的当前覆盖范围与健康；不可用时不要把后台执行当承诺
   不要落完板再说。

8. **一次确认再写**:真写入前,把预演结果摊成一屏,等用户**一次显式点头**。不要因为用户敲了 `/do` 就自动建 WorkItem 或自动落卡。

9. **确认后再同步后台**:
   - **新活** → 调 `contexture_invoke(ref="workitem/create-workitem", arguments={project_ref, title, objective, goal_refs, success_criteria, constraints, ask, request_id})`。
     `request_id` 是幂等键(UUID),同一次重试复用同一个,不要每次重新生成。
     关注点三件走 `ask={verbatim, premises, not_this}` 参数一起落;没有就不传。
     确认由 Contexture 宿主边界统一处理,不另传 approval 参数。
   - **新活建完后**读回:
     `contexture_invoke_read_only(ref="workitem/get-workitem", arguments={workitem_ref: <刚建的 ref>})`
     取 `sharing.required`,判断要不要推总线:
     - `required: false` → 一个字节都不出本地,什么都不做
     - `required: true` → 在 work 根 `git add/commit/push` 到 `oc-work-bus`
     - `required: null` → 算不出来,如实说,不猜
   - **已有活追加** → 定位到那件活后调 `contexture_invoke(ref="workitem/get-workitem", ...)` 取现状,再继续
   - **落图** → 调 `contexture_invoke(ref="work-execution/commit-plan", arguments={workitem_ref, subtasks: [...], planner_ref: "agent://<你是谁>"})`

10. **确认后立即启动推进**:
    - 当前 session 能做 → 直接推进当前 session 能安全执行的第一张/第一批 ready 项
    - 落图后若要触发后台调度 → 调 `contexture_invoke(ref="schedule/run-schedule-now", arguments={project: <slug>})`;触发失败不回滚已落的活,只降低启动速度
    - 没有 runner 或覆盖不到 → 不当成失败;明确说哪些会留到 `/next`

11. **回执要给指针**:落完后报 `workitem_ref`、关键卡号、已启动/待人处理的状态,以及去座舱继续看的指针。

## 预演输出的形状

默认把结果压成一屏,优先展示**需要用户决策**的部分,不要把所有自动卡全展开。

结构按这个顺序:

1. `对账`: 有才显示
2. `判断`: 要不要上板 + 理由
3. `活`: 标题 / 验收 / 目标挂靠情况
4. `图`: 总共几张,点头后当前 session 先做哪张,几张等人
5. `队`: 这次顺手需要哪些角色/能力
6. `推进`: 当前 session 立刻怎么做;runner 若不可用就一句话带过
7. `档位`: 当前人工/自治档位,以及如果用户说"全交给你"在当前阶段会变成什么人工闭环
8. `动作`: 等一次点头 / 修改 / 取消

## 硬规则

- **没有 `new` / `plan` / `items` 子命令。** 这些是系统内部结构,不是用户动作。
- **不要把用户转去 `/next enable` 之类的二级命令。** 需要补角色、补能力时,直接在这条流程里处理。
- **不要低置信度就先反问。** 默认先给出判断与理由,除非缺的信息真的会把拆法改到另一类。
- **不要绕过确认直接落板。**
- **点头后不是只落板。** 要启动执行推进;不能把用户丢去再敲 `/next` 才开始。
- **有覆盖才承诺自动化。** Runner 已是可用的后台执行底座,但只有调度健康且覆盖本项目时,才把 ready 自动卡计入本次推进;其余仍留在人类注意力队列。
- **不要让用户理解后台分层才能推进事情。**

## 隐式支持(可以做,但不要当成子命令教给用户)

- 如果参数里出现 `workitem://...`,可理解为"在已有活上继续"
- 如果用户明确说"先别上板",可直接走不上板路径
- 如果用户说"全交给你",可在预演里把自治档位切到更高

这些是**同一个 `/do`** 的语义分流,不是新的命令树。
