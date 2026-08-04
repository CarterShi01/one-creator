"""brain-mcp · surface — 能力清单解析(ADR 0034 §6,取代 OC_MCP_PERSONA env-var)。

把"部分可见"拆成三正交关注点:
  · 能力 scope = 看到哪些工具 —— 由 (principal, role) 解析出 manifest(本文件)。
  · 强制      = 由 hand —— hand:none 走 Hermes 原生失明;外部手走 brain-mcp 的本 manifest 端点。
  · 审计      = 由 principal —— 连接寻址 /p/<principal>/role/<role>,落审计 + 可单独收权。

关键事实(为什么不是"role 决定座舱面"):team_* 座舱面是 **founder 座舱**(principal/模式)特权,
不是某个 roster 角色的能力 —— cto/team-consult/team-discuss 虽脑侧但 hand:none、走原生 kanban 不连 brain-mcp。
故映射:**所有 roster 角色 → HAND_SURFACE(worker 失明);只有特殊 `cockpit` 角色 + 授权 principal → COCKPIT_SURFACE**。
单进程 role-in-URL 下,cockpit 必须按 principal 授权,否则任何手都能要座舱面 → fail-closed 降级为 HAND_SURFACE。

保 ADR 0011 失明不变式:worker 的 manifest 缺议事/recall_board(full)/写原语;同 Hermes 原生给 hand:none 的收窄面同构。
⚠️ ADR 0089 起 `team_commit`(规划)**在** worker manifest 里 —— 规划发生在领卡之前/之外,
不在执行路径上;失明的第一半(整板)由 `recall_api` 的运行时判定独立守住,与本文件无关。
"""
import json
import os

from persona import PANEL_SURFACE, COCKPIT_SURFACE, HAND_SURFACE  # 工具集真相源仍在 persona(避免重复定义)

# 座舱角色名(founder 编排控制台;不是 roster 角色)。
COCKPIT_ROLES = frozenset({"cockpit", "orchestrator"})
BOT_ROLES = frozenset({"cockpit-bot"})

# 哪些 principal 可用座舱面。单进程下这是座舱授权闸,替代旧的"独占 :8932 端口 + tailnet ACL"。
#
# ★ 实施计划 W0 起,真相源是**平台用户表**(`tenancy/users_store`):任何 active 用户
#   都够得着座舱面 —— 单租户多成员形态下 member 本来就要用座舱看共享项目。
#   `owner` 与 `member` 的差别**不在这一层**:能力面判不到"是不是 owner",
#   那道判在 `users_api` 的工具体里(两道闸正交,见 users_api docstring)。
#
# env `OC_COCKPIT_PRINCIPALS` 保留为**并集的一半**,不是被取代:
#   ① bootstrap —— 用户表还不存在时(首次部署)不能把所有人关在门外;
#   ② 回滚路径 —— W0 若要退掉,摘掉用户表即可回到纯 env 行为。
def cockpit_principals():
    raw = os.environ.get("OC_COCKPIT_PRINCIPALS", "founder")
    from_env = {p.strip() for p in raw.split(",") if p.strip()}
    try:
        import users_store
        return frozenset(from_env | set(users_store.active_ids()))
    except Exception:  # noqa: BLE001  用户表不可读 ≠ 座舱不可用;退回 env(fail-open 到旧行为)
        return frozenset(from_env)


def surface_for(principal, role):
    """(principal, role) → 应注册/暴露的工具集(frozenset)。fail-closed:未授权座舱请求降级为手面。"""
    role = (role or "").strip().lower()
    principal = (principal or "").strip().lower()
    if role in BOT_ROLES:
        return PANEL_SURFACE if principal in cockpit_principals() else frozenset()
    if role in COCKPIT_ROLES:
        return COCKPIT_SURFACE if principal in cockpit_principals() else HAND_SURFACE
    return HAND_SURFACE   # 所有 roster worker 角色:失明手面


def is_cockpit(principal, role):
    return (role or "").strip().lower() in (COCKPIT_ROLES | BOT_ROLES) \
        and (principal or "").strip().lower() in cockpit_principals()


