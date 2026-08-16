---
description: "OC 工作模式(活的事):/work 领卡执行 · /work new 起草并建 WorkItem · /work items 看业务项 · /work plan 拆卡落板(软分派/硬落卡)· /work <卡号> 干指定卡"
argument-hint: "[new <目标> | items | plan [<orchestrator>] <目标> | <卡号> | [n] [project]]"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/work
  requirements:
    profiles: []
    operations:
    - application://work/operation/work-next
    - application://work/operation/work-context
    - application://work/operation/work-signal
    - application://work/operation/work-report
    - application://work/operation/work-changes
    - application://work/operation/work-pending
    - domain://workitem/operation/create
    - application://workitem/operation/workitem-get
    - application://workitem/operation/workitem-list
    - application://workitem/operation/workitem-ledger
    - application://dispatch/operation/team-commit
    resources:
    - domain://team/resource/surface
    - domain://workitem/resource/board-mine
    - domain://workitem/resource/workitem-context
# surfaces 退役(flat-artifact-kinds):投哪些手 = capability catalog hand label + capability-matrix。Hermes 直接使用同一 Brain MCP 面；plan 段任何手可跑。
---

> **恢复为显式域命令(2026-08-08):** `/do` / `/next` 仍是默认人机入口。
> `/work` 用于用户明确要按 WorkItem/Card 域操作时;若用户只是说"做 X",转入 `/do` 的预演流程。

# /work — OC 工作模式(活的事)

`/work` 是「**活的事**」的域前门(队伍的事归 `/team`)。它管**两层**,别混:

| 层 | 是什么 | 工具 |
|---|---|---|
| **WorkItem**(业务) | 一次完整业务改变 + 共享 Context + 整体验收;可跨多张卡、跨天 | `workitem_*` |
| **Card**(执行) | 看板上的一张卡 = 一次可领取的执行单元 | `work_*` / `team_commit` |

五态,按 `$ARGUMENTS` 分派:
- **`/work`**(无参 / `[n] [project]`)→ 领下一张派给我的 ready 卡执行(A)
- **`/work <卡号>`** → 干指定的某张卡(= A 但只那张)
- **`/work plan [<orchestrator>] <目标>`** → 拆卡落板(B)
- **`/work new <目标>`** → 起草并建一个 WorkItem(C)
- **`/work items`** → 列/下钻本项目 WorkItem(D)

> ⚠️ `run_id` / `work_signal` / `board` / squad 这些是机制细节,**你内部处理掉,别要用户管、别打印**。

## A. `/work` — 领卡执行(交互式 ②;全程不开 headless、不直接写 board 结构)

