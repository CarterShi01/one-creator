#!/usr/bin/env python3
"""sensors.py — checkup 的四层传感器(ADR 0074 · brief B2)。

**三条铁律**(违反即返工):

① **零 LLM。** 这里只**测量**,不判断。任何"要不要合并/该不该归档"的语义判断
   出现在本文件里就是错的 —— 那是 project-learner 的活(brief B3)。

② **纯派生器,不新建采集器。** 信号只能来自三处:
     · 快照(`brain-mcp/projection/snapshot.py::build()`)
     · 声明层(`project/.gen/projects.v1.json` + `goal/core/goals.yaml`)
     · 物化落点(经 `apply.py::drift_findings()`)
   **不许**自己查 git、ping 服务、直读 kanban.db。
   对照 team:`team/team-ops/checkup.py` 必须自建采集器,是因为路由混淆矩阵
   **没有现成数据源**;project 的信号已在快照九源里,再建一套就是第二份口径,必然漂移。

③ **数据不可用 → 诚实降级,绝不填 0。**
   `available: False` + `reason` 是正确输出;`share: 0` 是**错误输出**。
   把"不知道"编码成 0,正是 project-learner 会开出错误方子的直接原因
   (它会看到"这个目标份额 0%"然后建议你把它砍掉,而事实只是看板没接线)。
"""
import datetime
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
REPO = os.path.dirname(PROJECT)


# ── 通用 ─────────────────────────────────────────────────────────────────────

def finding(code, level, detail, target_kind=None, slug=None, evidence=None):
    """一条发现。`code` 是**稳定标识符**(learner 与阈值配置按它引用),格式 `S<n>-<kebab>`。"""
    f = {"code": code, "level": level, "detail": detail}
    if slug:
        f["target"] = {"kind": target_kind or "project", "slug": slug}
    if evidence:
        f["evidence"] = evidence
    return f


def degraded(reason):
    """不可用的传感器。**绝不**返回 `{available: True, findings: []}` 来假装没问题。"""
    return {"available": False, "reason": reason, "findings": []}


def ok(findings, reason=None):
    return {"available": True, "reason": reason, "findings": findings}


# ── S1 声明健康 ──────────────────────────────────────────────────────────────

_S1_LEVEL = {"error": "high", "warn": "warn", "info": "info"}


def s1_declaration():
    """复用 `validate_projects.check()` —— **不重写一行检查逻辑**。

    那边已经把 12 条不变式写成带稳定 code 的结构化结果,这里只做 level 映射。
    (若哪天有人想在这里"顺手多查一条",答案是:去 validate_projects 加,
    否则 CI 与体检会各说各话。)
    """
    sys.path.insert(0, os.path.join(PROJECT, "materialize", "model"))
    try:
        import validate_projects as V
    except Exception as e:
        return degraded(f"validate_projects 不可导入:{type(e).__name__}: {e}")

    out, skipped = [], []
    for f in V.check():
        if f["code"].endswith("-skipped"):
            skipped.append(f["detail"])
            continue
        out.append(finding(f["code"], _S1_LEVEL.get(f["level"], "info"), f["detail"],
                           slug=f.get("slug")))
    reason = ("部分子检查跳过:" + " · ".join(skipped)) if skipped else None
    return ok(out, reason)


# ── S2 三层漂移 ──────────────────────────────────────────────────────────────

def s2_drift():
    """声明 ↔ Storage `project.registry` ↔ `<workdir>/.oc/` 的一致性。

    经 `apply.py::drift_findings()` —— **不 import 它的内部函数、也不解析它的文案**:
    那边有自己的手/路径解析逻辑,复制会漂。
    """
    sys.path.insert(0, os.path.join(PROJECT, "materialize", "compile"))
    try:
        import apply as A
    except Exception as e:
        return degraded(f"apply.py 不可导入:{type(e).__name__}: {e}")
    try:
        bad, skipped, available, reason = A.drift_findings()
    except Exception as e:
        return degraded(f"drift 跑不起来:{type(e).__name__}: {e}")
    if not available:
        return degraded(reason)
    out = [finding(b["code"], b["level"], b["detail"], slug=b.get("slug"),
                   evidence=b.get("evidence")) for b in bad]
    return ok(out, f"跳过 {skipped} 个未物化/本机无句柄的项目" if skipped else None)