# ── manifest 物化(编译期产物;server.py 按连接的 (principal,role) 读对应 manifest)──
def emit_manifests(out_dir, roster_roles):
    """为每个 roster 角色 + cockpit 写一份 manifest JSON 到 out_dir。
    roster_roles = [role_name, ...]。worker 角色用一个代表 principal(不影响其手面结果)。"""
    os.makedirs(out_dir, exist_ok=True)
    written = []
    for r in roster_roles:
        surf = sorted(surface_for("worker", r))
        json.dump({"role": r, "principal_class": "worker", "surface": surf, "cockpit": False},
                  open(os.path.join(out_dir, f"{r}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        written.append(r)
    # cockpit(founder 授权)
    json.dump({"role": "cockpit", "principal_class": "founder", "surface": sorted(COCKPIT_SURFACE), "cockpit": True},
              open(os.path.join(out_dir, "cockpit.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    written.append("cockpit")
    json.dump({"role": "cockpit-bot", "principal_class": "founder", "surface": sorted(PANEL_SURFACE), "cockpit": True},
              open(os.path.join(out_dir, "cockpit-bot.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    written.append("cockpit-bot")
    return written


def selftest():
    errs = []
    # 1) worker 角色 = 恰好 HAND_SURFACE(契约 #9 失明 + #1 保留 learn_deposit/recall)
    for role in ("dev", "architect", "qa", "researcher", "notebook-editor"):
        s = surface_for("worker", role)
        if s != HAND_SURFACE:
            errs.append(f"{role} 手面 != HAND_SURFACE")
        for must in ("learn_deposit", "recall_memory", "recall_board"):
            if must not in s:
                errs.append(f"契约 #1:{role} 手面缺 {must}")
        for forbidden in ("team_discuss", "kanban_complete", "memory_write",
                  # 改依赖边 = 改执行计划(ADR 0083 §3);claim 抢 dispatcher 的 run;
                  # sweep 是家务。这三类**不是撤销**,对称性判据不覆盖它们。
                  "kanban_claim", "kanban_sweep", "kanban_block",
                  "kanban_unblock", "kanban_reassign", "kanban_priority",
                  # WorkItem 的范围变更与杀活:与"给做完的活盖章"不是一档风险(ADR 0084 原判)。
                  "workitem_update", "workitem_cancel",
                  "record_append", "record_list",
                  # cron 写面:定时、无人在环触发的 agent 指令。手面绝不该碰。
                  "cron_create", "cron_update", "cron_run_now",
                  # agent 中继:能起一个有 shell 权限的后台 run。手面更不该碰。
                  "agent_run_start", "agent_run_message",
                  # 账号面:手连"有哪些用户"都不该看得见(实施计划 W0)。
                  "user_invite", "user_list", "user_status", "user_revoke_sessions",
                  "user_activate"):
            if forbidden in s:
                errs.append(f"契约 #9:{role} 手面竟有座舱/写原语 {forbidden}(失明破)")
        # ★ ADR 0089:`team_commit` 从本黑名单移出 —— 规划权是第五根正交轴,任何手可发起
        #   (判据:规划发生在领卡之前/之外,不在执行路径上)。**但不能只删不补**:
        #   删掉一条负断言而不补正断言,等于这个位置从此没人守。补一条正的,
        #   并把接替它的负断言(`team_discuss`)留在上面的黑名单里 ——
        #   一进一出成对出现,才看得出这是一次判过的放开,不是一次遗漏。
        # ★ 非顺利路径 W1:`kanban_cancel`/`kanban_comment`/`workitem_accept` 同理进手面,
        #   判据是**创建/撤销对称**(你能创建的就该能作废)+ accept 的四道结构性前置。
        #   同样一进一出:黑名单里补上 `kanban_complete` 之外的其余改图动作。
        for must_have in ("team_commit", "kanban_cancel", "kanban_comment",
                          "workitem_accept", "workitem_abandon"):
            if must_have not in s:
                errs.append(f"{role} 手面缺 {must_have}(面没放开 = wire 上注册不出来)")
    # 2) cockpit + 授权 principal = COCKPIT_SURFACE
    if surface_for("founder", "cockpit") != COCKPIT_SURFACE:
        errs.append("founder+cockpit != COCKPIT_SURFACE")
    if "team_commit" not in surface_for("founder", "cockpit"):
        errs.append("座舱缺 team_commit")
    if not {"record_append", "record_list"} <= surface_for("founder", "cockpit"):
        errs.append("座舱缺 Records 能力")
    if surface_for("founder", "cockpit-bot") != PANEL_SURFACE:
        errs.append("founder+cockpit-bot != PANEL_SURFACE")
    # ★ ADR 0083:看板写闭集 + 两个读工具已逐条过判放行给 Bot(私域**可控面**),
    # 故 kanban_complete 从本集移出。但 claim/sweep **永不放行**:
    #   · claim 会与 Hermes dispatcher 抢同一个 run(造出无执行者的 running 卡);
    #   · sweep 是家务原语,不是工作面。
    # claim 原本不在本集里(靠“没加进去”隐式挡住),现在**显式写进来** ——
    # 看板面已经开了一道口,靠遗忘来守边界不行了。
    # session_* 同理:会话是**人**在管的东西,让 bot 的 LLM 能列/删你的历史没有任何好处,
    # 只多一个攻击面。它不是一条 L0 能力,不该出现在任何 manifest 里。
    #
    # ★ cron **写面**同理,而且更硬:Bot 是 LLM,给它 `cron_create` = 让注入面**自复制**
    # (注入成功一次就留下一个每天自己再跑的后门)。看板动作改的是既有卡的状态,
    # cron 写的是**未来要执行的指令** —— 不是同一档风险,别拿前者的先例给后者背书。
    #
    # ── 2026-08-03 摘出的两组(ADR 0071 功能对等:「属功能限制 → 删掉」)────────────
    # 本集曾经是一张 25 项黑名单,其中两组经复核**不是安全边界,是功能限制**:
    #   · `workitem_get/list/accept` —— 公网能建活却看不到、列不出、验收不了,是半条路。
    #     accept 有四道结构性前置(revision / active / **root Card 必须 done** / Artifact
    #     Index 归属校验),盖不了没做完的章。`update`/`cancel` **留在集内**:那是改范围与杀活。
    #   · `cron_get/runs/run_output/status` —— 上面的注入论证是关于**写**的,盖不住读。
    #     快照只出 `has_prompt` 布尔,于是公网连「定时任务在跑什么」都答不了,而看不见的
    #     自动化比看得见的危险。按需读正文的先例是 `kanban_card`(正文不进常驻快照、
    #     只走按需端点)。**六个写工具原样封死。**
    #
    # ── 2026-08-04 顺修的一处 doc↔test 漂移(本断言曾恒红)──────────────────────
    # 本集原先还含 `session_*` 五件与 `agent_run_*` 七件,依据是「不给 panel 里的 LLM」。
    # **ADR 0088 已经把那个 LLM 整个删了**,并据此把两组显式加进 `PANEL_SURFACE`
    # (见 persona.py 的逐条论证:不加则 `server.py` 的 `& _surface` 恒不成立,
    #  会话功能与整条 agent 中继的 panel→brain 那一跳**结构上跑不通**)。
    # persona.py 改了、本断言没跟着改 → 这一条从那次提交起一直是红的。
    # 现按 ADR 0088 的既定结论对齐;`kanban_claim`/`sweep`/`cron 写面` 等**原样封死**。
    forbidden_bot = {"team_commit", "kanban_claim", "kanban_sweep", "work_next", "record_list",
                     "workitem_update", "workitem_cancel",
                     "cron_create", "cron_update", "cron_delete", "cron_pause", "cron_resume",
                     "cron_run_now",
                     # ★ 账号面永不进 Bot(实施计划 W0):cron 写的是"未来要执行的指令",
                     # 账号写的是**"未来谁能进来"** —— 一次注入就能给自己开一个长期账号,
                     # 且它绕过的是整个身份体系而不是某一个资源。
                     "user_invite", "user_list", "user_status", "user_revoke_sessions"}
    if forbidden_bot & surface_for("founder", "cockpit-bot"):
        errs.append("cockpit-bot 暴露了 worker/housekeeping/执行器/账号能力:%s"
                    % sorted(forbidden_bot & surface_for("founder", "cockpit-bot")))
    # 正断言:ADR 0088 要求这两组**必须在**面里,否则 panel 那一跳跑不通。
    # 与上面的封禁集合成对出现 —— 少了它,下次有人"顺手收窄"会再次静默弄坏中继。
    if not (PANEL_SURFACE >= {"session_create", "session_list", "session_get",
                              "session_append_turn", "session_delete"}):
        errs.append("ADR 0088:session_* 必须在 Panel 面(否则会话功能默默不工作)")
    if not (PANEL_SURFACE >= {"agent_run_start", "agent_run_observe", "agent_run_status"}):
        errs.append("ADR 0088:agent 中继必须在 Panel 面(否则 panel→brain 那一跳跑不通)")
    # 放行是**逐条**的,不是整组的:cron 只读进面不等于写面可以跟着进来。
    # 这条正断言把「读放行了、写别顺手跟上」钉死,避免下次有人整组 `| CRON_INTENTS`。
    if not (PANEL_SURFACE & {"cron_get", "cron_runs", "cron_run_output", "cron_status"}) == {
            "cron_get", "cron_runs", "cron_run_output", "cron_status"}:
        errs.append("cron 只读四件应在 Bot 面(公网否则答不出『定时任务在跑什么』)")
    # 3) cockpit + 未授权 principal = fail-closed 降级手面(安全)
    if surface_for("tseme", "cockpit") != HAND_SURFACE:
        errs.append("安全:未授权 principal 请求 cockpit 未 fail-closed 降级")
    if surface_for("tseme", "cockpit-bot"):
        errs.append("安全:未授权 principal 请求 cockpit-bot 未 fail-closed 为空面")
    print("=== surface selftest ===")
    if errs:
        for e in errs:
            print("  ✗", e)
        print(f"FAIL: {len(errs)} 错")
        return 1
    print(f"✓ PASS:worker 失明面(含 learn_deposit/recall、无座舱/写原语)· cockpit 授权面 · 未授权 fail-closed")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(selftest())
