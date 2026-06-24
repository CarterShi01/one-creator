> ⚠️ **历史调研档(已归档 · 非现行真相源)。** 一次性调研/设计快照,反映写作当时认知。系统现状以 [`../../design/`](../../design/) 为准(尤其 system-model.md / team-roster.md);本文只供「怎么来的 / 更深背景」追溯。归档 2026-06-18(调研资产去锚定,见 ADR-0027)。 OC vs Hermes 一次性审计;缺口结论已进 README §2 + ADR 0016。

# OC vs Hermes 走对 / 走偏审计

> 审计对象:One-Creator 在 Hermes 之上落的所有 glue。判据 = 官方 Hermes 能力地图 + OC 1:N 最终模型(头号结论:Hermes 原生几乎给全 1:N 脊柱;OC 真该自建的薄 glue 只 3 类:① 学习闭环回脑 ② async 外部手桥+run-id guard ③ as-code 一致性)。证据全部来自逐文件 Read/Grep + 官方文档 reference/hermes-docs/。
> 方法:workflow `oc-vs-hermes-audit`(8 agent)——6 路并行证据审计 → 综合记分卡 → 对抗评审(见文末)。

## 总判

OC 整体方向是对的,而且对得相当扎实:它真的在按"glue-only + 不锁死"做,而不是嘴上说说。六区证据合起来:OC 落在 Hermes 之上的绝大多数件,要么是正确地骑原生(roster→gen-profiles→profile.yaml description 喂原生 decomposer 路由、tools.yaml 编进原生 mcp_servers、a-browser/a-win/a-cu 纯 config-only 接第三方手、up.sh 两层 build + pin 是干净上游祖先、CC overlay 不碰 vendored 源),要么是精准填了 1:N 模型钉定的 3 类真缺口(brain-mcp 桥跨机异步外部手 = 缺口#2;workflow.py 补原生没有的可复用 DAG 定义层;ADR/workflow/roster 双向不变式 CI = 缺口#3;memory_tools + reflux deposit + runlog-export 补缺口#1 学习回脑的确定性那半,且记忆真相源全留 git-backed markdown 不锁进任何 vendor DB)。

最大的"对"是架构纪律本身:vendor 改动全在可重放 patch/fork、零处碰 prompt_builder/system_prompt 核心,ADR 0016 主动删掉自研 router/keyword/governance_check 退回原生 —— 这是反造轮子的决策。

最大的"偏"集中在两点:(1) **reflux_replay** 绕开官方 post_llm_call/MemoryProvider 缝、改 POST :8642 chat-completions 当假对话轮灌记忆,且锚死 api_server.py:1010 内部 skip_memory 默认值 —— OC 自己的 README §2.1 已写"别再绕 :8642",这是明确 reinvented-wheel + 升级即裂；(2) **team 层的 advisor.py + capability-descriptions.yaml + 周 cron** 重造原生 skill 发现/推荐生态,且 advisor 还把生成索引写进 LIVE SOUL.md = fork-class 运行态写入。其余是几处可控漂移(ADR 0021 的 USER.md 保鲜机制代码不存在;gtm/researcher 角色重叠未合并)和需创始人拍板的决策点(lark_notify vs 原生飞书卡片审批、7 硬门 SOUL 软提示 vs pre_tool_call 硬门、pure-chat 正交)。

## 记分卡

| 子系统 | 走对 | 走偏 | 待核 | 一句判语 |
|---|---|---|---|---|
| brain-mcp | 9 | 2 | 1 | 教科书级薄缝;唯一硬偏是 reflux_replay 绕 :8642,plan HITL 门用关键词近似 |
| team-ops | 5 | 4 | 2 | as-code 脊柱+checkup 走对;advisor+capability-catalog+周cron 重造原生发现面,且写活 SOUL |
| workflows | 6 | 0 | 2 | 全对:无状态 DAG 定义层,触发/gating/spawn 全下放原生,无第二调度器 |
| memory-reflux | 4 | 1 | 2 | deposit/runlog/记忆不锁死全对;replay 仍绕缝 + ADR 0021 USER.md 机制漂移 |
| hands-bridge | 5 | 1 | 1 | bridge 是 async 外部手缺口的标杆;a-* 零自研;lark_notify 身份/审批面待对齐原生 |
| vendor-deploy-gov | 8 | 1 | 0 | 最健康:patch/fork 可重放、零碰核心 prompt、ADR/CI 不变式精准;pure-chat 正交可商榷 |
| **合计** | **37** | **9** | **8** | 方向对、纪律强;偏点集中在 reflux_replay 与 team 发现层重造 |

## 走对了、该继续 + 优化

### 脊柱级(继续,别动)
- **roster.yaml → gen-profiles.py → 原生 profile.yaml description 即路由面**(team/scripts/gen-profiles.py:80-91, install-team.sh:42-60)。原生 kanban_decompose 按 profile description 匹配派工,OC 在喂这个面而非替换。
- **tools.yaml 编进原生 config.yaml mcp_servers**(team/tools.yaml + gen-profiles.py:98-100)。as-code 声明编译进原生 MCP 面,非平行 runtime。优化:加 driver_layer/identity_class 字段。
- **a-browser/a-win/a-cu 纯 config-only 接第三方 MCP server**(docs/windows-vps-build-runbook.md:144-156)。零自研 server。
- **up.sh 两层 build + 幂等 git apply**(scripts/up.sh:18-52)。无原地改 vendored 源,patch 是 durable 真相源。
- **pin 解耦健康:hermes-agent pin 是干净上游祖先,改动只在 hermes-patches/**(README.md:12-17)。

### 3 类真缺口的正确薄 glue
- **缺口#2 bridge.py**(brain-mcp/bridge.py:53-119):代持原生 run + 心跳 + crash/stale 复用 + 拉式 cancel + run-id guard。原生 autonomous-ai-agents skill 是同步 shell-out 无持久无守卫。优化:把 hermes-patches/0001 推上游 PR。
- **kanban_get/attachment_get 对外部手暴露**(brain-mcp/kanban_tools.py:66-256):原生 hermes mcp serve 只暴露 10 个 messaging 工具且 stdio-only,跨机手拿不到 kanban/worker-context。
- **run-id guard cancel 通道**(brain-mcp/kanban_tools.py:167-234):复用原生 expected_run_id 守卫,补原生 SIGKILL 够不到远程手的拉式 cancel 半边。
- **缺口#3 as-code 一致性 CI**(adr/scripts/validate-adr.py, workflows/scripts/workflow.py:132-210, team/team-ops/checkup.py):原生只有 description 无漂移即红机制;score_native import 真原生 _SYSTEM_PROMPT 评描述 = 评机制不造 router。
- **缺口#1 学习回脑确定性半**(brain-mcp/memory_tools.py:117-141, reflux.py:62-83, runlog-export:212-215):memory_tools 只补原生缺的 projects/<slug>/memory.md、NEVER 写 MEMORY/USER;deposit 复用 memory_write;runlog-export 骑官方 on_session_end hook;记忆真相源全 git-backed markdown,刻意没上 Honcho/Mem0 = 服务"不锁死"。

### workflow 定义层(全对)
- **workflow.py 无状态 DAG 模板**(workflows/scripts/workflow.py:214-329):instantiate 走 create_task(parents=),触发下放 cron --no-agent --script,gating/spawn 归原生 recompute_ready/dispatcher。已核实原生无 workflow_templates 表/loader/CLI,create_swarm 只是固定硬编码拓扑。

### vendor/治理(最健康)
- **ADR 0016 主动退役自研 router/keyword/governance_check**:删轮子决策,反造轮子。
- **CC overlay per-profile CLAUDE_CONFIG_DIR shim 烤进镜像不碰 vendored 源**(docker/hermes-agent/Dockerfile)。

## 走偏了(按严重度排)

### 严重度 1 — reinvented-wheel + lock-in,OC 自己建模已点名
**1. reflux_replay 绕 :8642 chat-completions 灌记忆** [reinvented-wheel + lock-in-risk / conf:high]
- 证据:brain-mcp/reflux.py:13-19,117-199 —— POST 到 :8642 /v1/chat/completions,靠 API server agent skip_memory=False 触发记忆;docstring 锚死 api_server.py:1010 内部行号/默认值。
- 偏因:官方缝是 post_llm_call hook(reference/hermes-docs/user-guide/features/hooks.md:590-634 的 sync_memory 示例几乎逐字)+ MemoryProvider.on_memory_write + pre_llm_call。README §2.1 明写"别再绕 :8642"。现做法多烧一次 LLM + 依赖内部默认值,升级即裂。
- 迁回:按 README §5 P1 改写成 post_llm_call hook / MemoryProvider plugin;deposit 半不动。

### 严重度 2 — 重造原生发现/推荐面 + 运行态写入  ✅ 已解决(ADR 0035,2026-06-20)
> **#2/#3/#4 一并落地:advisor.py(build/advise/list/show)+ capability-map 产物 + register-capability-cron.sh +
> chief-consultant SOUL 注入块全删。** critic 担心的"别直接删 advise(原生无 dry-run CLI)"已被满足:`team_surface`
> 暴露原生 `kanban_decompose` 的 `system_prompt` + 实时 roster = 正是那个只读 dry-run shim,座舱 Opus 套它读
> = 同源推荐,无平行 recommender。advisor.py 仅保留 equip 引擎(→ `team/scripts/equip.py`)。详见 ADR 0035。

**2. advisor.py 'advise' + chief-consultant 重造原生 decompose 推荐** [reinvented-wheel / conf:medium] — ✅ 删,改 team_surface+Opus 同源。
- 证据:team/scripts/advisor.py:233-260。原生 kanban_decompose 已按同 description + 同 LLM 路由,advise 是平行手搓 recommender。

**3. capability-descriptions.yaml + register-capability-cron.sh 手维护目录 + 周 cron web-search** [reinvented-wheel / conf:medium] — ✅ cron+图谱产物删;capability-descriptions.yaml 降级为 equip.py 的 skill 描述源(不再是"图谱")。
- 证据:team/capability-descriptions.yaml + register-capability-cron.sh。README §1 明确不该造能力累积引擎;skill 描述已在 SKILL.md frontmatter。

**4. advisor.py _inject_soul 写 LIVE SOUL.md** [fork-risk / conf:medium] — ✅ 删 _inject_soul + 注入块;chief-consultant 改读实时 roster,as-code 单向纪律恢复。
- 证据:team/scripts/advisor.py:169-186。原生纪律是单向 git→机器经 install-team,runtime 从不碰;build 脚本伸进 live HERMES_HOME 改 SOUL 绕过此纪律。

### 严重度 3 — 漂移
**5. ADR 0021 'USER.md 经桥保鲜' 机制代码不存在** [drift-inconsistency / conf:high]
- 证据:docs/adr/0021-*.md:79,102,120 标✔;但 server.py:483-495 只有 scope=project|global,memory_tools.py:119 显式 NEVER 写 USER。代码不写 USER 其实对(README §4.5 语义错配),漂移在 ADR 文本。修:改 ADR 标注为未实现且不打算实现。

**6. gtm/researcher 角色重叠 sensor 在响但 fix 未落** [drift-inconsistency / conf:medium]
- 证据:STEWARDSHIP.md §3 说该 merge 但 change-log 无合并;roster.yaml 仍带重叠 gtm 角色,是 65-70% 路由地板根因(README §4.2)。修:按 playbook 合并,单跑 gate。

## 待核 / 需决策

- **memory_* 第二记忆面是否滑向真相源分裂**(brain-mcp/memory_tools.py:77-201):projects/*.md 与原生 MEMORY 两套真相源边界纪律是否够清晰。
- **reflux deposit advisory-only 自动性**(team/bridge/cc/hooks.yaml, ADR 0021):靠 CC 自觉调用,兜底 CI 未落,比 post_llm_call 弱。
- **lark_notify vs 原生飞书 gateway 卡片审批**(brain-mcp/lark_notify.py, feishu.md:278-307):现薄并行有理由,但审批未骑原生卡片;README §0#4/§5 P4 待决策。
- **plan_tools HITL 门关键词近似**(brain-mcp/plan_tools.py:91-116):自标不完备;官方 pre_tool_call hook 才是确定性门(README §4.3)。
- **7 硬门 SOUL 软提示 + CC bypassPermissions**(gen-profiles.py:39-46):主动选软路径,README §4.3 说该 pre_tool_call 硬门。
- **27 角色 roster 对单产品是否过早**(team/core/roster.yaml):多 optional 角色从未被路由,稀释描述空间;sizing 题。
- **selftest_workflow.py 真覆盖**:未逐行核实。
- **Windows VPS 桥成熟度 vs N=1**:persona-b 槽位预留但仅 1 个在跑。

## 纠偏行动清单(按 ROI)

1. **[高·低工]** 修 ADR 0021 USER.md 漂移(纯文档,消除 status↔现实漂移)。
2. **[高·中工]** reflux_replay 迁官方 post_llm_call/MemoryProvider 缝,去 api_server.py:1010 锚死(去 lock-in);deposit 不动。
3. **[高·低工]** 合并 gtm/researcher 重叠角色 + 砍从未路由到的 optional 角色,单跑 gate(README P0#2)。
4. **[中·低工]** advisor _inject_soul 停止写 LIVE SOUL,改写 team/roles/*.md 经 install-team。
5. **[中·中工]** 退役 advise + capability-descriptions.yaml + 周 cron,迁原生 skill tap/search/Hub(README §5 P2)。
6. **[中·中工]** identity 红线 + plan HITL 门迁 pre_tool_call 硬门,封号红线不经 LLM(README P0#1/§4.3)。
7. **[低·低工]** hermes-patches/0001 作为上游 PR 推社区,净化最后一处 vendor core 改动。
8. **[决策项]** 飞书 lark_notify vs 原生卡片审批;reflux deposit 兜底 CI 是否补;pure-chat 在 N 个位数时是否值得维护。

---

## 对抗评审修正(critic)

独立 critic 复核了每条承重判定:**没有"正确 glue 被误判成造轮子",也没有"该判走偏却放过"——本审计不是橡皮图章,判定扎实。** 三处微调:

- **(A) bridge.py 保持 correct-glue,不要降级成 fork-risk。** 其 `hermes-patches/0001` 虽改了 vendored core `kanban_db._default_spawn`,但是**严格 gated no-op**(stock Hermes 下 `return None`,除非设 `kanban.handoff_worker_cmd`)+ 复用整条原生 worker 生命周期(非平行 fork)。这是缺口#2 的教科书填法;正确动作 = 作为上游 PR 推出去净化,**而非**当成发散 fork。
- **(B) advisor #2 判定对,但补救别写"删"。** 原生 `kanban_decompose` **没有暴露 dry-run / 只读推荐 CLISURFACE**(它是真实建卡时跑的)。所以 advise 的"做 X→谁该做"咨询不能一行换成 `decompose --dry-run`。干净修法 = (a) 给原生 decompose 加薄只读 dry-run 包装,或 (b) chief-consultant 改成 decompose 路由输出的**只读 shim**——不是直接删。
- **(citation/镜像)** #1 判定的官方依据 `post_llm_call` 在 `reference/hermes-docs/user-guide/features/hooks.md`(已核实**在镜像里**,critic 的"镜像漏页"担心为虚惊;hooks.md + post_llm_call 内容齐)。

**critic 净结论:无判定需翻案。** 最强的"非橡皮图章"信号 = ADR 0016 主动**删掉**自研 router/keyword/governance_check 退回原生(代价不小的反造轮子决策),本审计正确给了高权重。