# ── 快照(S3/S4 的共同数据源)──────────────────────────────────────────────────

def load_snapshot():
    """经 `brain-mcp/projection/snapshot.py::build()` 现取。**不走 HTTP、不读 bus 文件** ——
    checkup 跑在私域(cron 或被 learner 调用),build() 直接可用。

    返回 `(snap, None)` 或 `(None, reason)`。`build()` 自身永不抛(逐源 probe 容错),
    但 import 它可能失败(裸 host 无 hermes vendor)。
    """
    for d in (os.path.join(REPO, "brain-mcp"),
              os.path.join(REPO, "brain-mcp", "projection")):
        if d not in sys.path:
            sys.path.insert(0, d)
    try:
        import _repo  # noqa: F401
        from snapshot import build
    except Exception as e:
        return None, f"projection/snapshot 不可导入:{type(e).__name__}: {e}"
    try:
        return build(), None
    except Exception as e:                       # build 号称不抛,但不赌
        return None, f"snapshot.build() 抛了:{type(e).__name__}: {e}"


# ── S3 运行态 ────────────────────────────────────────────────────────────────

def _iso_days_ago(s, today=None):
    """ISO 时间戳距今天数;解析不了返回 None(**不猜**)。"""
    if not s:
        return None
    try:
        t = datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    now = today or datetime.datetime.now(t.tzinfo) if t.tzinfo else (today or datetime.datetime.now())
    return max(0, (now - t).days)


def s3_runtime(snap, projects, th):
    """实例死活 · 看板停滞 · 最后活动时间。

    ⚠️ **当前必然降级**:看板是整板快照、未按项目切(oc-cockpit PLAN §7 未决 5),
    `projects[].instances` 在投影层未接线时也是 undefined。
    B5(project-instance-attribution)落地前,这里给不出可信数字 —— 那就**明说不可信**,
    而不是把每个项目都填成 0(那会让 learner 以为全员停滞)。
    """
    if snap is None:
        return degraded("快照不可用"), {}

    boards = snap.get("boards")
    if boards is None:
        pipeline = snap.get("work_pipeline") or {}
        if not pipeline.get("board"):
            return degraded("看板未按项目切且整板快照也为空(B5 未落地),运行态信号不可信"), {}
        return degraded("看板是整板快照、未按项目切(B5 未落地),运行态信号不可信"), {}

    # instances 住在**快照**的 projects[] 里,不在声明层 —— 按 slug 建索引再查。
    # (声明层是慢变的身份,实例是运行态,ADR 0069 的三层分离在这里必须记住。)
    snap_by_slug = {p.get("slug"): p for p in (snap.get("projects") or []) if p.get("slug")}

    out, per = [], {}
    for p in projects:
        slug = p["slug"]
        bs = boards.get(p.get("board") or slug)
        inst = (snap_by_slug.get(slug) or {}).get("instances")
        idle = None
        cands = [_iso_days_ago((bs or {}).get("last_move_at"))]
        for i in (inst or []):
            cands.append(_iso_days_ago(i.get("last_active_at")))
        known = [c for c in cands if c is not None]
        if known:
            idle = min(known)
        per[slug] = {
            "idle_days": idle,
            "running": len((bs or {}).get("running") or []) if bs else None,
            "blocked": len((bs or {}).get("blocked") or []) if bs else None,
        }
        # 三者全不可得 → idle_days=None,**不报停滞**(不知道 ≠ 停滞)
        if idle is not None:
            if idle > th["idle_high"]:
                out.append(finding("S3-idle-long", "high",
                                   f"{idle} 天零动静(> {th['idle_high']})", slug=slug,
                                   evidence={"idle_days": idle}))
            elif idle > th["idle_warn"]:
                out.append(finding("S3-idle", "warn",
                                   f"{idle} 天零动静(> {th['idle_warn']})", slug=slug,
                                   evidence={"idle_days": idle}))
        for i in (inst or []):
            if i.get("state") == "dead":
                out.append(finding("S3-instance-dead", "high",
                                   f"实例 {i.get('kind')}/{i.get('name')} 已死", slug=slug,
                                   evidence={"instance": i}))
        if bs and bs.get("oldest_blocked_at"):
            d = _iso_days_ago(bs["oldest_blocked_at"])
            if d is not None and d > th["blocked_days"]:
                out.append(finding("S3-blocked-stale", "warn",
                                   f"最老一张 blocked 卡已 {d} 天(> {th['blocked_days']})",
                                   slug=slug, evidence={"days": d}))
    return ok(out), per


