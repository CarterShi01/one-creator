---
description: "OC 工作模式(看板/卡):/work 领卡执行 · /work plan 拆卡落板(软分派/硬落卡)· /work <卡号> 干指定卡"
argument-hint: "[plan [<orchestrator>] <目标> | <卡号> | [n] [project]]"
# surfaces 退役(flat-artifact-kinds):投哪些手 = resources.yaml hand label + capability-matrix。不进 Hermes(动词在 Hermes 是原生,见 README)。plan 段=座舱面(team_commit cockpit-only)。
---

# /work — OC 工作模式(看板 / 卡)

`/work` 管【看板上的卡】(队伍的事归 `/team`)。三态,按 `$ARGUMENTS` 分派:
- **`/work`**(无参 / `[n] [project]`)→ 领下一张派给我的 ready 卡执行(A)
- **`/work plan [<orchestrator>] <目标>`** → 拆卡落板(B,座舱面)
- **`/work <卡号>`** → 干指定的某张卡(= A 但只那张)

> ⚠️ `run_id` / `work_signal` / `board` / squad 这些是机制细节,**你内部处理掉,别要用户管、别打印**。

## A. `/work` — 领卡执行(交互式 ②;全程不开 headless、不直接写 board 结构)

1. **拿我的活**:调 `mcp__brain-mcp__work_next(project=$2)`(没传就按 cwd 自动)。列出**已被 bridge 代持、正等人干**的卡(各带 `id`/`title`/`run_id`/`assignee`)。取前 **$1**(默认 3)张。空 → 一句"现在没有等我的卡",结束。
   > (这些卡是 running、被 bridge 占着,不在 ready 队列,所以用 `work_next` 而非 `recall_board`。)

2. **逐卡按角色起 subagent(≤3 并行)**:对每张卡
   - `work_context(id)` 取完整上下文(body + 父卡 handoff summary;附件传 `fetch=<filename>`);
   - **确保 assignee 在本项目 squad**:所有 OC 角色都已加载(全加载),但 **PreToolUse 门**会 deny 不在本项目
     squad 的角色。若 `@<assignee>` 被门挡(`permissionDecision:deny`)→ 先 `python3 ~/.claude/hooks/lib/squad-sync.py enable <assignee>`(写脑 squad + 缓存,**门 live 读 → 同会话即时放行,无需重启**),再 spawn。拆卡时 orchestrator 也应只派给会留在 squad 的角色。
   - **spawn `@<assignee>` subagent** 干**这一张卡**,spawn 时**临场注入 card 收窄壳**:
     「只做这张卡(id/title/body + 父卡结果);**不碰 board/brain-mcp**(I/O 归 driver);发现别角色/跨项目的活只在结果里 suggest,**不自建卡**;只在本卡 scope 内行动;执行中撞到边界情况**被迫偏离卡内计划 → 选保守方案、结果里列 `Deviations:` 一条、继续干**,不停下等人(撞 7 硬门除外)」。
     (profile 文件本身是纯 spec,收窄壳在这里加,不写死进文件——ADR 0038。)

3. **撞 7 硬门 → 停**:7 硬门是手的全局规则(你的 SOUL / CLAUDE.md)。permission 全放宽=全靠自觉:push/merge 主干 · 删数据 · 花钱 · 对外发送 · 改凭证 · 民族语言法务 · 上线部署 → **绝不执行**,改 `work_signal(task_id=id, run_id=…, sig="blocked", reason=…)`,chat 告诉我等 YES。

4. **回写(经 bridge)**:每卡完成 → `work_signal(task_id=id, run_id=<work_next 给的>, sig="done", result="<一句话>")`(失败 `sig="failed"`)。bridge 下一拍原生 complete/block(run-id 守卫)。run_id 必须用本卡的;带 project 调过就同带。**手不直接 complete / 不写 board**。

5. **收尾**:汇总"X 完成 / Y 撞门待 YES / Z 失败",一句话报我。

