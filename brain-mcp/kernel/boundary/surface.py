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

from persona import PANEL_SURFACE, COCKPIT_SURFACE, HAND_SURFACE, FULL_SURFACE  # 工具集真相源仍在 persona(避免重复定义)

# 座舱角色名(founder 编排控制台;不是 roster 角色)。
COCKPIT_ROLES = frozenset({"cockpit", "orchestrator"})
BOT_ROLES = frozenset({"cockpit-bot"})
_ACTIVE_IDS = None


def register_active_ids(fn):
    global _ACTIVE_IDS
    _ACTIVE_IDS = fn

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
        return frozenset(from_env | set(_ACTIVE_IDS())) if _ACTIVE_IDS else frozenset(from_env)
    except Exception:  # noqa: BLE001  用户表不可读 ≠ 座舱不可用;退回 env(fail-open 到旧行为)
        return frozenset(from_env)


def surface_for(principal, role):
    """(principal, role) → 应注册/暴露的工具集。**ADR 0091 起恒为全量。**

    ## 为什么这里可以一律放行

    0091 把「能力」与「数据」彻底分开:

      · **能力**由**一道认证门**统一放行 —— 门在北京公网机(账密 / token),
        到得了 brain-mcp 就是已认证。再按 (principal, role) 切一次能力面,
        是在回答一个已经被回答过的问题。
      · **数据**由**一条归属规则**统一隔离 —— `kernel/boundary/scope.py`,
        逐请求、行级、fail-closed。**用户之间的隔离在那儿,不在这儿。**

    所以这个函数塌成一行不是"放弃隔离",是把隔离挪到了它该在的那一层。
    W1 先把那一层接满(`recall_board`/`work_*`/`team_commit`/`learn_deposit`/
    记忆/记录/会话)并用 `selftest_scope_exhaustive` 穷举守住,**然后**才有这一行 ——
    顺序反了会有一段"能力已放开、隔离还没接上"的真空期(0091 §4)。

    ⚠️ 参数保留但不再参与判断:调用点还在传,一次性改签名会把这次塌缩混进
    一堆无关改动里。清理调用点是后续动作。
    """
    return FULL_SURFACE


def is_cockpit(principal, role):
    """ADR 0091 起恒真 —— 座舱面与手面不再是两个面。理由同 `surface_for`。"""
    return True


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
    """能力面的红绿例 —— **契约已被 ADR 0091 换过一次,这里是新契约。**

    ## 旧契约(0091 之前)守的是什么,它去哪了

    旧版这里有一张长长的黑名单:worker 手面不许有 `team_discuss` / `kanban_complete` /
    `cron_create` / `agent_run_start` / `user_invite` …… 一共 25 项,每一项都带着
    "为什么这个不能给手"的论证。**那些论证没有作废,是换了承载**:

      · "不能给**别的用户**碰" → 搬到 `kernel/boundary/scope.py` 的归属行级过滤,
        由 `tests/selftest_scope_exhaustive.py` **穷举**守着(每个工具要么过闸、
        要么写明豁免理由)。那份穷举比这张黑名单强:黑名单漏一条就 fail-open,
        穷举漏一条会当场红。
      · "不能给**未认证的**碰" → 搬到那道认证门(北京公网机的账密 / token)。

    所以本函数**不再断言"谁看不到什么工具"** —— 那个问题 0091 之后只有一个答案。
    它改为断言三件事,每一件都是"塌缩没塌坏"的证据。

    ⚠️ 第三条尤其重要:能力面一律放行**只有在隔离确实搬走了之后**才成立。
    如果哪天 `scope.py` 被删了而这里还一律放行,那就是一个纯粹的放开。
    把这条依赖写成断言,是为了让它删不掉而不被发现。
    """
    errs = []

    # ① 恒等:认证过就全有,与 (principal, role) 无关(0091「能力无差别」)。
    for principal, role in (("founder", "cockpit"), ("founder", "cockpit-bot"),
                            ("tseme", "cockpit"), ("tseme", "cockpit-bot"),
                            ("worker", "dev"), ("worker", "notebook-editor"),
                            ("", ""), ("anyone", "no-such-role")):
        if surface_for(principal, role) != FULL_SURFACE:
            errs.append(f"能力面应恒为全量:({principal!r},{role!r}) 拿到的不是 FULL_SURFACE")
        if not is_cockpit(principal, role):
            errs.append(f"is_cockpit 应恒真:({principal!r},{role!r})")

    # ② 完备:塌缩是把三份并起来,**不能反而少了工具**。
    for name, surf in (("HAND", HAND_SURFACE), ("COCKPIT", COCKPIT_SURFACE),
                       ("PANEL", PANEL_SURFACE)):
        missing = surf - FULL_SURFACE
        if missing:
            errs.append(f"塌缩丢了 {name} 面的工具:{sorted(missing)}")
    # ADR 0088 的两组正断言原样保留 —— 它们守的是"面里必须有",与谁能用无关,
    # 少了它们 panel→brain 那一跳会静默不工作。
    if not (FULL_SURFACE >= {"session_create", "session_list", "session_get",
                             "session_append_turn", "session_delete"}):
        errs.append("ADR 0088:session_* 必须在面里(否则会话功能默默不工作)")
    if not (FULL_SURFACE >= {"agent_run_start", "agent_run_observe", "agent_run_status"}):
        errs.append("ADR 0088:agent 中继必须在面里(否则 panel→brain 那一跳跑不通)")
    if not (FULL_SURFACE >= {"cron_get", "cron_runs", "cron_run_output", "cron_status"}):
        errs.append("cron 只读四件必须在面里(否则答不出『定时任务在跑什么』)")
    if "team_commit" not in FULL_SURFACE:
        errs.append("面里缺 team_commit(ADR 0089:任何手都可发起规划)")

    # ③ ★ 隔离确实搬走了 —— 能力面敢一律放行的**前提**。
    #    这条不是形式主义:没有它,谁把 scope.py 删了,上面那个"恒为全量"
    #    就从"隔离在别处"变成"没有隔离",而且不会有任何东西报错。
    import os as _os
    _gate = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),
                          "intent", "control", "scope.py")
    if not _os.path.isfile(_gate):
        errs.append("★ 隔离闸 kernel/boundary/scope.py 不见了 —— 能力面一律放行的前提没了")
    else:
        _src = open(_gate, encoding="utf-8").read()
        if "VIEWER.resolve" not in _src or "can_see" not in _src:
            errs.append("★ 隔离闸还在但不再判身份/可见性 —— 同上,前提没了")

    print("=== surface selftest ===")
    if errs:
        for e in errs:
            print("  ✗", e)
        print(f"FAIL: {len(errs)} 错")
        return 1
    print(f"✓ PASS:能力无差别(恒 {len(FULL_SURFACE)} 件)· 塌缩不丢工具 · 隔离闸在位")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(selftest())