# ── S4 组合层 ────────────────────────────────────────────────────────────────

def _norm(d):
    """min-max 归一到 [0,1]。全相等 → 全 0.5(不制造虚假差异)。"""
    if not d:
        return {}
    lo, hi = min(d.values()), max(d.values())
    if hi == lo:
        return {k: 0.5 for k in d}
    return {k: (v - lo) / (hi - lo) for k, v in d.items()}


def _horizon_expired(h, today=None):
    """horizon 是否已过。格式 YYYY-Qn 或 YYYY-MM-DD;解析不了 → False(不误报)。"""
    today = today or datetime.date.today()
    s = str(h or "")
    try:
        if "-Q" in s:
            y, q = s.split("-Q")
            end = {1: (3, 31), 2: (6, 30), 3: (9, 30), 4: (12, 31)}[int(q)]
            return today > datetime.date(int(y), end[0], end[1])
        return today > datetime.date.fromisoformat(s)
    except (ValueError, KeyError):
        return False


def s4_portfolio(snap, projects, areas, goals, per_project, th):
    """注意力份额与错配度。**错配度算在领域上**(ADR 0076:配额住领域)。

    份额 = Σ(权重),按项目的 `area` **单值归属**聚合;错配度 = |实际份额 − budget|。

    ★ **0076 前这里是多对多均分** —— 一个项目挂 N 个目标时权重均分给它们,
      而 ADR 0073 §5.2 自认那组数「没有可验证的真相……均分至少是诚实的近似」。
      归属改成单值后这个近似**整个消失** —— 份额可精确计算。
      ⚠️ 但这只解决**归属精度**;数据源精度仍看下面的 basis。

    ★ **权重的基准(basis)有两档,必须标出来。**
    实施 B5 时核实:**全仓没有 per-project token 成本源** ——
    `team/team-ops/usage/sweep.py` 采的是 skill 激活计数(`hermes_usage_scrape`)与
    网关 prometheus 指标(`gateway_scrape`),`otel_ingest` 只折叠 skill 事件。
    三者都不是 token、也都没有 project 维度。于是:

    | basis | 何时 | 含义 |
    |---|---|---|
    | `cost+cards` | 有 `cost.by_project` | α·成本 + β·卡动(设计的完全体) |
    | `cards-only` | 没有,但看板可用 | **只按卡动**估算 —— 更粗,但它是真信号 |

    `cards-only` 不降级成 unavailable,是因为"卡动"确实反映注意力,比整层黑掉有用;
    但 `basis` 与 `reason` **必须**带出去 —— 否则读的人会把它当成 token 份额,
    那就成了"把估算当测量",比没有更危险。

    ⚠️ `horizon_expired` **挂在目标上不是领域上**(领域永不结束,没有 horizon),
    且**不依赖快照** —— 只看 goals.yaml 与今天。即使本传感器整体降级,到期检查也照常输出。
    """
    active = [a for a in areas if a.get("status") == "active"]
    rows = []
    for a in active:
        rows.append({"slug": a["slug"], "budget": a.get("budget"),
                     "actual_share": None, "mismatch": None, "level": None,
                     "basis": None,
                     "horizon": None, "horizon_expired": False})
    by_slug = {r["slug"]: r for r in rows}

    # 到期检查:挂在**目标**上(领域无 horizon),与份额无关,永远可算
    expired = [finding("S4-horizon-expired", "high",
                       f"horizon {g.get('horizon')} 已过 —— 续期 / 改目标 / 标 done,三选一",
                       target_kind="goal", slug=g["slug"])
               for g in goals
               if g.get("status") == "active" and _horizon_expired(g.get("horizon"))]

    cost = (snap or {}).get("cost") or {}
    by_project = cost.get("by_project")

    cards = {p["slug"]: float((per_project.get(p["slug"]) or {}).get("running") or 0)
             + float((per_project.get(p["slug"]) or {}).get("blocked") or 0)
             for p in projects}
    have_cards = any((per_project.get(p["slug"]) or {}).get("running") is not None
                     for p in projects)

    if by_project:
        basis = "cost+cards"
        tokens = {p["slug"]: float((by_project.get(p["slug"]) or {}).get("tokens") or 0)
                  for p in projects}
        nt, nc = _norm(tokens), _norm(cards)
        w = {s: th["weight_cost"] * nt.get(s, 0) + th["weight_cards"] * nc.get(s, 0)
             for s in tokens}
        basis_note = None
    elif have_cards:
        basis = "cards-only"
        tokens = {}
        w = _norm(cards)
        basis_note = ("无 per-project 成本源(usage/sweep 采的是 skill 激活计数与网关指标,"
                      "不是 token)—— 份额仅按**卡动**估算,精度低于设计值,别当 token 份额读")
    else:
        return degraded("既无 per-project 成本源、看板也不可用 —— 份额无从计算"), rows, expired

    for r in rows:
        r["basis"] = basis

    # 归属唯一(ADR 0076):每个项目的权重整个计入它的 area —— **不再均分**。
    raw = {r["slug"]: 0.0 for r in rows}
    for p in projects:
        a = p.get("area")
        if a in by_slug:
            raw[a] += w.get(p["slug"], 0.0)

    total = sum(raw.values())
    out = list(expired)
    if total <= 0:
        return degraded(f"全部项目权重为 0(基准 {basis})—— 份额无从计算"), rows, expired

    for r in rows:
        r["actual_share"] = round(raw[r["slug"]] / total * 100, 1)
        if r["budget"] is not None:
            r["mismatch"] = round(abs(r["actual_share"] - r["budget"]), 1)
            r["level"] = ("high" if r["mismatch"] > th["mismatch_high"]
                          else "warn" if r["mismatch"] > th["mismatch_warn"] else "ok")
            if r["level"] in ("high", "warn"):
                direction = "under" if r["actual_share"] < r["budget"] else "over"
                verb = "欠投" if direction == "under" else "过投"
                out.append(finding(
                    f"S4-mismatch-{r['level']}", r["level"],
                    f"{verb}:budget {r['budget']} vs 实际 {r['actual_share']}"
                    f"(错配 {r['mismatch']}pt,基准 {basis})",
                    target_kind="area", slug=r["slug"],
                    evidence={"direction": direction, "budget": r["budget"],
                              "actual_share": r["actual_share"], "mismatch": r["mismatch"],
                              "basis": basis}))

    # 归属质量:未归属占比过高时,上面的份额本身就不可信 —— 先修归属,别拿脏数据开方
    un = (cost.get("unattributed") or {}).get("tokens")
    if un and tokens:
        ratio = float(un) / max(1.0, float(un) + sum(tokens.values()))
        if ratio > th["attribution_warn_ratio"]:
            out.append(finding("S3-attribution-poor", "warn",
                               f"{ratio:.0%} 的成本归不到任何项目 —— 份额计算不可信,"
                               f"先修归属规则",
                               evidence={"unattributed_ratio": round(ratio, 3)}))
    # ★ basis_note 必须带出去 —— cards-only 时它是唯一告诉读者"这是估算不是测量"的东西。
    return ok(out, basis_note), rows, expired
