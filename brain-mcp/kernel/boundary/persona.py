"""brain-mcp · persona gate — enforce ADR 0011 "hand 面失明" + 三层纵切的面边界。

ADR 0112/0113 后，Hermes、Claude Code 与 Codex 都是 Brain MCP 的 Hand 客户端；
Hermes 另具 Resident Agent Provider 生命周期，但不拥有业务 authority。
ADR 0011 says the hand must be 失明 (can't see the whole board/team) +
can't write control structure. Brain 是统一业务写入门，Backlog/oc.db 是执行状态 authority。

三层纵切(docs/design/5-surfaces/cockpit.md §9):brain-mcp = L2 意图层；Project Intent
增加一组 Project 内部规范图工具（读面供 Ask，Dream/写面由座舱治理），原生原语下沉为 cockpit-only。机制(最小、零 Hermes
侵入):服务按 env `OC_MCP_PERSONA`(默认 `hand`)跑成 ONE persona,server.py **条件注册**——
手 persona 只注册 `HAND_SURFACE` 声明的窄面；其中看板写原语仅保留按创建/作废对称
放行的 `kanban_cancel` 与 HITL 解阻口，已被四条 Card 边取代的自由评论流不再出现。
其余降级原语、WorkItem 的 update/cancel 连出现都不出现。
要肥面(founder 座舱):跑第二个 `OC_MCP_PERSONA=orchestrator` 实例,独占 tailnet 端口(:8932)。

总原则:**写/动作类经 L1 命令;只读 recall_* 可直调**。`recall_board` persona-aware——手上只回本人卡
(my_work 行为),整板视图(view≠mine)非 orchestrator 即 denied,守住 ADR 0011 失明。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_KERNEL = os.path.dirname(_HERE)
_BRAIN = os.path.dirname(_KERNEL)
for _p in (_KERNEL, _BRAIN):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import disclosure_catalog as DISCLOSURE

# Project Intent 是 Project 内部的规范面(ADR 0109)。Ask 所需的四个只读动作进入手面；
# Dream 与 canonical mutations 只进入座舱。mutation 清单从 domain manifest 派生，
# 不在此复制一份会漂移的 CRUD 表。
PROJECT_INTENT_READ = frozenset({
    "project_intent_get", "project_intent_query", "project_intent_validate",
    "project_intent_ask_context",
})
PROJECT_INTENT_DREAM = frozenset({"project_intent_dream"})
PROJECT_INTENT_MUTATIONS = frozenset(
    DISCLOSURE.mutation_tools(domains={"project-intent"}))
PROJECT_INTENT_INTENTS = (PROJECT_INTENT_READ | PROJECT_INTENT_DREAM
                          | PROJECT_INTENT_MUTATIONS)

# Central Desk 是 principal 的中心文件空间。八件工具的能力面对所有已认证
# Hand 相同;数据面只由 principal_ctx + Storage Desk handle 分区,不按 Hand 名分区。
DESK = frozenset({
    "desk_list", "desk_stat", "desk_read", "desk_write",
    "desk_mkdir", "desk_move", "desk_trash", "desk_restore",
})

# Unattended Runner control plane.  These tools do not broaden Card authority:
# renew/checkpoint are fenced by the same holder+run_id lease, and reads remain
# principal-scoped.  They live in the Hand surface because Runner is a Hand.
RUNNER_CONTROL = frozenset({
    "work_renew", "work_execution_checkpoint", "work_execution_get", "work_executions",
    "work_runner_heartbeat", "work_runner_nodes", "work_runner_kick",
})

# Fixed Workflow producer request.  The caller cannot supply a path, prompt or
# board; Brain accepts only repository-declared, validated mode-a templates and
# remains the Storage writer.  It therefore belongs to the common Hand/Runner
# work plane, not the Provider-local cron control plane.
WORKFLOW_PRODUCER = frozenset({"work_workflow_start", "work_reflux_start"})

# ── L2 意图面(含 Project Intent)——这是 brain-mcp 对外的全部意图工具 ─────────────
# ⚠️ 这个数字此前是 22,而同文件 docstring 写 23 —— 两处**本来就已经对不上**
#    (2026-08-06 加 work_pending/work_respond 时发现)。现在两处都按 `len(INTENTS)` 校准。
INTENTS = frozenset({
    # EXECUTE(work):领卡→读上下文→自陈→回写→存活轮询
    "work_next", "work_context", "work_signal", "work_alive", "work_changes", "work_report",
    "work_pending", "work_respond",
    # ORCHESTRATE(team):路由契约 / 落卡 / 查团队 / 议事 / 资源候选
    #   —— 落卡(team_commit)见 PLAN_INTENTS(手面,ADR 0089);议事仍 cockpit-only(见 TEAM_INTENTS)
    "team_surface", "team_commit", "team_roster", "team_discuss", "team_resources",
    "team_draft_create", "team_draft_list", "team_draft_get", "team_draft_decide", "team_draft_apply",
    # LEARN(learn):学习回流回脑
    "learn_deposit",
    # RECALL(横切只读):记忆 / 笔记本 / 看板；正文由各 Authority Resource 按需读取。
    "recall_memory", "recall_notebook", "recall_board",
    # WORKITEM(业务改变):intake 三件进 Hand(ADR 0084);变更三件 Founder 座舱专属;Panel Bot 仅 create。
    #   关注点台账(ADR 0095)也进手面 —— 它是**报告**不是变更,判据见 HAND_WORKITEM_INTENTS。
    "workitem_create", "workitem_get", "workitem_list", "workitem_update",
    "workitem_accept", "workitem_cancel", "workitem_abandon", "workitem_ledger",
}) | PROJECT_INTENT_INTENTS | DESK | RUNNER_CONTROL | WORKFLOW_PRODUCER

WORK_INTENTS = frozenset({
    "work_next", "work_context", "work_signal", "work_alive", "work_changes", "work_report",
    "work_pending", "work_respond",
}) | RUNNER_CONTROL | WORKFLOW_PRODUCER
LEARN_INTENTS = frozenset({"learn_deposit"})
RECALL_INTENTS = frozenset({"recall_memory", "recall_notebook", "recall_board"})

# 系统全景查询(只读,零副作用)。**三面都给** —— 手、座舱、公网 panel 都可能需要先问
# 「这属于哪根轴、谁管」再决定下一步;不给等于让每只手自己去读 68 篇设计文档。
#
# `activity_query` 与 `infra_query` 成对:一个答期望(声明了哪些机器与席位),
# 一个答实测(它们此刻在干什么、哪些目录还不是项目)。两个都只读、都零副作用。
ARCHITECTURE = frozenset({
    "architecture_map", "architecture_locate", "architecture_impact", "infra_query",
    "activity_query",
})

# 机器侧观测上报。**只在手面**:调它的是装在某台机上的探针与 Runner,带着那只手的
# 准入 token;座舱与公网 panel 不上报观测,它们只读全景。
# 三件都不创建任何业务对象 —— 由候选变成 Project 的那一步走 project 自己的写口。
ACTIVITY_PROBE = frozenset({"activity_beat", "activity_scan"})

# 人对候选的处置。座舱面:它是一次决定,不是一次观测。
ACTIVITY_TRIAGE = frozenset({"activity_dismiss"})

WORKITEM_MUTATIONS = frozenset(DISCLOSURE.mutation_tools(domains={"workitem"}))
WORKITEM_READ_TOOLS = frozenset({"workitem_get", "workitem_list"})
WORKITEM_INTENTS = WORKITEM_MUTATIONS | WORKITEM_READ_TOOLS

# 公网 Panel 的 WorkItem 面(ADR 0071 功能对等 · 2026-08-03 扩)。
# 原本只有 `workitem_create` —— 于是公网**能建一件活,却看不到它、列不出它、验收不了它**。
# 按 ADR 0071 判据这是**功能限制不是安全边界**(「范围保守不是安全,它只是把成本转嫁给用户」),
# 补上 get/list/accept。
#
# ★ accept 敢放行是因为它**改不了事实**:`workitem_service.accept()` 有四道结构性前置 ——
#   ① `expected_revision` 乐观并发 ② 状态必须 active ③ **root Card 必须 done**
#   ④ Artifact Index 必须属于本项目且引用本 WorkItem。它只能给**已经做完**的活盖章,
#   无法凭空跳过执行;且逐次落 records 回执可审。
# ⚠️ update / cancel 仍不放行:那两个改的是**既有工作的范围与验收标准**(update)
#   与**杀掉在跑的活**(cancel)—— 与「给做完的活盖章」不是一档风险。
BOT_WORKITEM_INTENTS = frozenset({
    "workitem_create", "workitem_get", "workitem_list", "workitem_accept",
})

# 手面 WorkItem intake(ADR 0084)。判据不是「读 vs 写」而是【intake vs 变更】:
# 失明(ADR 0011)护的是 worker 干【某张卡】时的收窄,而 intake 发生在领卡之前/之外,不在那条路径上;
# 叠加 ADR 0048「严格度随自治度」—— Mode B(人在 CC/Codex 手工开发)是人闭环,该松。
# ⚠️ update/cancel 刻意不在此:真正危险的不是「多一件要做的事」,而是【改既有工作的范围与验收】。
#    `accept` 已于非顺利路径 W1 单独放开,见 `HAND_ACCEPT_INTENTS` —— 它有四道结构性前置,
#    只能给**已经做完**的活盖章,与 update/cancel 不是一档。
# ⚠️ create 经 create_with_root() 会连带建一张 Backlog root Card —— ADR 0084 已记为**已接受的代价**
#    (缓解:request_id 幂等去重 + work.md 收窄壳挡 spawn 的 subagent 自建;
#     兜底:Brain 业务写入门不破 —— 变的是「谁能请求」)。
# ★ `workitem_ledger`(ADR 0095)在手面的判据接在既有链之后
#   (0011 失明 → 0041 只读咨询 → 0084 intake vs 变更 → 0089 规划在执行路径之外
#    → 非顺利路径 W1 创建/撤销对称):**台账是报告,不是变更**。
#   它不改范围、不改验收标准、不改执行图,只记录"你当初那条现在怎样了";
#   而 `broken` 只会**提高**人的介入,不会降低 —— 一个能自己给自己降低监督的写口才危险。
#   `ack` 同样在手面:人是在 `/next` 里读到 broken 的,让他为了 ack 一条刚读到的东西换面,
#   正是非顺利路径 W1 要消灭的那种摩擦。
HAND_WORKITEM_INTENTS = frozenset({
    "workitem_create", "workitem_get", "workitem_list", "workitem_ledger"})

# 只读团队咨询(读 roster / 资源候选)= 任何手可读 —— 不在执行路径上,不违反失明(ADR 0041)。
READ_TEAM = frozenset({"team_surface", "team_roster", "team_resources"})

# 规划面(ADR 0089)= 把一件 WorkItem 编译成 Card DAG 的入口。**任何手可发起。**
#
# 判据不是「读 vs 写」,也不是 0041 的「只读咨询」——它是写。新判据是
# 【**规划发生在领卡之前/之外,不在执行路径上**】:与 ADR 0084 的「intake vs 变更」同源
# (那条放开的是 WorkItem intake),但作用于编排面。失明(ADR 0011)护的是 worker 干
# **某张卡**时的收窄(窄能力/一卡一作用域/board 钉死),拆卡不在那条路径上。
#
# ★ 为什么不能照抄 0041/0084 的论证:
#   · 0041 放开只读三件时**明确保留**「写/编排(team_commit/team_discuss)仍 cockpit-only」;
#   · 0084 的作用域是 `workitem_*`,**同样没有覆盖** `team_commit`。
#   两条都不覆盖本面,故 ADR 0089 另立判据。
#
# ⚠️ **这条判据必须配一条限定,否则失明被整个拆掉。** ADR 0011 的失明是**两半**:
#   ① 看不见整板/整团队 —— 团队那半 0041 已开,**整板那半仍关**;
#   ② 不能写控制结构   —— 本 ADR **只开规划**,`team_discuss` 仍关。
#   **规划一件新活需要看见团队,不需要看见别人的卡。**
#   `recall_board` 的整板失明由 `app/recall_api.py` 的 `PERSONA.is_orchestrator()`
#   **独立运行时判定**,不依赖面成员关系 —— 故把 team_commit 移进手面不会波及它
#   (2026-08-04 核心机 preflight 已实证)。
#
# 接受的代价(ADR 0089 已逐条判过,别当疏漏):
#   · 手能凭空拆出整张子图 —— 兜底同 0084:**ADR 0009 单写者不破**,brain-mcp 仍是唯一写者,
#     变的是「谁能请求」而非「谁能写」;图爆炸由原生 triage 门 + `work.md` 收窄壳挡(ADR 0038)。
#   · 并发拆同一件活撞 `workitem_store.py` 的 `expected_revision` 乐观并发 → 白烧一轮 LLM,
#     数据不坏。故规划租约是**省钱机制不是安全机制**,后置(ADR 0089 §W4)。
PLAN_INTENTS = frozenset({"team_commit"})

# 撤销/留痕面(非顺利路径 W1)= 手能创建的东西,手就能作废;并且能留下为什么。
#
# 判据是【**对称性**】,一句话:
#   > **你能创建的,你就能作废。创建权与撤销权必须同时授予 —— 否则就是把用户锁在自己造的错误里。**
#
# 这条判据自带边界,不外溢:它只覆盖**用户自己能创建的**东西。
# 接在既有判据链之后:0011(失明)→ 0041(只读团队咨询)→ 0084(intake vs 变更)
# → 0089(规划在执行路径之外)→ 本组(创建/撤销对称)。
#
# ★ 为什么现在必须开:ADR 0089 刚把 `team_commit` 给了手 —— **手能落卡却不能作废自己落的卡**,
#   这不是保守,是把人锁在自己刚犯的错里。真实摩擦从来不在能力缺失,在**换面**:
#   用户在手里干活,一撞到非顺利路径就得切座舱(换端口、换会话、丢当前上下文)。
#
# ★ 机制早就完备,缺的只有面:`cancel → kb.archive_task()` 会 ① 置 archived
#   ② 清 `current_run_id`(晚到的完成撞 run-id 守卫弹回)③ **recompute 解阻依赖** ——
#   `kanban_db` 明写「archived 父卡不再阻塞子卡,与 done 同等」。所以跳过一个节点
#   **不会**让下游死锁,这一点是查证过的,不是假设。
#
# ⚠️ **语义是「作废」不是「撤销/回滚」。** `archived` 是**退场态、不是删除**,历史还在、可查,
#    但**没有取消归档的回路**。文案上一律用"作废",别写"撤销/回滚" —— 否则用户会期待
#    一个不存在的 undo。
#
# ⚠️ 不放行的,逐条都有既定裁决,别顺手加回来:
#    · `kanban_claim`  —— 认领是 dispatcher 的动作,人去 claim 会抢同一个 run(ADR 0083 §3);
#      (2026-08-11:这个工具本身已随 Hermes kanban 一起退役,领卡改走 `work_lease` 的
#       `pull_next` —— 判据仍成立,只是已经没有东西可放行了。ADR 0112)
#    · `kanban_sweep`  —— 家务原语,不是工作面;(同上,已随 housekeeping 退役)
#    · 改依赖边(`unblock`/`reassign`)—— 改图 = 改执行计划,风险等级完全不同,
#      (`priority` 已于 2026-08-11 整个退役,不在此列了 —— ADR 0112)
#      而且它们**不是撤销**,是改别人的活,对称性判据根本不覆盖。
UNDO_INTENTS = frozenset({"kanban_cancel"})

# 手面的 WorkItem 验收(非顺利路径 W1)。**这一条修的是一处没有理由的不对称。**
#
# 改造前:`workitem_accept` 在**公网 Panel** 面里有,在**本地手**面里没有 ——
# 公网能干的事,坐在项目里干完所有卡的那只手反而不能,必须切面才能盖章。
#
# Panel 拿到 accept 的论证(persona.py 2026-08-03 那段)是「它**改不了事实**」:
# `workitem_service.accept()` 有四道结构性前置 —— ① `expected_revision` 乐观并发
# ② 状态必须 active ③ **root Card 必须 done** ④ Artifact Index 必须属于本项目且引用本 WorkItem。
# 它只能给**已经做完**的活盖章,无法凭空跳过执行。
# **这套论证对手面同样成立,而且更成立** —— 手正是干活的那一方。
#
# ⚠️ `workitem_update` / `workitem_cancel` **仍不给手**:那两个改的是既有工作的
#    **范围与验收标准**、以及**杀掉在跑的活**,与"给做完的活盖章"不是一档风险(沿用 ADR 0084 原判)。
HAND_ACCEPT_INTENTS = frozenset({"workitem_accept", "workitem_abandon"})

# 手面 HITL 回复(ADR 0094):runner 把 ACP approval/clarify 持久投影到 Kanban 后,
# `/next` 与 cockpit 必须能从同一 pending item 回答。这里仍只表达「回答 pending」,
# 不负责起新的后台 run。
HAND_HITL_INTENTS = frozenset({
    "agent_run_status", "agent_run_approve", "agent_run_clarify", "agent_run_message",
    "kanban_unblock",
})

# `/brain` 问 OC 通天窗:人在手里显式敲 `/brain <问题>` 时,走与 oc-cockpit Action bot
# 同一条 Gateway 中继(agent_run_*),但不保存 L2 chat session。它不是 `/next` 的 HITL
# 收件箱,也不是 `/do` 的 WorkItem/DAG 入口;只是把一个临时问题或 ActionFlow prompt
# 交给后台 Hermes 回答/执行。必须用具名集合承载,避免把 agent 控制面和 HITL 回复混成一类。
BRAIN_ASK_INTENTS = frozenset({"agent_run_start", "agent_run_observe", "agent_run_cancel"})

# ── 中心 Memory 空间(storage-convergence M1c · docs/design/2-citizens/memory.md)────
#
# **进手面**,判据接在既有链之后(0011 失明 → 0041 只读咨询 → 0084 intake vs 变更
# → 0089 规划在执行路径之外 → W1 创建/撤销对称):
#
#   ★ **手侧只有可丢弃 cache,写回必须经 MCP** —— 这是 memory-plane.md §6 的定稿。
#     不给手这一组,手就没有任何办法把干出来的产物送回中心,整条中心化就不成立。
#     它不是"多给一点权限",它是这个存储形态**成立的前提**。
#
# 为什么不违反失明:失明护的是 worker 干**某张卡**时的收窄(窄能力/一卡一作用域/board 钉死)。
# 这一组的作用域是**它自己那件活的 Context 单元**,而且每一次调用都过
# `memory_center.can_see()`(项目成员关系)—— 比失明更窄,不是更宽。
#
# ⚠️ 与旧的 `memory_write`(项目 memory.md,cockpit-only)**不是一回事**,别合并闸:
#    那一面写的是 tier3 长期记忆,这一面写的是 tier1 单期产物。M2 吸收后再统一。
MEMORY_SPACE = frozenset({
    "memory_unit_open", "memory_unit_list",
    "memory_doc_read", "memory_doc_write", "memory_find",
    # 下发 cache:手拿它把自己那份工作副本拉到本地。**按可见性下发**,
    # 所以手上物理不存在别人的东西 —— "暴露机被攻陷也没有真相"就是这样兑现的。
    "memory_cache_pull",
})

# 窄确认记录 helper:手/座舱命令与公网 panel 在用户点头后先落 metadata-only approval receipt,
# 再把返回的 approval_ref/choice/source 传给 explicit-human-confirmation mutation。
# 它不是通用 record_append:source 限 command:/... 或 cockpit:...,type/outcome 固定,正文不入账。
APPROVAL = frozenset({"approval_prepare", "approval_binding_prepare"})

# 议事(ADR 0032 → **0111 改判**)。**本段在 2026-08-11 被显式改写,不是漂移。**
#
# 旧判据(留档,因为它在当时是对的):「规划产出的是执行结构(可被单写者定序、可被 triage 门兜),
# 议事召集的是**全队注意力**,没有任何判据支持顺手放开」—— 故 ADR 0089 只把 `team_commit`
# 移进手面,`TEAM_INTENTS` 收缩为单元素集。
#
# ★ 变的不是"想放开了",是**被判据指向的那个东西变了**(ADR 0111 §3):议事从**异步建卡**
#   改成**同步跑完返回纪要**。同步形态下,召集三个角色辩四轮与手自己连着想四轮,
#   对系统的结构性影响完全相同 —— 都不写 board、都不占 worker 槽位、
#   都在人眼前花掉**可见且可中止**的预算。旧判据的实质是「**异步占用队外注意力**」,
#   不是「借别的 profile 说话」。
#
# 判据因此收窄为一句:**是否在本次对话之外占用注意力。** 是 → 座舱专属;否 → 手面。
#
# **没有变的**:异步、建卡、写 board 结构、跨对话留痕的一切仍座舱专属(见 `DEMOTED`);
# Brain 业务写入门不破 —— 议事一个字都不写后台。
TEAM_INTENTS = frozenset({"team_discuss"})

# 具名 profile 分发面(ADR 0075):咨询 profile 只读;管理 profile 仅显式模式可写。
# profile/task/resource 三个闭集由 profile_ask 导入期断言守。
# ★ 2026-08-11(ADR 0111 §3)随 `TEAM_INTENTS` 一并进手面:它是 N=1、同步、不建卡的,
#   按新判据从来就不属于座舱专属。ADR 0075 的五条铁律**一条不改**(白名单是常量 ·
#   参数是枚举 · verbatim 定界 · 审计不可省 · 配额/单飞锁/硬超时三道闸)——
#   放开的是**谁能调**,不是**能调什么**。
CONSULT = frozenset({"profile_ask"})

# 手面(thin :8930)= 执行者能力(12,含待人项读/答)+ 只读团队咨询(3,ADR 0041)+ WorkItem intake(3,ADR 0084)
#                   + 规划(1,ADR 0089)+ 作废(1)+ 验收/整图作废(2)
#                   + HITL 回复/解阻(5,ADR 0094)+ `/brain` 后台问答通天窗(3)= 31。
# ★ `work_pending` / `work_respond`(2026-08-06)是**执行体无关**的待人项读/答端点:
#   手与座舱读同一份、答同一处 —— 真相源一个、触发点两个。格式与状态机的唯一实现在
#   `domains/execution/pending.py`;按执行体分叉出第二套交互就是破了这条不变式。
# 失明护的是【执行路径】(干卡:窄能力/一卡一作用域/board 钉死/不能写);读团队真相、intake、
# 拆卡、作废自己的卡、给做完的活盖章、回答 runner 上浮的 pending HITL、显式问脑,
# 都不在其内。
# 不含议事(team_discuss)、不含 claim/sweep/reassign,不含 WorkItem 的 update/cancel,
# `/brain` 虽能 start/observe/cancel 一个临时 Hermes run,但不能把它变成 WorkItem 执行面。
# ⚠️ **不往这个字面量里塞裸串**(ADR 0084 ② 起的既定做法):每一组放开都先有一个具名常量
#    承载判据,否则半年后没人分得清某个串是按哪条论证进来的。
HAND_SURFACE = frozenset({
    "work_next", "work_context", "work_signal", "work_alive", "work_changes", "work_report",
    "work_pending", "work_respond",
    "learn_deposit",
    "recall_memory", "recall_notebook", "recall_board",
}) | RUNNER_CONTROL | WORKFLOW_PRODUCER | READ_TEAM | HAND_WORKITEM_INTENTS | PLAN_INTENTS | UNDO_INTENTS | HAND_ACCEPT_INTENTS | HAND_HITL_INTENTS | BRAIN_ASK_INTENTS | MEMORY_SPACE | DESK | APPROVAL | ARCHITECTURE | ACTIVITY_PROBE | PROJECT_INTENT_READ | TEAM_INTENTS | CONSULT

# 降级原语 = 从手面移出的写/家务原始工具,保留旧名,只 cockpit 注册(founder 控制台)。
# 注:看板只读 list/list_ready/boards/digest 与 my_work 不在此 —— 它们折进 recall_board(persona-aware)。
DEMOTED = frozenset({
    "kanban_complete", "kanban_block", "kanban_cancel",
    "memory_write", "memory_ingest_adr",
    "kanban_subgraph", "kanban_card",
    "kanban_unblock", "kanban_reassign",
})

# 每项目 squad 读写(ADR 0039)。**早就在 server.py 条件注册了**(跟 TEAM_INTENTS 同一个 if),
# 却一直没写进本常量 —— 声明↔现实漂移,令 selftest_layering 的
# 「orchestrator 注册集 == COCKPIT_SURFACE」相等断言对不上。在此补齐(ADR 0072 顺修)。
SQUAD = frozenset({"squad_get", "squad_set"})

# 声明层写(ADR 0072 补 0071 在隧道路径上的缺口;ADR 0073 补第三张表 goal)。
# 建/改 project 声明、改 team 声明、建/改 goal 声明。
# 声明写由显式控制器直达 OC App bridge，不再经过 bus/applier。
# ★ 三个工具各有一个**不可写字段**(它们是控制器不是数据,只能创始人在私域手改):
#     project_upsert → exposure(单向门,已出境收不回)
#     goal_upsert    → budget / status(Goodhart:指标不能被被测者修改)
DECLARE = frozenset(DISCLOSURE.mutation_tools(domains={"project", "team", "goal"},
                                              command_exposure="l3"))

# Team resource drafts:所有会改 `team/core/*` 的学习/治理/装备变更先进入人审队列。
# 它不是第二套写面;approve 后仍复用 learn-skill/promote-learned/team_upsert。
TEAM_DRAFTS = frozenset({
    "team_draft_create", "team_draft_list", "team_draft_get",
    "team_draft_decide", "team_draft_apply",
})

# Records 面(P5):只存回执索引,不存回答/卡片/记忆正文。通用读写只给 founder 座舱。
RECORDS = frozenset({"record_append", "record_list"})
BOT_RECORDS = frozenset({"record_append"})

# Cockpit L2 会话索引(action-plane §3/§5.4):只存索引与每轮问题原文,不存答案正文。
# ⚠️ 原注释写「刻意**不进 PANEL_SURFACE** —— 让 bot 的 LLM 能删你的历史只多一个攻击面」。
#   **ADR 0088 后那句已不成立**:panel 里没有 LLM 了,而 panel 进程本身一直在调
#   `session_*`(它是会话索引的唯一客户端)。旧写法的真实后果不是"更安全",是
#   **这组工具在 :8933 上压根没注册、会话功能默默不工作**。现已进 `PANEL_SURFACE`。
SESSIONS = frozenset({
    "session_create", "session_list", "session_get",
    "session_append_turn", "session_delete",
})

# Bot 只需项目记忆写原语 + 看板面闭集。
# ★ ADR 0083 修订了 ADR 0079 的一条边界:原先「其它看板/housekeeping 原语不进入公网 Panel 的 MCP 面」
# 是一刀切 —— 当时没有分档判据。现在有了(ADR 0082 写入可控性):看板写入有 schema、
# 经派工与 approvals 这道中介、逐次可审可回 → 属私域**可控面**,逐条过判后放行。
#
# 均**不放行**(理由见 ADR 0083 §3,别顺手加回来):
#   · kanban_claim —— 认领是**执行手**的动作;人去 claim 会与 Hermes dispatcher 抢同一个 run,
#     造出一张没有执行者的 running 卡;(2026-08-11:这个工具本身已随 Hermes kanban 退役,
#     领卡改走 `work_lease.pull_next` 拿租约 —— 判据仍成立,只是已经没有东西可放行了。ADR 0112)
#   · kanban_sweep —— 家务原语,不是工作面;(2026-08-11 已随 housekeeping 退役,ADR 0112)
#   · 改依赖边 —— 改图 = 改执行计划,风险等级完全不同。
#
# ★ 放行面从四动作扩到**七动作**(补 ADR 0083 §9 的 P3)。0083 把 unblock/reassign/priority
#   推到 P3 的理由是「Brain 侧**当前确实没有**对应工具」——那是实现缺口,**不是**像 claim/sweep/
#   改依赖边那样逐条判过的安全裁决。而 ADR 0070 §放行表早已把 unblock 判为 ✅,理由原话是
#   「创始人解阻正是座舱要解决的高频事」。缺它的代价是结构性的:`egress.decision_queue` 把
#   blocked 卡派生成「等你 YES」队列,座舱却只能评论不能放行,人被迫跳 tailnet-only 的
#   hermes-webui —— 公网终端根本够不到。按 ADR 0071 判据(功能限制 → 删掉)补齐。
#   三件都带 ADR 0010 run-id 守卫 + 状态守卫,`stale` 一律不自动重试。
#
# ★ 写/读拆开(2026-08-03,S2 生成闸):cockpit 侧的 `BOARD_ACTIONS`(公网放行的**写**动作
#   闭集)由 `BOARD_WRITES` 生成。分类必须住在**定义旁边** —— 放进生成器就等于又造一个
#   真相源,而这次重构整件事就是在消灭第二真相源。
#   加新看板工具时:写的进 `BOARD_WRITES`,读的进 `BOARD_READS`,`BOARD_INTENTS` 自动是并集。
# ⛔ `kanban_priority` / `board.priority` 退役于 2026-08-11(ADR 0112)。
#
# 判据(逐条实测,不是感觉冗余):
#   ① 新后端的 `ready_cards` / `awaiting_hand` / `list_cards` **没有一处按 priority 排序**
#      —— Hermes 版的 `ORDER BY priority DESC` 没有被继承。写了没人读。
#   ② 座舱**故意不渲染它**(`cockpit/web/src/board-scope.ts` 原话:「刻意不引入一个带
#      可选 `priority` 的宽类型……将来谁渲染 `card.priority` 会顺利通过编译、然后对图
#      来源的卡一律渲染空白」)。
#   ③ 真正在排序的那根轴在**上一层**:`workItemPriority(labels) = impact*4 + urgency`
#      (`cockpit/web/src/work-item-labels.ts`),座舱按它排。卡这一层是重复概念。
#   ④ 顺带消掉一笔烂账:Backlog 只有 High/Medium/Low **三档**,OC 是 0–5,
#      映射**有损**(`2 → high → 读回 1`)。一直在有损地维护一个没人读的字段。
BOARD_WRITES = frozenset({
    "kanban_complete", "kanban_block", "kanban_cancel",
    "kanban_unblock", "kanban_reassign",                                    # 放行两动作
})
# 座舱看板面上**不是 kanban 原语**的写动作。今天只有一件:待人项答复。
# 它映到 `work_respond` 而非 `kanban_*` —— 因为答复要按 source 分派恢复
# (热:respond 回 live run / 冷:靠卡上下文送达),那是 brain 的事,不是看板原语。
# ★ 放在这里而不是生成器里,同 `BOARD_WRITES` 上方那条:**分类住在定义旁边**,
#   塞进生成器就等于又造一个真相源。
BOARD_WRITE_ALIASES = {"board.respond": "work_respond"}
BOARD_READS = frozenset({"kanban_subgraph", "kanban_card"})                 # 图 + 按需卡详情
BOARD_INTENTS = BOARD_WRITES | BOARD_READS
BOT_PRIMITIVES = frozenset({"memory_write"}) | BOARD_INTENTS

# ── 定时任务面(cron)——「系统在我不看的时候自己在干什么」──────────────────────
#
# 真相源在 hermes-agent 的 `cron.jobs`,与 webui 平级消费。此前 OC 只有只读投影
# (`app/adapters/cron_adapter.py` → 快照),要改 job 得回 tailnet 内的 Hermes WebUI;
# 这一面把读写都收进座舱。
#
# ⚠️ **风险要写明,别让后人以为这里天然安全。** ADR 0082 §4 把 cron 判为
# 「定时直接触发、无人在环」,并给了前置:job payload 锁成模板闭集、不开自由文本。
# `cron_create` / `cron_update` 带自由 `prompt`,**尚未满足那条前置** —— 这是一个
# 知情的取舍,不是疏忽。缓解靠三条,少一条都不成立:
#   ① **写面永不进 `PANEL_SURFACE`**(见下)—— 这是最要紧的一条;
#   ② 只在 `COCKPIT_ONLY`,即 founder + cockpit role + `OC_COCKPIT_PRINCIPALS` 三重闸;
#   ③ Panel 侧还有闭集校验 + 未知键拒绝 + partner 一律 403。
#
# **为什么 cron 写面一个都不给 Bot:** Bot 是 LLM。让 LLM 能创建"定时、无人在环执行的
# 自由文本 prompt",等于把一次性的注入面变成**自复制**的 —— 注入成功一次,就能留下
# 一个每天自己再跑一遍的后门。看板动作能进 Bot 面(ADR 0083)是因为它们改的是
# **既有卡的状态**,而 cron 写的是**未来要执行的指令**,风险等级根本不同。
#
# ★ 但**只读四件放行给 Bot**(2026-08-03)。上面那段注入论证是关于**写**的,盖不住读:
#   快照只出 `has_prompt` 布尔,于是公网面板连「那个定时任务到底在跑什么」都答不了,
#   而 cron 恰恰是「系统在我不看的时候自己在干什么」这个问题的唯一出口 —— 看不见的
#   自动化比看得见的危险。按需读正文的先例是 `kanban_card`(ADR 0083 §1):
#   **正文不进常驻快照、只走按需端点**,两者同一条纪律。写面(6 件)原样封死。
# **没有 `cron_list`**,是刻意的:job 列表已经在快照里(`snapshot["cron"]`,
# 经 `app/adapters/cron_adapter.py` + `egress.cron_jobs`)。再开一个列表工具 = 同一份数据
# 两个出口,迟早显示不一致。本面只补快照**故意不出**的那些:正文、运行历史、写动作。
CRON_READ = frozenset({"cron_get", "cron_runs", "cron_run_output", "cron_status"})
CRON_WRITE = frozenset({"cron_create", "cron_update", "cron_delete",
                        "cron_pause", "cron_resume", "cron_run_now"})
CRON_INTENTS = CRON_READ | CRON_WRITE

# ── Agent 中继面(docs/design/5-surfaces/cockpit.md)────────────────────────────────
#
# **总原则(创始人 2026-08-03):座舱只做页面导航与讲解;其余一切「问 OC / 让 OC 干活」
# 都经这一面路由到后台 Hermes**。Hermes 具有推理/shell/MCP 执行能力，
# 但业务数据只经授权 Brain MCP 取用；座舱持有 60s 缓存的 metadata 投影。让 panel 自建编排器去回答那类问题,
# 等于拿投影冒充真相,而且永远追不上后台的能力。
#
# 链路:浏览器 ←SSE← panel ←MCP(本面)← brain-mcp ←HTTP /v1← Gateway:8643。
# 中间这一跳不能省:**8643 不发布端口**,只在 hermes-net 内网可达,公网机上的 panel
# 物理够不到;brain-mcp 与 hermes-agent 同网,是唯一落点。
#
# ⚠️ 原注释写「**永不进 `PANEL_SURFACE`** —— 给 LLM 这个能力 = 把注入面直接接到执行面上」。
# **ADR 0088 后前提变了**:那条论证的主语是 **panel 里的 LLM**,而它已经不存在了;
# 与此同时 panel 进程**必须**能调这七个工具 —— 中继就是它唯一的问答/执行通道。
# 旧写法的真实后果是:`server.py` 的 `AGENT_INTENTS & _surface` 在 :8933 上恒不成立,
# **整条中继的 panel→brain 那一跳结构上跑不通**。现已进 `PANEL_SURFACE`。
#
# 剩下的风险(panel 进程被攻陷 → 起一个有 shell 的后台 run)由三道既有闸兜:
# founder-only(partner 连 GET 都 403)· 登录会话签名 · 隧道/tailnet。
# **这仍然是「这个面只给人」** —— 只是"人"现在指浏览器前那个已鉴权的创始人,
# 不再有一个可被注入的中间模型。
AGENT_INTENTS = frozenset({
    "agent_run_start", "agent_run_observe", "agent_run_status",
    "agent_run_cancel", "agent_run_approve", "agent_run_clarify", "agent_run_message",
})

# ── Notebook 面(docs/design/5-surfaces/cockpit.md §8)──────────────────────────────
#
# notebook 不是第六个域,是**横切在五域上的一层先验**:cockpit 的其它面全是"当下与应然"
# (在跑什么 / 该在乎什么 / 刚发生什么),唯独没有「我过去想明白了什么」。缺了它,
# 每次异常都在无记忆地重新判断。
#
# 写面(notebook_capture)只给座舱与 Panel Bot,**不给手**:手的沉淀走 learn_deposit 落项目记忆,
# 个人笔记是创始人的资产,不是执行手的写入目标(与「写记忆不在手面」同一条边界)。
#
# 读面(recall_notebook)**已进 Bot 面(ADR 0090)**,因为座舱 UI 由 panel 进程服务
# (连 `:8933`),不扩面则「打开看一篇笔记」这个页面拿不到正文。
#
# ⚠️ ADR 0082 的前置(「notebook 正文无中介地进大脑/手提示词 + Space Lua 可执行 → 私域不可控面」)
# **仍然对 LLM 消费路径成立** —— 工具结果进 prompt 时必须当**不可信数据**处理。
# ADR 0090 放行的是**另一条路径**:正文进**人的浏览器**,链路上没有 LLM,那条威胁模型不适用。
# 真实剩下的是暴露面,由三层兜:① `/api/notebook/read` 对 partner **硬拒**(服务端拒,不靠 UI 藏);
# ② 正文**只在显式点开某一篇时按需过一次**,快照恒 metadata-only(ADR 0062 不放松);
# ③ panel 的登录闸。
NOTEBOOK_WRITE = frozenset({"notebook_capture"})
BOT_NOTEBOOK = frozenset({"recall_notebook"}) | NOTEBOOK_WRITE


# ── 账号面(实施计划 W0)—— **owner 座舱专属,永不进 PANEL_SURFACE、永不进手面** ──────
#
# 判据与 `CRON_WRITE` 逐字同款,而且更硬:cron 写的是"未来要执行的指令",
# 账号写的是**"未来谁能进来"** —— 一次注入成功就能给自己开一个长期账号,
# 且它绕过的是整个身份体系而不是某一个资源。
#
# 三条边界:
#  ① 不进 `PANEL_SURFACE` —— 公网 panel 进程被攻陷时,爆炸半径里不该有"开账号";
#     panel 需要的只是**登录**(authenticate),那不是 MCP 工具,走 §W1 的会话面。
#  ② 不进 `HAND_SURFACE` —— 手连"有哪些用户"都不该看得见。
#  ③ 进 `COCKPIT_ONLY`,且工具体内**再查一次 role==owner** —— 座舱面是按 principal
#     授权的(`surface.py`),但 member 也可能拿到座舱面;能力面到不了"谁是 owner"这一层,
#     所以最后一道判在工具体里。两道闸正交,不互相替代。
USER_ADMIN = frozenset({
    "user_invite", "user_list", "user_status", "user_revoke_sessions",
})

# ── 为什么开户面**不进** PANEL_SURFACE(2026-08-04 决策)────────────────────────
#
# 直觉上「owner 在座舱点一下开账号」最顺手,而座舱 UI 是 panel 服务的。但按本文件自己
# 给 `PANEL_SURFACE` 的定义 ——「**一个被攻陷的公网 panel 进程**最多能调到的 brain 工具,
# 即爆炸半径」—— 这条不能开:
#
#   · panel 被攻陷时,它**已经**能伪造任意用户的会话(签名密钥就在它进程里)。
#     但那只是**一次 UI 访问**,清掉密钥 + 重启即失效。
#   · 而 `user_invite` 给的是**持久化**:一个活过整改的账号凭据,且它对**私域面**同样有效。
#     这不是同一档风险 —— 前者是会话,后者是身份。
#
# 所以开户/停用/踢人留在**私域面**:owner 在 :8932 座舱(自己的 CC)或
# `python brain-mcp/tenancy/users_store.py invite <id>` 命令行做。
# 这与创始人今天发手 token 的位置(`kernel/boundary/admission.py generate`)完全一致 ——
# **不是多一道摩擦,是同一道摩擦。**
#
# 公网 panel 只拿到下面这两件:
USER_AUTH = frozenset({
    # 登录校验。panel 必须能调 —— 用户表在私域,公网机读不到,登录只能问大脑。
    "user_authenticate",
    # 激活是**未登录的人**要调的(拿邀请码来设密码),按定义不能要求身份。
    # 它的防线是邀请码本身:一次性 + 有期限 + 只存 hash。
    "user_activate",
    # 踢人的判据(当前 epoch)。只出一个整数,不出账号 —— 也不做存在性 oracle
    # (未知/停用一律回 epoch=0,读起来是"被踢了"而不是"查无此人")。
    "user_session_check",
    # 「我能看见哪些项目」(实施计划 W5)。只回**调用者自己**的授权项目 ——
    # 无 user_id 参数,故枚举不了别人的权限。它替掉了 env OC_PARTNER_USERS[].projects。
    "user_projects",
})
USER_INTENTS = USER_ADMIN | USER_AUTH

# ── 「我的手」面(实施计划 W4)—— 与开户面**不同档**,判据写清楚 ──────────────
#
# `USER_ADMIN` 不进 panel 面,`HAND_INTENTS` 进。看起来都是"签发凭据",差别在
# **爆炸半径里多了什么**:
#   · `user_invite`  给的是**一个新身份** —— 持久化、活过整改、且对私域面同样有效;
#   · `hand_issue`   给的是**已有身份的一把新钥匙** —— 一个被攻陷的 panel 本来就能以
#     该用户身份调用一切,多签一把 token 不扩大它已经拥有的权限,而且用户能在
#     台账页看见并自己撤销(60s 内生效)。
#
# 一句话:前者造人,后者配钥匙。造人不给,配钥匙给。
HAND_INTENTS = frozenset({"hand_issue", "hand_list", "hand_revoke"})

# ── 公网 Panel 进程面(:8933)—— 原 `PANEL_SURFACE`,ADR 0088 重定义 ────────────────
#
# ## 它现在回答的问题变了
#
# 旧名 `PANEL_SURFACE` 来自 ADR 0079,回答的是「**panel 里那个 LLM** 本轮最多能调什么」。
# ADR 0088 把那个 LLM 整个删了(Panel 本地 Function Calling 编排器退役),于是这个集合
# 只剩一个含义:「**一个被攻陷的公网 panel 进程**最多能调到的 brain 工具」——
# 即爆炸半径,不是模型的工具箱。名字必须跟着改,否则它会一直误导人。
#
# ## 与旧集合的三处差别,每条都有原因
#
# ① 按需正文只走各 Authority 的 MCP Resource，不占 Tool capability surface。
#
# ② **加上 `SESSIONS` 与 `AGENT_INTENTS` —— 这两组是修 bug,不是放宽。**
#    panel 一直在调 `session_*` 与 `agent_run_*`,而它们**从来不在这个面里** →
#    `server.py` 的 `if PERSONA.SESSIONS & _surface` / `AGENT_INTENTS & _surface`
#    在 :8933 上恒不成立 → 那两组工具**根本没注册**。后果:会话功能与整条 agent 中继的
#    panel→brain 那一跳**结构上就跑不通**(这正是中继迟迟交不出 panel 侧证据的原因之一)。
#
# ③ **`AGENT_INTENTS` 进来的安全前提已经改变。** 旧注释写「永不进 PANEL_SURFACE ——
#    给 LLM 起一个有 shell 权限的后台 run,等于把注入面直接接到执行面上」。
#    那条论证的主语是 **LLM**;而 panel 里现在没有 LLM 可被注入。剩下的风险是
#    「panel 进程被攻陷」,由三道既有闸兜:founder-only(partner 连 GET 都 403)、
#    登录会话签名、隧道/tailnet。**这是一次有署名的权衡,不是把旧红线忘了。**
#
# ★ `CRON_READ` 在里面、`CRON_WRITE` 不在 —— 这条不对称保留,理由见 CRON 段
#   (定时写的是"未来要执行的指令",风险等级与改既有卡状态根本不同)。
PANEL_SURFACE = (DECLARE | TEAM_DRAFTS | BOT_RECORDS | APPROVAL | BOT_WORKITEM_INTENTS | BOT_PRIMITIVES
                 # BOT_NOTEBOOK = 写(capture)+ **读(recall_notebook,ADR 0090)**。
                 # 读是为了座舱的只读浏览页;partner 由 panel 侧 `/api/notebook/read` 硬拒。
                 | BOT_NOTEBOOK | CRON_READ | SESSIONS | AGENT_INTENTS | MEMORY_SPACE
                 | DESK
                 # ★ 只有 USER_AUTH,**没有** USER_ADMIN(理由见 USER_ADMIN 上方那段)。
                 | USER_AUTH | HAND_INTENTS | ARCHITECTURE)

# 座舱面(:8932)= 手面 + 降级原语 + squad + 声明层写 + Records + 定时任务 + 账号。
# 注:落卡(team_commit)已在手面(ADR 0089)、**议事与咨询已在手面(ADR 0111)**,
#    座舱经 `HAND_SURFACE` 并集拿到它们,不重复列。
COCKPIT_ONLY = (DEMOTED | SQUAD | DECLARE | TEAM_DRAFTS | RECORDS | APPROVAL
                | WORKITEM_INTENTS | NOTEBOOK_WRITE | SESSIONS | CRON_INTENTS
                | AGENT_INTENTS | USER_INTENTS | HAND_INTENTS | ACTIVITY_TRIAGE
                | PROJECT_INTENT_DREAM | PROJECT_INTENT_MUTATIONS)
COCKPIT_SURFACE = HAND_SURFACE | COCKPIT_ONLY

# ── ADR 0091:能力无差别 ──────────────────────────────────────────────────────
#
# **认证是唯一的权限边界:通过 = 全能力,不通过 = 零。** 上面那些分档闭集
# (HAND_SURFACE / COCKPIT_SURFACE / PANEL_SURFACE 及其十几个组件)回答的都是
# 同一个问题「你能干什么」,而 0091 之后这个问题只有一个答案。
#
# 它们**暂时留着**不是因为还在用,而是因为一次删干净会让这个提交没法读:
# 面的塌缩(本行)与清单的清理是两件事,分两步做。
# `selftest_scope_exhaustive` 盯着 `INTENTS` —— 那份才是真正要留下来的工具清单。
FULL_SURFACE = COCKPIT_SURFACE | PANEL_SURFACE


def persona():
    return os.environ.get("OC_MCP_PERSONA", "hand").strip().lower()


def is_orchestrator():
    """ADR 0091 起**恒真** —— 能力面不再按 persona 二分。

    ⚠️ 保留这个函数(而不是删掉它的 20 个调用点)是刻意的过渡:让"面塌缩"这一步
    可以单独 revert。调用点在本轮后续清理里逐个摘掉,摘完这个函数才删。

    ★ 它恒真的**副作用正是 0091 §3 想要的**:`recall_board` 的
      `view != "mine" and not is_orchestrator()` 那道拒绝自动失效,
      整板视图从「denied」变成可取 —— 而"手默认只看自己领的卡"由默认参数
      `view="mine"` 继续保持。**denied → default**,行为保留、归类改变。
      跨用户那一半已由 W1 的归属行级过滤接管,不靠这里。
    """
    return True


def surface_for(p=None):
    """这个 persona 应注册哪些工具(server.py 条件注册的依据 + selftest_layering 的真相源)。"""
    return COCKPIT_SURFACE if (p or persona()) == "orchestrator" else HAND_SURFACE


def denied(tool_name):
    """call-time 兜底:cockpit-only 工具在手面被调时的早退 payload。
    正常情况下手面**根本不注册**这些工具(条件注册);本函数是 belt-and-suspenders,
    防装配逻辑回归(dispatch 内部仍带这层守卫)。"""
    return {
        "error": "orchestrator-only",
        "tool": tool_name,
        "reason": "本工具属编排/控制面,不在 report-only 手面(ADR 0011 hand 失明)。"
                  "手用 recall_board 拉自己的卡、work_context 读本卡;整板/整 team 视野与控制结构归 Brain/Cockpit。",
        "persona": persona(),
        "hint": "需编排面工具 → 连 OC_MCP_PERSONA=orchestrator 的 brain-mcp 实例(:8932)。",
    }