> `/work <卡号>` = 同 A,但只领并干那张指定卡(work_context(卡号) → 确保 assignee 在 squad(门挡则 enable,即时)→ spawn → work_signal)。
> 跨界发现、以及 subagent 结果里的 `Deviations:`(计划偏离),都由 driver 用 `work_report kind='discovery'` 逐条记录,不自己建卡——留痕供事后审,不打断执行。

## B. `/work plan [<orchestrator>] <目标>` — 拆卡落板(座舱面)

把目标拆成看板卡(源头②:借 CC 的 Opus 拆、大脑当单写者)。**只 founder 座舱(:8932)可调**;打工手跑会得到干净"不在本面"(team_commit 是 cockpit-only)。

⚠️ **先验面,再下结论(2026-07-08 实测教训:座舱会话曾自认打工手,工具明明在却不试)**:开场 hook 会注入【面身份】;没看到就 `ToolSearch select:mcp__brain-mcp__team_commit`——**搜得到 = 你就在座舱,直接走落卡流程**;确实搜不到才是打工面,如实告知去座舱。绝不凭"我是编码手"的直觉放弃。

⚠️ **MCP 瞬断先重试,别立刻回头问人(F8,3 次实测:headless 会话偶发"工具已加载但调用不通")**:遇到 brain-mcp 调用报连接/超时类错误,先原样重试一次(隔几秒);连续两次才如实报告并停手。瞬断当故障处理 = 白白把活卡在半路。

⚠️ **先问:这要不要上板?**(card-sources §0 边界纪律)——单人·当场·一气呵成的活 → **别上板,直接做最丝滑**;只有**跨边界**才值得付协调成本:① 跨时间(留着改天/换会话)② 跨手(派 Codex/远程/partner)③ 跨视野(要人看见/协作)。默认本地干活无命令(`/team enable` 组好队直接聊)。

**软分派(选模式 = 你读这句话的颗粒度)**:
- **一句话 / 明显单件** → **单卡 park**:直接草拟**一张**卡(= 旧 `/track`),跳过下面的编排器/两阶段机器。
- **较大目标** → **完整拆解**:走下面流程。

**完整拆解流程**:
1. **加载路由契约(一次,整段复用)**:`mcp__brain-mcp__team_surface(project=<当前项目>)` —— 拿**本项目 roster(角色名+描述)**。路由面 = **角色描述本身**(ADR 0033;不再返回原生 decompose 私有 prompt)。
2. **选编排器(多编排器,非 cto 专属)**:能拆卡 = 持 `kanban-orchestrator` 能力的角色(cto 是默认/通用那个,领域编排器可在各自域拆)。`[<orchestrator>]` 显式点名则用它,否则按目标域路由到合适的编排器。
   - **大团队两阶段路由(奔 100+)**:先按 division 判归哪个部门 → `team_surface(project=…, scope="division ~ <部门>")` 在部门子树(~7 角色)里拆,把 1-of-100 降成 1-of-12 + 1-of-7。
3. **拆解草案 → 讲给我 → 改**:**草拟前先抽未知(最多 2-4 问)**——只问"答案会改变拆法"的问题(架构走向 / 边界取舍 / assignee 选择 / 验收标准),一次一问;答案显而易见的、目标里已说死的**别问**,没有就直接草拟(0 问是常态)。关键问答结论**摘进对应卡的 body**(手执行时看得到,不靠会话记忆)。然后进 `@<orchestrator>` 视角,把目标拆成 subtasks(每个 title/body/assignee/depends_on),**摊给我看**;我给意见(换角色/合并/拆分/删某块),同一段对话里改(我的意见全在)。
4. **我显式点头才落卡(硬门)**:`mcp__brain-mcp__team_commit(subtasks=[…], goal=…)`(大脑单写者,ADR 0009;assignee 自动校验/改写到真 profile)。**绝不因为带了参数就自动落**——软分派只决定草案,真写等我 YES。落完报我:哪几张卡(id)+ 哪个板。
5. 之后走 dispatcher → bridge → `/work` 执行。可再 `/work plan <子orchestrator> <子目标>` 递归往下,子树落同板(深度无限 = 看板 orchestrator 链)。
