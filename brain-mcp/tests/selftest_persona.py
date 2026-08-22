#!/usr/bin/env python3
"""Offline selftest for the persona gate (ADR 0011 hand 面失明) + 三层纵切的面集合。
No MCP/network. 深结构/注册不变量在 selftest_layering.py;本测只验 persona 机制 + 面集合关系。"""
import importlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)
import disclosure_catalog  # noqa: E402
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def reload_persona():
    import persona
    return importlib.reload(persona)


def main():
    # default (unset) = hand
    os.environ.pop("OC_MCP_PERSONA", None)
    P = reload_persona()
    # ADR 0091:`persona()` 仍如实回答"这个进程的 env 写了什么"(部署信息,还有用),
    # 但 `is_orchestrator()` **恒真** —— 能力面不再按 persona 二分。
    # 原断言("默认 hand ⇒ 不是 orchestrator")守的是那道二分,而二分已被取代:
    #   · 跨用户隔离 → `kernel/boundary/scope.py` 的归属行级过滤(穷举守着);
    #   · 未认证    → 那道认证门(北京公网机的账密 / token)。
    check("persona() 仍如实报 env(部署信息不丢)", P.persona() == "hand")
    check("★ ADR 0091:is_orchestrator 恒真 —— 能力面不再二分(隔离已搬去 scope.py)",
          P.is_orchestrator())
    d = P.denied("team_commit")
    check("denied 形状(error/tool/persona/hint)",
          d.get("error") == "orchestrator-only" and d.get("tool") == "team_commit"
          and d.get("persona") == "hand" and "orchestrator" in d.get("hint", ""))

    # orchestrator opt-in
    os.environ["OC_MCP_PERSONA"] = "orchestrator"
    P = reload_persona()
    check("OC_MCP_PERSONA=orchestrator → is_orchestrator", P.is_orchestrator())
    os.environ["OC_MCP_PERSONA"] = "hand"
    P = reload_persona()
    check("显式 hand:persona() 照报,is_orchestrator 仍恒真(同上)",
          P.persona() == "hand" and P.is_orchestrator())

    # ── 面集合(三层纵切的真相源)──────────────────────────────────────────
    INT, HAND, COCK = set(P.INTENTS), set(P.HAND_SURFACE), set(P.COCKPIT_SURFACE)
    TEAM, DEM = set(P.TEAM_INTENTS), set(P.DEMOTED)
    SQUAD, DECLARE = set(P.SQUAD), set(P.DECLARE)
    CONSULT, RECORDS = set(P.CONSULT), set(P.RECORDS)
    APPROVAL = set(P.APPROVAL)
    NOTEBOOK_W = set(P.NOTEBOOK_WRITE)
    SESSIONS = set(P.SESSIONS)
    CRON = set(P.CRON_INTENTS)
    AGENT = set(P.AGENT_INTENTS)
    TEAM_DRAFTS = set(P.TEAM_DRAFTS)
    USER_ADMIN = set(P.USER_ADMIN)
    USER_AUTH = set(P.USER_AUTH)
    HANDS = set(P.HAND_INTENTS)
    BOT = set(P.PANEL_SURFACE)
    PROJECT_READ = set(P.PROJECT_INTENT_READ)
    PROJECT_DREAM = set(P.PROJECT_INTENT_DREAM)
    PROJECT_MUTATIONS = set(P.PROJECT_INTENT_MUTATIONS)
    PROJECT_INTENT = set(P.PROJECT_INTENT_INTENTS)
    DESK = set(P.DESK)

    WORKITEM = set(P.WORKITEM_INTENTS)
    HAND_WI = set(P.HAND_WORKITEM_INTENTS)
    PLAN = set(P.PLAN_INTENTS)
    UNDO = set(P.UNDO_INTENTS)
    HAND_ACCEPT = set(P.HAND_ACCEPT_INTENTS)
    HAND_HITL = set(P.HAND_HITL_INTENTS)
    BRAIN_ASK = set(P.BRAIN_ASK_INTENTS)
    # 2026-08-06:23 → 25,+2 = `work_pending` / `work_respond`(待人项的读端点与答端点)。
    # 它们**不是**又一组 HITL 工具,而是把已经存在的那套收成**一处**:改造前格式住在 runner
    # 私有模块、状态机只写在 `/next` 的提示词里,座舱侧零实现 —— 破了「真相源一个、触发点两个」。
    # 2026-08-06:25 → 30,+5 = `team_draft_*`(`/learn` 最新人工策展队列)。
    # 同日远端 `/brain` agent-relay 放开 BRAIN_ASK 三件,手面总数为 31。
    # 2026-08-06:30 → 31,+1 = `workitem_ledger`(ADR 0095 关注点台账)——
    # 它是**报告**不是变更(不改范围/验收/执行图),且 broken 只会提高人的介入,故进手面。
    # P14 owner-resource cutover:旧的顶层聚合读工具已退出命令面，60 → 59。
    check("INTENTS = 59(含 Runner control 与两个固定 Workflow producer；owner Resource 直读)",
          len(INT) == 59 and PROJECT_INTENT <= INT and DESK <= INT, str(sorted(INT)))
    check("DECLARE 从 capability catalog 的 command-visible mutation tools 派生",
          DECLARE == set(disclosure_catalog.mutation_tools(
              domains={"team", "project", "goal"}, command_exposure="l3")),
          str(sorted(DECLARE)))
    check("WORKITEM mutation tools 从 capability catalog 派生",
          set(P.WORKITEM_MUTATIONS) == set(disclosure_catalog.mutation_tools(
              domains={"workitem"})),
          str(sorted(P.WORKITEM_MUTATIONS)))
    # 2026-08-07(storage-convergence M1c):32 → 37,+5 = `MEMORY_SPACE`(中心 Memory 空间)。
    # ★ 判据不是"多给一点权限",是**这个存储形态成立的前提**:手侧只有可丢弃 cache,
    #   不给这一组,手就没有任何办法把产物送回中心(docs/design/2-citizens/memory.md §6)。
    #   作用域是它自己那件活的 Context 单元,且每次调用都过 `memory_center.can_see()`
    #   (项目成员关系)—— 比失明更窄,不是更宽。
    # ★ +3 = architecture_{map,locate,impact}(系统全景查询,只读零副作用)。
    #   给手面的理由:手要先知道「这属于哪根轴、谁管」才好决定下一步;
    #   不给等于让每只手自己去读 68 篇设计文档。
    # ★ +2 = team_discuss / profile_ask(ADR 0111)。判据不是"再放宽一点",是**议事的形态变了**:
    #   从异步建卡改成同步返回纪要之后,「是否在本次对话之外占用注意力」这条判据不再指向它。
    #   两件都不写 board、不占 worker、预算花在人眼前且可中止。
    # ★ +1 = infra_query(基础设施声明图/规程差集,只读零副作用)。
    # ★ +3 = activity 三件。判据与上面那条同源、方向相反:`activity_query` 与
    #   `infra_query` 成对(期望 ↔ 实测),只读零副作用;`activity_beat`/`activity_scan`
    #   是**机器侧上报**,调它们的是装在这只手所在机器上的探针,带的就是这只手的准入
    #   token —— 它们不建卡、不占 worker、不创建任何业务对象,写的只有本机的观测行。
    #   dismiss(人对候选的处置)**不在**手面,它是一次决定,归座舱。
    check("HAND_SURFACE = 69(含 Runner control、两个固定 Workflow producer、观测三件与审批绑定)",
          len(HAND) == 69, str(len(HAND)))
    check("HAND_SURFACE 恰好 = 既有手面 + Project Intent 只读四件 + 议事/咨询 + 系统路标 + Desk",
          HAND == {"work_next", "work_context", "work_signal", "work_alive", "work_changes", "work_report",
                   "work_pending", "work_respond",
                   "work_renew", "work_execution_checkpoint", "work_execution_get", "work_executions",
                   "work_runner_heartbeat", "work_runner_nodes", "work_runner_kick",
                   "work_workflow_start", "work_reflux_start",
                   "learn_deposit", "recall_memory", "recall_notebook", "recall_board",
                   "team_surface", "team_roster", "team_resources",
                   "workitem_create", "workitem_get", "workitem_list", "workitem_ledger",
                   "team_commit",
                   "kanban_cancel", "workitem_accept", "workitem_abandon",
                   "agent_run_status", "agent_run_approve", "agent_run_clarify", "agent_run_message",
                   "agent_run_start", "agent_run_observe", "agent_run_cancel",
                   "kanban_unblock",
                   "memory_unit_open", "memory_unit_list",
                   "memory_doc_read", "memory_doc_write", "memory_find",
                   "memory_cache_pull",
                   "approval_prepare", "approval_binding_prepare",
                   "architecture_map", "architecture_locate", "architecture_impact",
                   "infra_query",
                   "activity_query", "activity_beat", "activity_scan",
                   "project_intent_get", "project_intent_query", "project_intent_validate",
                   "project_intent_ask_context",
                   "team_discuss", "profile_ask",
                   "desk_list", "desk_stat", "desk_read", "desk_write",
                   "desk_mkdir", "desk_move", "desk_trash", "desk_restore"},
          str(sorted(HAND)))
    check("Project Intent 分面:读四件给手；Dream 与 canonical mutation 只给座舱",
          PROJECT_READ <= HAND and PROJECT_READ <= COCK
          and (PROJECT_DREAM | PROJECT_MUTATIONS).isdisjoint(HAND)
          and PROJECT_INTENT <= COCK and PROJECT_INTENT.isdisjoint(BOT),
          str(sorted(PROJECT_INTENT & HAND)))
    # 2026-08-03(ADR 0088):27 → 36,且这个集合的**含义变了** ——
    # 从「panel 里那个 LLM 本轮最多能调什么」变成「一个被攻陷的 panel **进程**能调什么」。
    #   +7 AGENT_INTENTS · +5 SESSIONS —— panel 一直在调它们,却从来不在面里,
    #      于是 server.py 的 `& _surface` 恒不成立、工具**根本没注册**(会话与中继都是哑的)。
    # 旧 function manifest 的跨 Authority 正文聚合口已整体移除。
    # 负例集仍是这条断言的重心 —— 它钉的是**没被放行的那些**,别只更新计数就算改完。
    # 2026-08-04(实施计划 W0/W1):36 → 39,+3 = `USER_AUTH`(authenticate / activate /
    #   session_check)。**只有这三件**:登录必须问大脑(用户表在私域,公网机读不到),
    #   激活按定义不能要求身份,踢人判据只出一个整数。
    #   `USER_ADMIN`(开户/停用/踢人)**刻意不进** —— panel 被攻陷能伪造会话(可整改),
    #   但不该能开账号(持久化,且对私域面同样有效)。下面有一条负断言钉着。
    # 2026-08-04(实施计划 W4):39 → 42,+3 = `HAND_INTENTS`(签发/列/撤销**自己的**机器)。
    #   与 `USER_ADMIN` 不同档:前者**造人**(新身份、持久化、打得到私域面),后者**配钥匙**
    #   (已有身份的又一把,不扩大被攻陷 panel 已有的权限,且用户自己看得见、撤得掉)。
    # 2026-08-04(ADR 0090):43 → 44,+1 = `recall_notebook`(座舱只读浏览页要拿正文;
    #   座舱 UI 由 panel 进程服务、连 `:8933`,不扩面则页面读不到)。
    #   ⚠️ 这是**读**面第一次进 Bot 面。ADR 0082 对 **LLM 消费路径**的顾虑仍成立;
    #   0090 放行的是"正文进人的浏览器"这条无 LLM 的路径,并由 panel 侧对 partner
    #   **硬拒** + 快照恒 metadata-only(正文按需过一次)兜住。
    # 2026-08-06:44 → 49,+5 = `team_draft_*`。这是 `/learn` 最新人工策展队列,
    # panel/cockpit 必须能看、批、应用;它写的是共享 team as-code 候选,不是运行期私数据。
    # 2026-08-07(storage-convergence M1c):49 → 54,+5 = `MEMORY_SPACE`。
    # 座舱要能读/搜中心 Memory 的正文(运行页的 Context 面),而 panel 是它的服务进程。
    # 这五件的作用域是单一 Memory 空间,且逐次过项目成员关系闸。
    # 59 → 60:`focus_update`(欠账 #1,ADR 0103 · lane-b `c43deab7`)。
    # 这是**有意**加的面,不是漂移 —— `focus.yaml` 此前只能手改,而它是 `/ocgoal` 的第一落点。
    # ⚠️ 它是在**重生 `.gen` 之后**才现形的:本断言经 `disclosure_catalog` 读派生名录,
    #    名录不刷就看不见新 mutation。加面的人跑不到这条闸,只有跑全局生成器的人跑得到。
    # 69 → 70:`project_components_update`。项目带哪些一级能力(WorkItem/Intent/
    # Memory/Document)是项目级声明,关掉一个的后果是它此后不进任何一次编译 ——
    # 这种改动必须由人在座舱里做,不是手在会话里顺手翻的开关。
    # Host ContextConfig updates are explicit L3 mutations, so both remain visible here.
    # 70 → 72,两边各加一件:`project_components_update`(项目能力开关)与
    # `activity_query`(只读观测)。公网 panel 只拿观测里只读的那一件 ——
    # 上报归机器侧的手面,dismiss 归座舱面,panel 两样都不该有。
    check("PANEL_SURFACE 恰好 72(含两个 ContextConfig、components CAS、只读观测与审批绑定)",
          len(BOT) == 72 and DESK <= BOT
            and "recall_notebook" in BOT
            and TEAM_DRAFTS <= BOT
            and {"memory_write", "record_append",
                  "approval_prepare",
                  "goal_context_update", "project_context_update",
                  "project_components_update",
                  "team_draft_create", "team_draft_list", "team_draft_get",
                  "team_draft_decide", "team_draft_apply",
                  "workitem_create", "workitem_get", "workitem_list", "workitem_accept",
                  "kanban_complete", "kanban_block", "kanban_cancel",
                  "kanban_unblock", "kanban_reassign",
                  "kanban_subgraph", "kanban_card",
                  "cron_get", "cron_runs", "cron_run_output", "cron_status",
                  "notebook_capture"} <= BOT
                and not BOT & {"work_next", "record_list", "kanban_sweep", "kanban_claim",
                               "workitem_update", "workitem_cancel",
                               # ★ 这两个是 ADR 0088 划出去的:纯 LLM 时代的遗留。
                               #   原本是三个,`recall_notebook` 已被 **ADR 0090 划回来**
                               #   (座舱只读浏览页要读正文)—— 它现在在上面的正断言里。
                               "profile_ask",
                               "cron_create", "cron_update", "cron_delete",
                               "cron_pause", "cron_resume", "cron_run_now"},
            str(sorted(BOT)))
    # ★ 正向断言 —— 这条本来就该有,少了它才让"中继工具没注册"这个 bug 活了下来。
    #   `server.py` 用 `AGENT_INTENTS & _surface` 决定注册与否:面里没有 = 静默不注册,
    #   panel 调用时才 tool-not-found。**必须从面这一侧断言它在。**
    check("中继七件必须在 PANEL_SURFACE 里(否则 panel→brain 那一跳结构上跑不通)",
          AGENT <= BOT, str(sorted(AGENT - BOT)))
    check("会话五件必须在 PANEL_SURFACE 里(panel 是会话索引的唯一客户端)",
          SESSIONS <= BOT, str(sorted(SESSIONS - BOT)))
    check("team draft 五件必须在 PANEL_SURFACE 里(`/learn` 候选/晋级队列)",
          set(P.TEAM_DRAFTS) <= BOT, str(sorted(set(P.TEAM_DRAFTS) - BOT)))
    # ★ ADR 0084:手面按【intake vs 变更】切,不再是「Hand 零 WorkItem 工具」。
    # 旧断言 `WORKITEM.isdisjoint(HAND)` 已作废 —— 但**绝不能只删不补**:
    # 下面这条是新的失明红线,少了它,以后谁顺手把 accept/cancel 加进手面就没有任何东西会拦。
    # ★ 2026-08-03(ADR 0071 功能对等):Bot 侧从「仅 create」放宽到 create/get/list/accept
    #   —— 公网能建活却看不到、列不出、验收不了,是功能限制不是安全边界。
    #   **手面一个字没动**(失明红线不受影响);Bot 的 update/cancel 仍不放行。
    # ★ 2026-08-04(非顺利路径 W1):`workitem_accept` 进手面。旧断言
    #   `not (HAND & {update, accept, cancel})` 被作废,**不得只删不补** ——
    #   拆成「accept 在」+「update/cancel 仍不在」两条。
    #   判据:改造前公网 Panel 有 accept 而本地手没有,是一处**没有理由的不对称**;
    #   accept 的四道结构性前置(revision / active / **root Card 必须 done** /
    #   Artifact Index 归属)决定它只能给**已经做完**的活盖章,对手面同样成立、而且更成立。
    check("WorkItem:手面 = intake 三件 + accept;update/cancel 永不进手面;"
          "Bot 得建/读/验收但无 update/cancel",
          HAND_WI == {"workitem_create", "workitem_get", "workitem_list", "workitem_ledger"}
          and HAND_ACCEPT == {"workitem_accept", "workitem_abandon"}
          and (WORKITEM & HAND) == (HAND_WI | HAND_ACCEPT)
          and not (HAND & {"workitem_update", "workitem_cancel"})
          and (BOT & WORKITEM) == {"workitem_create", "workitem_get",
                                   "workitem_list", "workitem_accept"}
          and not (BOT & {"workitem_update", "workitem_cancel"}),
          str(sorted(WORKITEM & HAND)))
    # ★ ADR 0089:旧断言 `TEAM == {commit, discuss} and TEAM.isdisjoint(HAND)` **已作废** ——
    #   `team_commit` 进了手面。但**绝不能只删不补**(与 ADR 0084 ⑤ 同一条纪律):
    #   那条断言此前一个人守着三件事,拆开必须三件都补上,否则边界就没人守了。
    #     ① `team_commit ∈ HAND` —— 正断言。少了它,谁把 PLAN_INTENTS 收回去都没东西拦,
    #        而后果是**静默的**:面里没有 = server.py 的注册闸不成立 = 工具压根不出现在 wire 上,
    #        调用时才 tool-not-found(这正是 ADR 0088 那次 bug 的形状)。
    #     ② `team_discuss ∈ HAND` —— **2026-08-11 由负断言翻成正断言(ADR 0111)**。
    #        原文是「ADR 0089 只开规划不开议事;没有它,下次谁写 `HAND_SURFACE | TEAM_INTENTS`
    #        就顺手把议事一起放开了」。那条守卫在它成文时是对的,现在**被判据本身作废**:
    #        议事已从异步建卡改成同步返回纪要,新判据(「是否在本次对话之外占用注意力」)
    #        不再指向它。翻成正断言不是把守卫删掉 —— 是把守卫**换个方向**继续守:
    #        少了它,谁把议事收回座舱都没东西拦,而 `/ask` 的视角维会静默失去召集档。
    #     ③ `DEMOTED ∩ HAND == ∅` —— 失明的第二半仍然关着。它下面本来就有一条同名断言,
    #        在此显式并入,把「规划开了、别的写原语没跟着开」钉成一条可读的整体。
    check("① 规划进手面:team_commit ∈ HAND(ADR 0089 第五根正交轴)",
          PLAN == {"team_commit"} and PLAN <= HAND, str(sorted(PLAN - HAND)))
    check("② 议事进手面:team_discuss ∈ HAND(ADR 0111 同步化;它是 /ask 视角维的召集档)",
          TEAM == {"team_discuss"} and TEAM <= HAND and TEAM <= COCK,
          str(sorted(TEAM - HAND)))
    check("② ' 咨询进手面:profile_ask ∈ HAND(同判据:N=1 同步不建卡)",
          P.CONSULT == {"profile_ask"} and P.CONSULT <= HAND,
          str(sorted(P.CONSULT - HAND)))
    check("③ DEMOTED ∩ HAND == 作废 + HITL 解阻(失明第二半只开这些具名口)",
          (DEM & HAND) == (UNDO | {"kanban_unblock"}) and UNDO == {"kanban_cancel"},
          str(sorted(DEM & HAND)))
    # ★ 旧断言 `DEMOTED.isdisjoint(HAND)` 与 `HAND_SURFACE ⊆ INTENTS` 双双被本轮作废 ——
    #   手面第一次有了**原语**(不是意图)。**不得只删不补**,补三条:
    #     ⓐ 漏进手面的原语**恰好**是 UNDO_INTENTS(多一件少一件都红);
    #     ⓑ 其余降级原语仍全部在外(claim/sweep/complete/block/改依赖边/写记忆…);
    #     ⓒ 判据本身可断言:开的是**作废**,不是**改图**。
    # 2026-08-07:非意图集 +MEMORY_SPACE。它与前三组同性质 —— 都是「判过的例外」:
    # 中心 Memory 五件是**手侧无状态**这个存储形态的前提,不是顺手放宽(见 HAND_SURFACE 那条注释)。
    # 2026-08-11:非意图集 +CONSULT(profile_ask,ADR 0111)。同性质 —— 判过的例外:
    # 它是 N=1、同步、不建卡的咨询,按新判据不属于座舱专属。
    # 2026-08-18:非意图集 +ACTIVITY_PROBE。同性质的判过的例外:上报是机器对自己的
    # 观测,不改变系统对「该做什么」的判断;把它挡在手面外的后果是在场恒为 unknown,
    # 无人值守派卡整条链停摆。
    check("ⓐ 手面里的非意图工具**恰好**是作废 + HITL 回复/解阻 + `/brain` 后台问答 + 中心 Memory + approval_prepare + architecture/infra 路标 + 咨询 + 观测上报(都是判过的例外,不是漂移)",
          (HAND - INT) == (UNDO | HAND_HITL | BRAIN_ASK | P.MEMORY_SPACE | APPROVAL
                           | P.ARCHITECTURE | P.CONSULT | P.ACTIVITY_PROBE),
          str(sorted(HAND - INT)))
    check("ⓑ 其余降级原语仍全在手面之外(claim/sweep/complete/block/改图/写记忆)",
          (DEM - UNDO - {"kanban_unblock"}).isdisjoint(HAND),
          str(sorted((DEM - UNDO - {"kanban_unblock"}) & HAND)))
    # `kanban_claim` / `kanban_sweep` / `kanban_priority` 三件本身已退役
    # (ADR 0112),留在这个否定集合里是**故意**的:判据仍成立,而闸从"别放进来"
    # 退成"别复活"。
    check("ⓒ HITL 只开 unblock,不开 claim/sweep/reassign/priority/complete/block",
          "kanban_unblock" in HAND
          and not (HAND & {"kanban_claim", "kanban_sweep",
                           "kanban_reassign", "kanban_priority", "kanban_complete", "kanban_block"}),
          str(sorted(HAND & {"kanban_claim", "kanban_sweep", "kanban_unblock",
                             "kanban_reassign", "kanban_priority"})))
    check("只读团队咨询(surface/roster/resources)在手面(ADR 0041)",
          {"team_surface", "team_roster", "team_resources"} <= HAND)
    # 笔记写面(行动面 §8):个人笔记是创始人的资产 —— 手的沉淀走 learn_deposit 落项目记忆,
    # 不能直写 notebook。读面(recall_notebook)手一直有,不变。
    check("notebook 写面 cockpit/Bot only;手面只读不写",
          NOTEBOOK_W == {"notebook_capture"} and NOTEBOOK_W.isdisjoint(HAND)
          and "recall_notebook" in HAND and NOTEBOOK_W <= BOT)
    check("COCKPIT_SURFACE = HAND + 全部 cockpit capability",
          COCK == HAND | TEAM | DEM | SQUAD | DECLARE | CONSULT | RECORDS | WORKITEM
                  | APPROVAL | NOTEBOOK_W | SESSIONS | CRON | AGENT | USER_ADMIN | USER_AUTH
                  | HANDS | TEAM_DRAFTS | PROJECT_DREAM | PROJECT_MUTATIONS
                  | P.ACTIVITY_TRIAGE)
    # ★ 账号面的两条边界(实施计划 W0)。判据与 cron 写面同款,而且更硬:
    #   cron 写的是"未来要执行的指令",账号写的是**"未来谁能进来"** ——
    #   一次注入就能给自己开一个长期账号,且它绕过的是整个身份体系而不是某一个资源。
    check("① 开户面(USER_ADMIN)一件都不进公网 panel 面 —— 那是持久化,不是会话",
          USER_ADMIN.isdisjoint(BOT), sorted(USER_ADMIN & BOT))
    check("② 账号面整体不进手面 —— 手连『有哪些用户』都不该看得见",
          (USER_ADMIN | USER_AUTH).isdisjoint(HAND), sorted((USER_ADMIN | USER_AUTH) & HAND))
    check("③ 登录三件必须在 panel 面 —— 用户表在私域,公网机读不到,登录只能问大脑",
          USER_AUTH <= BOT, sorted(USER_AUTH - BOT))
    check("④ 「我的手」进 panel 面(配钥匙 ≠ 造人;判据见 persona.HAND_INTENTS)",
          HANDS <= BOT, sorted(HANDS - BOT))
    check("⑤ 「我的手」不进手面 —— 手不该能给自己再签一把钥匙",
          HANDS.isdisjoint(HAND), sorted(HANDS & HAND))
    # ★ cron **写面**是唯一一个既能写、又一个工具都不进 Bot 面的能力域。这条断言就是那个决定的守卫:
    # Bot 是 LLM,给它建定时 prompt 的能力 = 让注入面**自复制**(注入成功一次 → 留下一个
    # 每天自己再跑一遍的后门)。看板动作能进 Bot 面(ADR 0083)改的是**既有卡的状态**;
    # cron 写的是**未来要执行的指令** —— 不是同一档风险,别拿前者的先例给后者背书。
    # ★ 2026-08-03:只读四件已放行给 Bot(快照只出 has_prompt 布尔,公网否则答不出
    #   「定时任务在跑什么」;按需读正文的先例是 kanban_card)。故断言从「整域隔离」
    #   拆成读写两条 —— 拆开写才拦得住「整组 | CRON_INTENTS 顺手带进去」。
    check("cron 写面隔离:不进 Bot 面 / 不进手面;全域仍 ⊆ 座舱面",
          CRON == set(P.CRON_READ) | set(P.CRON_WRITE)
          and set(P.CRON_WRITE).isdisjoint(BOT) and CRON.isdisjoint(HAND) and CRON <= COCK,
          str(sorted((set(P.CRON_WRITE) & BOT) | (CRON & HAND))))
    check("cron 只读四件在 Bot 面(公网要答得出「系统在我不看时干什么」)",
          set(P.CRON_READ) <= BOT, str(sorted(set(P.CRON_READ) - BOT)))
    check("cron 无 cron_list(列表在快照里,同一份数据不开第二个出口)", "cron_list" not in CRON)
    # ★ agent 中继(ADR 0088 改):panel 面必须**全给** —— 中继是座舱唯一的问答/执行通道。
    #   `/brain` 再把 start/observe/cancel 三件放给手,让 CLI 与 Action bot 共用同一条后台通天窗。
    #   `/next` 的职责仍是 pending HITL 收件箱,不是直接操作 agent run。
    #   旧断言写的是 `AGENT.isdisjoint(BOT)`,那条的主语是"panel 里的 LLM";
    #   LLM 已随 ADR 0088 删除,而那条断言反过来把真正需要它的 panel 进程也挡住了。
    check("agent 中继:手面与 panel 面都能走完整中继(`/brain`/Action bot 等价);`/next` 仍只用 pending HITL",
          AGENT <= HAND and AGENT <= COCK and AGENT <= BOT,
          str(sorted((AGENT & HAND) | (AGENT - BOT))))
    check("surface_for(hand)=HAND_SURFACE · surface_for(orchestrator)=COCKPIT_SURFACE",
          set(P.surface_for("hand")) == HAND and set(P.surface_for("orchestrator")) == COCK)
    # 关键失明不变量:写/家务原语永不在手面。
    # 允许进手面的都从泄漏集里扣掉,且**每一条都指向一条判据**:
    #   只读团队咨询(0041)· WorkItem intake(0084)· 规划(0089)· 作废 + 验收(本轮对称性)
    #   · 议事与咨询(0111:同步、不建卡、不写 board,判据不再指向它们)。
    # ⚠️ `TEAM`/`CONSULT` 2026-08-11 从泄漏集里移出 —— **这不是把闸放松**:
    #    它们各自被上面 ② / ②' 两条**正断言**接管了,收回座舱一样会红。
    #    泄漏集守的是"没人明确判过的东西漏进来",判过的走具名断言。
    leaks = HAND & ((DEM - UNDO - {"kanban_unblock"}) | SQUAD | DECLARE | RECORDS
                    | (WORKITEM - HAND_WI - HAND_ACCEPT) | NOTEBOOK_W)
    check("手面零泄漏(无其余写原语、无声明/Records/笔记写、无 WorkItem update/cancel)",
          not leaks, str(leaks))

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    sys.exit(0 if ok == n else 1)


if __name__ == "__main__":
    main()