1. **拿我的活**:调 `mcp__brain-mcp__work_next(project=$2)`(没传就按 cwd 自动)。列出**已被 bridge 代持、正等人干**的卡(各带 `id`/`title`/`run_id`/`assignee`/**`board`**)。取前 **$1**(默认 3)张。空 → 一句"现在没有等我的卡",结束。
   > (这些卡是 running、被 bridge 占着,不在 ready 队列,所以执行领取仍用 `work_next`;只读预览才用 `board://{project}/mine`。)
   > ⚠️ **每张卡的 `board` 要一路带着**:卡可能在这件活自己的 `wi_<id>` 板上(ADR 0087 一活一板),
   > **不在项目板上**。后面 `work_context` / `work_signal` / `work_alive` 都要传 `board=<这张卡的 board>`,
   > 不传就会去项目板找、查无此卡。响应里若有 `truncated` / `failed_boards` / `unattributed`,
   > **如实转达一句**,别当成"没活了"。

2. **逐卡按角色起 subagent(≤3 并行)**:对每张卡
   - `work_context(id, board=<这张卡的 board>, session=true)` 取得统一 `SessionEnvelope`。将其中
     `subject`、`context` 和 `runtime_policy` 作为该 subagent 的 active session context;按 inventory
     按需读引用,不要在命令侧重拼 guide/instructions/inventory。Card 附件仍用 `fetch=<filename>` 另取;
   - **确保 assignee 在本项目 squad**:所有 OC 角色都已加载(全加载),但 **PreToolUse 门**会 deny 不在本项目
     squad 的角色。若 `@<assignee>` 被门挡(`permissionDecision:deny`)→ 先 `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/lib/squad-sync.py" enable <assignee>`(写脑 squad + 缓存,**门 live 读 → 同会话即时放行,无需重启**),再 spawn。拆卡时 orchestrator 也应只派给会留在 squad 的角色。
   - **spawn `@<assignee>` subagent** 干**这一张卡**,spawn 时**临场注入 card 收窄壳**:
     「只做这张卡(id/title/body + 父卡结果);**不碰 board/brain-mcp**(I/O 归 driver);发现别角色/跨项目的活只在结果里 suggest,**不自建卡、不自建 WorkItem、也不自己拆卡**(ADR 0084 把 `workitem_create`、ADR 0089 把 `team_commit` 都开进了手面 —— wire 上给了能力,纪律在这里挡:被 spawn 的手一律不许自己登记新业务项、更不许自己往板上落一整张子图,只 suggest。这条不是重复啰嗦 —— `team_commit` 一次能落**一整张 DAG**,递归 spawn 下去就是图爆炸);只在本卡 scope 内行动;执行中撞到边界情况**被迫偏离卡内计划 → 选保守方案、结果里列 `Deviations:` 一条、继续干**,不停下等人」。
     (profile 文件本身是纯 spec,收窄壳在这里加,不写死进文件——ADR 0038。)

3. **真干不下去 → `blocked`**:缺信息 / 环境不对 / 依赖拿不到 / 要我选方向 → `work_signal(task_id=id, run_id=…, board=<这张卡的 board>, sig="blocked", reason=…)`,chat 告诉我卡在哪。这是“**我需要你给个东西才能继续**”的信号,**不是风险审批** —— 能自己判断的一律自己干。

4. **回写(经 bridge)**:每卡完成 → `work_signal(task_id=id, run_id=<work_next 给的>, board=<这张卡的 board>, sig="done", result="<一句话>")`(失败 `sig="failed"`)。bridge 下一拍原生 complete/block(run-id 守卫)。run_id 与 board 都必须用**本卡的**;带 project 调过就同带。**手不直接 complete / 不写 board**。

5. **收尾**:汇总"X 完成 / Y 阻塞待你裁决 / Z 失败",一句话报我。

> `/work <卡号>` = 同 A,但只领并干那张指定卡(work_context(卡号, session=true) → 确保 assignee 在 squad(门挡则 enable,即时)→ spawn → work_signal)。
> ⚠️ 直接给卡号时**你没有 board**(没经 work_next)。先 `work_next` 拿到那张卡的 board 再用;
> 拿不到就明说找不到这张卡,**别去猜板名** —— 猜错会连到一个空库(`connect()` 对未知 board 会静默新建)。
> 跨界发现、以及 subagent 结果里的 `Deviations:`(计划偏离),都由 driver 用 `work_report kind='discovery'` 逐条记录,不自己建卡——留痕供事后审,不打断执行。

## B. `/work plan [<orchestrator>] <目标 | workitem-ref>` — 让这件活的执行图存在

**`plan` 不是"创建卡",是"让这件活的执行图存在"**(`kubectl apply` 的 create-or-extend 语义)。
**任何手都能跑**(ADR 0089:规划发生在领卡之前/之外,不在执行路径上)。大脑仍是 board 的唯一写者
(ADR 0009),变的是**谁能请求**,不是谁能写。

**上板必有 WorkItem** —— 两种参数形态自然分流,你不用表达用哪种:

| 你给的 | 发生什么 |
|---|---|
| `<新目标>` | 先建一件 WorkItem(连带 root 卡),再在它下面拆 |
| `<workitem-ref>` | 在**那件活**上落卡:没子图就建、**有子图就追加** |
| root 卡已终态 | **明确报错**,不是静默无操作 |

> **规则一句话:不上板 → 什么都不建,直接干。上板 → 必有 WorkItem。中间不存在第三态。**
> 改造前 `/work plan <裸目标>` 会直接往项目板落**游离卡** —— `workitem_list` 查不到它们,
> 业务视图静默少报正在进行的活。现在收口了。

⚠️ **MCP 瞬断先重试,别立刻回头问人(F8,3 次实测:headless 会话偶发"工具已加载但调用不通")**:遇到 brain-mcp 调用报连接/超时类错误,先原样重试一次(隔几秒);连续两次才如实报告并停手。瞬断当故障处理 = 白白把活卡在半路。

⚠️ **先问:这要不要上板?**(card-sources §0 边界纪律)——单人·当场·一气呵成的活 → **别上板,直接做最丝滑**;只有**跨边界**才值得付协调成本:① 跨时间(留着改天/换会话)② 跨手(派 Codex/远程/partner)③ 跨视野(要人看见/协作)。默认本地干活无命令(`/team enable` 组好队直接聊)。**这条判据没变** —— 变的只是"决定上板之后,它一定落在一件 WorkItem 里"。

**软分派(选模式 = 你读这句话的颗粒度)**:
- **一句话 / 明显单件** → **单卡 park**:直接草拟**一张**卡(= 旧 `/track`),跳过下面的编排器/两阶段机器。
- **较大目标** → **完整拆解**:走下面流程。

**完整拆解流程**:
1. **加载路由契约(一次,整段复用)**:优先读 `team://surface/{project}` —— 拿**本项目 roster(角色名+描述)**。路由面 = **角色描述本身**(ADR 0033;不再返回原生 decompose 私有 prompt)。
2. **选编排器(多编排器,非 cto 专属)**:能拆卡 = 持 `kanban-orchestrator` 能力的角色(cto 是默认/通用那个,领域编排器可在各自域拆)。`[<orchestrator>]` 显式点名则用它,否则按目标域路由到合适的编排器。
   - **大团队两阶段路由(奔 100+)**:先按 division 判归哪个部门 → 用 `team_surface(project=…, scope="division ~ <部门>")` 做 scoped 查询,在部门子树(~7 角色)里拆,把 1-of-100 降成 1-of-12 + 1-of-7。
3. **拆解草案 → 讲给我 → 改**:**草拟前先抽未知(最多 2-4 问)**——只问"答案会改变拆法"的问题(架构走向 / 边界取舍 / assignee 选择 / 验收标准),一次一问;答案显而易见的、目标里已说死的**别问**,没有就直接草拟(0 问是常态)。关键问答结论**摘进对应卡的 body**(手执行时看得到,不靠会话记忆)。然后进 `@<orchestrator>` 视角,把目标拆成 subtasks(每个 title/body/assignee/depends_on),**摊给我看**;我给意见(换角色/合并/拆分/删某块),同一段对话里改(我的意见全在)。
4. **我显式点头才落卡**:`team_commit(subtasks=[…], goal=… 或 workitem_ref=…, planner_ref="agent://<你是谁>")`(大脑单写者,ADR 0009;assignee 自动校验/改写到真 profile)。**绝不因为带了参数就自动落**——软分派只决定草案,真写等我看过草案。落完报我:哪几张卡(id)+ 哪件活(`workitem_ref`)。
   - **在已有的活上继续拆就传 `workitem_ref`**,别传 `goal` —— 传 goal 会**再建一件新的 WorkItem**,同一件事被记成两件。
   - **`planner_ref` 必须自报**(ADR 0089 ③):你是哪个规划者,写成 `agent://<标识>`(例:`agent://cc-opus`、`agent://codex`)。规划权开给任何手之后,这是**唯一**能事后分辨"这张图是谁拆的"的东西;不填就会落到默认值上,多规划者并行时等于没有溯源。它写进这件活的 `planner_ref` 字段,与 `created_by_ref`(谁的活)是两根不同的轴——**A 帮 B 拆 B 的活**是合法场景。
   - ⚠️ **拆卡契约会显式报错**(ADR 0089 ④):非 dict 项 / 空 title / 越界·自环·**成环**的 `depends_on`,一律带 `subtasks[i]` 下标回错并**整批拒绝、零落卡**(不再静默丢弃)。拿到 `invalid_subtasks` 就照着 index 改完重提,别以为"落了几张是几张"。
   - ⚠️ **返回值里有 `handback_note` 就一字不落地转达我**:它会区分 Hermes resident-triggerable、CC/Codex 需领取与无法路由的卡。resident 只表示可被明确触发，不表示卡存在就会自动执行。
   - ⚠️ 返回值里有 `warnings` 提到**占位验收标准**(自动建 WorkItem 时会有),也要转达 —— 那件活的验收判据还是空的,得去补。
5. 之后 CC/Codex 等手经 `/work` 领取;Hermes 角色由 Gateway/cron/外部事件明确启动 resident run。要在同一件活上再加卡 → `/work plan <workitem-ref> <补充目标>`(**追加**,不会重建)。

> 兼容规则:如果用户输入的是普通目标,而不是明确要 `plan/new/items/<卡号>` 这些域操作,不要强迫他理解本命令树;改走 `/do <原话>` 的一屏预演。

## C. `/work new <目标>` — 起草并建 WorkItem(ADR 0084)

建的是**业务项**,不是卡。**手动建 ≠ 手动填** —— 6 个必填字段由你从会话上下文起草,我只做改 + 点头。

⚠️ **先问:这值不值一个 WorkItem?** WorkItem = **一次完整业务改变 + 整体验收**,可跨多张卡、跨天。
单人·当场·一气呵成的小改 → **别建**,直接做。只有**跨边界**才值得付登记成本(跨时间 / 跨手 / 跨视野)。
判据同 `/work plan` 的上板纪律(card-sources §0),别因为有了命令就把它变成 WorkItem 生产机。

1. **起草**(不要问我填空):从当前会话上下文 + `.oc/project.json` 推出这 6 项 ——
   - `title` / `objective` —— 一句话标题 + 这次要达成的业务改变
   - `project_ref` —— 默认取 `.oc/project.json` 的 slug,别问
   - `goal_refs` —— **必填**。从项目现有 goal 里选;推不出就走第 3 步
   - `success_criteria` —— 可判定的验收条件(不是"做完",是"怎么算做完")
   - `constraints` —— 边界/不做什么
   - `labels` —— 分类键值
2. **摊给我看 → 显式点头才写**:整份草案贴出来,我改(改字段/换 goal/砍范围)。
   **绝不因为我打了 `/work new` 就自动落** —— 同 `/work plan` 第 4 步的纪律。
   点头后先调 `approval_prepare(source="command:/work", confirmation_id=<request_id>, target_refs=[<project_ref>])`,
   再调 `mcp__brain-mcp__workitem_create(request_id=<本次唯一>, …,
   approval_ref=<approval_prepare.approval_ref>, approval_choice="once", approval_source="command:/work")`。
   `request_id` 是幂等键,重试同一次起草必须复用同一个,别每次重新生成;
   approval 也只在同一次确认重试中复用,不要另造 confirmation id。
3. ⚠️ **`goal_refs` 推不出来时,如实说,别糊弄**:项目还没有 goal → create 会失败。
   **绝不硬编空数组或瞎编一个 goal ref 去骗过校验**(拿不到就是 `null`,不是 `0`)。
   正确做法:告诉我"这个项目还没 goal,先去座舱建 goal_upsert"(声明层写是 cockpit-only,手面没有)。
4. **落完报我**:WorkItem ref + 它绑的 root card。之后要拆成可执行的卡 → 走 `/work plan`。

> 建完**不自动拆卡**。WorkItem 是业务边界,拆卡是另一次判断(且要选编排器),两步分开。

## D. `/work items` — 看本项目的业务项

1. `mcp__brain-mcp__workitem_list(project_ref=<当前项目>)` —— 列业务清单(status/title/验收状态)。
2. 要看某一个的执行进展 → `mcp__brain-mcp__workitem_get(workitem_ref)`,它带一份从 root 图派生的
   **有界**执行摘要(卡数/各状态计数/涉及角色);`truncated` 为真要如实说,别当成全部。
3. 空 → 一句"这个项目还没有 WorkItem",结束。

> ⚠️ **改不了、验收不了、取消不了** —— `workitem_update` / `accept` / `cancel` 是座舱专属(ADR 0084:
> 按 intake vs 变更切)。手面搜不到这三个工具是**设计如此**,不是故障;有这类诉求如实告诉我去座舱,
> **别试图用别的工具绕**。
