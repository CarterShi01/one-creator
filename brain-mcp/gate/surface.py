"""brain-mcp · surface — 能力清单解析(ADR 0034 §6,取代 OC_MCP_PERSONA env-var)。

把"部分可见"拆成三正交关注点:
  · 能力 scope = 看到哪些工具 —— 由 (principal, role) 解析出 manifest(本文件)。
  · 强制      = 由 hand —— hand:none 走 Hermes 原生失明;外部手走 brain-mcp 的本 manifest 端点。
  · 审计      = 由 principal —— 连接寻址 /p/<principal>/role/<role>,落审计 + 可单独收权。

关键事实(为什么不是"role 决定座舱面"):team_* 座舱面是 **founder 座舱**(principal/模式)特权,
不是某个 roster 角色的能力 —— cto/team-consult/team-discuss 虽脑侧但 hand:none、走原生 kanban 不连 brain-mcp。
故映射:**所有 roster 角色 → HAND_SURFACE(worker 失明);只有特殊 `cockpit` 角色 + 授权 principal → COCKPIT_SURFACE**。
单进程 role-in-URL 下,cockpit 必须按 principal 授权,否则任何手都能要座舱面 → fail-closed 降级为 HAND_SURFACE。

保 ADR 0011 失明不变式:worker 的 manifest 缺 team_*/recall_board(full)/写原语;同 Hermes 原生给 hand:none 的收窄面同构。
"""
import json
import os

from persona import PANEL_SURFACE, COCKPIT_SURFACE, HAND_SURFACE  # 工具集真相源仍在 persona(避免重复定义)

# 座舱角色名(founder 编排控制台;不是 roster 角色)。
COCKPIT_ROLES = frozenset({"cockpit", "orchestrator"})
BOT_ROLES = frozenset({"cockpit-bot"})

# 哪些 principal 可用座舱面(env 可配,默认仅 founder)。单进程下这是座舱授权闸,
# 替代旧的"独占 :8932 端口 + tailnet ACL"。
def cockpit_principals():
    raw = os.environ.get("OC_COCKPIT_PRINCIPALS", "founder")
    return frozenset(p.strip() for p in raw.split(",") if p.strip())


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
        for forbidden in ("team_commit", "kanban_complete", "memory_write",
                  "record_append", "record_list",
                  # cron 写面:定时、无人在环触发的 agent 指令。手面绝不该碰。
                  "cron_create", "cron_update", "cron_run_now",
                  # agent 中继:能起一个有 shell 权限的后台 run。手面更不该碰。
                  "agent_run_start", "agent_run_message"):
            if forbidden in s:
                errs.append(f"契约 #9:{role} 手面竟有座舱/写原语 {forbidden}(失明破)")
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
    forbidden_bot = {"team_commit", "kanban_claim", "kanban_sweep", "work_next", "record_list",
                     "workitem_update", "workitem_cancel",
                     "session_create", "session_list", "session_get",
                     "session_append_turn", "session_delete",
                     "cron_create", "cron_update", "cron_delete", "cron_pause", "cron_resume",
                     "cron_run_now",
                     # ★ agent 中继**整面**不给 Bot(读也不给)—— 与 cron 只读放行不同:
                     # cron 只读是"看排期",agent 起的是一个**有 shell 权限**的后台 run,
                     # 连 observe 都不能给(拿到 run_id 就能顺着 approve)。
                     # 给 LLM 这个面 = 把注入面直接接到执行面上。
                     "agent_run_start", "agent_run_observe", "agent_run_status",
                     "agent_run_cancel", "agent_run_approve", "agent_run_clarify",
                     "agent_run_message"}
    if forbidden_bot & surface_for("founder", "cockpit-bot"):
        errs.append("cockpit-bot 暴露了 worker/housekeeping/执行器能力")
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
