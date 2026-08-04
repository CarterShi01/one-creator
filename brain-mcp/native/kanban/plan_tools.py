"""brain-mcp · plan tools — stage a goal/plan into the native kanban as a card graph.

THIN GLUE, not a new engine (CLAUDE.md glue-only). It composes existing parts:

  reuse  hermes_cli.kanban_decompose.decompose_task   → the ① decomposition (NOT reimplemented)
  reuse  hermes_cli.kanban_db.decompose_triage_task   → the real board card graph

What this adds:
  - **Engine-① guard (SOFT warn)** — the decomposer's aux model must reason on ①
    (LKEAP/non-Anthropic). We best-effort detect an Anthropic route and warn (the
    router config is gitignored, so we can't hard-prove it from here). Non-blocking.
  - Scopes the produced cards to THIS goal only (by child id), never the whole board.

NOTE (2026-06-15): the retired governance overlay and the
dispatcher "prepare-only" guard were REMOVED as premature for a 1.0 not yet run through
(see docs/design/system-model.md). The real gate is the human in
interactive CC + CC's native permission at execution time — uniform across all card
sources. Re-introduce a deterministic gate only when an autonomous-① executor is added.

It NEVER executes/spawns (不具体执行). It front-loads on ①; the founder executes in
② interactive CC. Front-loaded cards are tool-neutral kanban cards (不锁死).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # sibling imports

# hermes_cli lives in the agent image; OC_HERMES_SRC points at vendor for dev/selftest.
_SRC = os.environ.get("OC_HERMES_SRC")
if _SRC and _SRC not in sys.path:
    sys.path.insert(0, _SRC)


def _kb():
    import hermes_native  # ADR 0033:经反腐层取 kanban_db(唯一 import 站点)
    return hermes_native.kb()


# ── 规划者身份(ADR 0089 ③)────────────────────────────────────────────────────
#
# 可插拔规划器**早就实现了**(`prepare_goal` 的 `decompose_fn` 是注入参数),而且两个规划器
# 已经在生产并行跑。缺的一直是:落完卡分不出**哪张图是谁拆的**。单规划者时这不算事,
# 多规划者时它就是个现存缺陷 —— 拆得少到底是 planner 判断如此,还是被谁悄悄吃了,查不出来。
#
# 两个默认值对应两条已存在的路径,不是新增能力:
NATIVE_PLANNER_REF = "agent://hermes-aux"     # ① `_default_decompose` → 原生 aux LLM(便宜,人不在时)
STRUCTURAL_PLANNER_REF = "agent://cc-opus"    # ② `_structural` → 在场的强模型自己拆好的图,不调 LLM


def _load_cfg(cfg=None):
    # ADR 0033 步③:直读 $HERMES_HOME/config.yaml,不 import hermes_cli.config.load_config
    # (去一个内部符号;①-guard 是 best-effort smoke,直读 yaml 足够,与 oc-reflux-reflect 同范式)。
    if cfg is not None:
        return cfg
    import yaml
    home = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
    try:
        with open(os.path.join(home, "config.yaml"), encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:  # noqa: BLE001 — 读不到/无效 → 空,①-guard 走兜底,绝不崩
        return {}


def engine_one_status(cfg=None):
    """Best-effort check that decomposition reasons on ① (non-Anthropic).
    Returns (ok, detail). Can't be authoritative — the router upstream is invisible —
    so this only catches an obvious Anthropic main/aux route."""
    cfg = _load_cfg(cfg)
    model = cfg.get("model", {}) if isinstance(cfg, dict) else {}
    base = str(model.get("base_url", "") or "")
    aux = (cfg.get("auxiliary", {}) or {}).get("kanban_decomposer", {}) or {}
    aux_provider = str(aux.get("provider", "") or "").lower()
    aux_base = str(aux.get("base_url", "") or "")
    for label, val in (("main base_url", base), ("aux base_url", aux_base)):
        if "anthropic" in val.lower():
            return False, f"{label} points at Anthropic ({val}) — decomposition would not run on ①"
    if aux_provider in ("anthropic", "claude", "claude-code"):
        return False, f"auxiliary.kanban_decomposer.provider='{aux_provider}' is Anthropic — not ①"
    # NOTE (limitation): substring-only. A proxy/aggregator fronting Anthropic without
    # "anthropic" in its hostname (OpenRouter-style, a Claude-backed router) PASSES this
    # check. It is a cheap smoke test, NOT a guarantee — the real route is decided by the
    # router config we can't see. For a hard guarantee, pin auxiliary.kanban_decomposer.
    detail = f"main base_url={base or '(unset)'}, aux provider={aux_provider or 'auto'} (substring-only check)"
    return True, detail


def _record_planner(board, planner_ref):
    """把规划者写进这块板对应的 WorkItem(ADR 0089 ③)。返回一句**可读的结果**,不静默。

    板→活的解析靠 ADR 0087 的「一活一板」:`compile()` 把 `board_ref` 定成
    `kanban://<workitem_id>`,所以板名就是活的 id,`get_by_id` 再校一次全局唯一。
    存量 WorkItem 的 root card 仍在**项目板**上(Hermes 无跨板搬卡原语,这是永久的混合态),
    那种板名不是 `wi_` 开头 → **什么都不写**。溯源缺一条,好过把项目板上所有卡记到某一件活头上。

    **绝不阻断落卡。** 走到这里时卡已经进图了(Hermes 侧已提交),溯源是元数据:
    写不进去就如实说写不进去,不能反过来让一次成功的落卡看起来失败。
    """
    if not board or not planner_ref:
        return None
    if not str(board).startswith("wi_"):
        return {"recorded": False, "reason": "board 不是一活一板(存量项目板),无对应 WorkItem"}
    try:
        import _repo
        _repo.ensure_brain_mcp()
        import workitem_service
        service = workitem_service.WorkItemService()
        manifest = service.store.get_by_id(board)
        ref = service.contract.workitem_ref(manifest["project_ref"], manifest["id"])
        saved = service.record_planner(ref, planner_ref)
        return {"recorded": True, "workitem_ref": ref, "revision": saved.get("revision")}
    except Exception as error:  # noqa: BLE001 — 溯源写失败不得回滚已落的卡
        return {"recorded": False,
                "reason": "%s: %s" % (type(error).__name__, str(error)[:180])}


def prepare_goal(goal, *, board=None, context=None, assignee=None,
                 decompose_fn=None, planner_ref=None, cfg=None, db_path=None):
    """Stage a goal into the native kanban as a scoped card graph (no execution).

    Flow: ①-guard(warn) → create triage card → decompose (reuse) → stamp the planner →
    return the staged cards (scoped to this goal). NEVER executes/spawns; the dispatcher
    picks up ready cards and routes them (to the human-driven bridge, for hand!=none roles).

    `planner_ref` (ADR 0089): who is doing the planning. Defaults to the identity of the
    decomposer that actually runs — the caller may override to name itself precisely.
    """
    if not goal or not goal.strip():
        return {"error": "empty goal"}
    cfg = _load_cfg(cfg)
    warnings = []

    # Engine-① guard (SOFT, non-blocking): warn if decomposition would not run on ①.
    ok1, detail1 = engine_one_status(cfg)
    if not ok1:
        warnings.append(f"engine-① guard: {detail1}")

    kb = _kb()
    # 规划者身份跟着**真正跑的那个 decomposer** 走,不跟着入口走 —— 否则 stage_plan 借道
    # 本函数时会被记成原生 aux,溯源就在唯一需要它的地方说了谎。
    if decompose_fn is None:
        decompose_fn = _default_decompose
        planner_ref = planner_ref or NATIVE_PLANNER_REF

    # 3. Create the triage card. Align the board env so the REUSED decomposer (which
    #    opens its OWN connection, ignoring our board/db_path) resolves the SAME board —
    #    otherwise it 404s the triage id and silently yields zero children (critic C1).
    if board:
        os.environ["HERMES_KANBAN_BOARD"] = board
    body = goal.strip() if not context else f"{goal.strip()}\n\n背景:{context}"
    with kb.connect_closing(_p(kb, db_path), board=board) as conn:
        triage_id = kb.create_task(conn, title=_title(goal), body=body,
                                   assignee=assignee, triage=True, board=board)

    # 4. Decompose on ① (REUSE hermes decomposer; never reimplemented).
    outcome = decompose_fn(triage_id)
    if outcome is not None and getattr(outcome, "ok", True) is False:
        return {"error": f"decompose failed: {getattr(outcome, 'reason', '?')}",
                "triage_id": triage_id, "warnings": warnings}

    # Scope to EXACTLY this goal's cards — NEVER the whole board (critic C3: a board is
    # long-lived; list_tasks over all of it could block/abort unrelated running work).
    #   fanout=true  → the produced child_ids;
    #   fanout=false → the triage card itself became the single work card (critic C2);
    #   else         → nothing gateable.
    child_ids = list(getattr(outcome, "child_ids", None) or [])
    fanout = getattr(outcome, "fanout", bool(child_ids))
    if child_ids:
        target_ids = child_ids
    elif outcome is not None and not fanout:
        target_ids = [triage_id]
    else:
        target_ids = []
        warnings.append("decompose 未产出可门控的卡(无 child_ids 且非 fanout=false)")

    # Collect the staged cards (scoped to THIS goal by id).
    staged = []
    with kb.connect_closing(_p(kb, db_path), board=board) as conn:
        for tid in target_ids:
            t = kb.get_task(conn, tid)
            if not t:
                continue
            staged.append({"id": t.id, "title": t.title,
                           "status": t.status, "assignee": t.assignee})

    # 溯源:落完卡才写(拆失败的活不该留下一个"某某拆过"的假记录)。
    provenance = _record_planner(board, planner_ref) if staged else None
    if provenance and not provenance.get("recorded"):
        warnings.append("planner_ref 未落到 WorkItem:%s" % provenance.get("reason"))

    return {
        "goal": goal.strip(),
        "triage_id": triage_id,
        "fanout": fanout,
        "decompose": _outcome_summary(outcome),
        "staged": staged,
        "counts": {"staged": len(staged)},
        "planner_ref": planner_ref,
        "planner_provenance": provenance,
        "warnings": warnings,
        "note": "已落卡(未执行任何卡)。dispatcher 促 ready 卡 → hand!=none 路由到人驱动 bridge;"
                "执行时人在 CC + CC permission 是闸。",
    }


def _default_decompose(triage_id):
    """Real decomposer (① aux LLM). Only importable inside the agent container."""
    from hermes_cli import kanban_decompose as kd
    return kd.decompose_task(triage_id)


class SubtaskContractError(ValueError):
    """拆卡契约被违反(ADR 0089 ④)。`problems` 是逐条带 index 的结构化清单。"""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(
            "subtasks[%s]%s: %s" % (p["index"], p.get("field") or "", p["message"])
            for p in self.problems))


def _normalize_subtasks(subtasks):
    """CC-provided plan → kb.decompose_triage_task children shape.
    Each item: {title, body?, assignee?, depends_on?(0-based indices into this list)}.

    ⚠️ **显式报错,不静默丢弃**(ADR 0089 ④)。这里原先对非 dict、空 title、越界
    `depends_on` 一律 `continue` 掉。单规划者时那叫「宽容」;多规划者时它叫
    **不可诊断** —— 落完卡发现少了两张,分不清是 planner 本来就只拆了三张,
    还是拆了五张被这里悄悄吃掉两张。可插拔规划器把这个区别变成了必须能回答的问题。

    一次把**所有**问题收齐再抛,不是撞见第一个就返回:规划者拿一次往返就能全改完,
    否则一张十件的图要来回十次。
    """
    items = list(subtasks or [])
    n = len(items)
    children = []
    problems = []
    for i, st in enumerate(items):
        if not isinstance(st, dict):
            problems.append({"index": i, "field": "",
                             "message": "必须是 object(含 title),实得 %s" % type(st).__name__})
            continue
        title = str(st.get("title", "")).strip()
        if not title:
            problems.append({"index": i, "field": ".title",
                             "message": "不能为空 —— 卡必须有标题"})
            continue
        raw_deps = st.get("depends_on", st.get("parents"))
        if raw_deps is None:
            raw_deps = []
        if not isinstance(raw_deps, (list, tuple)):
            problems.append({"index": i, "field": ".depends_on",
                             "message": "必须是数组(本列表内的 0-based 下标),实得 %s"
                                        % type(raw_deps).__name__})
            continue
        parents = []
        for j, dep in enumerate(raw_deps):
            field = ".depends_on[%d]" % j
            if isinstance(dep, bool) or not isinstance(dep, int):
                problems.append({"index": i, "field": field,
                                 "message": "必须是整数下标,实得 %r" % (dep,)})
            elif not 0 <= dep < n:
                problems.append({"index": i, "field": field,
                                 "message": "下标 %d 越界(本次共 %d 项,合法范围 0..%d)"
                                            % (dep, n, n - 1)})
            elif dep == i:
                problems.append({"index": i, "field": field,
                                 "message": "不能依赖自己(会造出一条自环边)"})
            else:
                parents.append(dep)
        children.append({"title": title[:200],
                         "body": str(st.get("body", "") or "").strip(),
                         "assignee": st.get("assignee"),
                         "parents": parents})
    if problems:
        raise SubtaskContractError(problems)
    return children


def stage_plan(subtasks, *, goal=None, board=None, root_assignee=None,
               planner_ref=None, cfg=None, db_path=None):
    """在场入口(ADR 0006):CC(Opus,走 Max ②)已自己把目标拆好 → 结构化落卡(**不调①**)。

    Same as prepare_goal (scope + no-execute) — only the ① decompose step is replaced
    by CC's own plan. `subtasks`: list of {title, body?, assignee?, depends_on?(0-based)}.
    This is the entrance that lets the strong model plan while you're in the loop; the
    cheap-① entrance is prepare_goal (for when you're away). Both converge here.

    `planner_ref` (ADR 0089): the caller names itself. Defaults to `agent://cc-opus`,
    which is only a **default** — with planning open to any hand (`team_commit` is in
    `HAND_SURFACE`), whoever actually planned should say so rather than inherit this.
    """
    try:
        children = _normalize_subtasks(subtasks)
    except SubtaskContractError as error:
        # 显式回错,**不落任何卡**(ADR 0089 ④)。整批拒绝而不是「能落几张是几张」:
        # 半张图比没有图更难收拾 —— 依赖下标是相对本列表的,丢掉一项会让后面所有边错位。
        return {"error": "invalid subtasks: %s" % error,
                "invalid_subtasks": error.problems,
                "expected": "[{title, body?, assignee?, depends_on?(本列表内 0-based 下标)}]"}
    if not children:
        return {"error": "empty/invalid subtasks (need [{title, body?, assignee?, depends_on?}])"}
    kb = _kb()

    # Profile-landing parity with native ① decompose: validate each assignee against the
    # SAME valid-set native uses (installed profiles via kd._build_roster) and rewrite an
    # invalid/missing one to the SAME default_assignee. Without this, a typo'd or
    # not-yet-installed role from CC-Opus lands a card the dispatcher can't spawn
    # (profile_exists=False → skipped_nonspawnable → stranded). Best-effort: if the native
    # helpers are unavailable (offline), stage as-is. Same logic as kanban_decompose.
    reassigned = []   # 被改写的 assignee(供响应明告用户,不静默)
    try:
        from hermes_cli import kanban_decompose as _kd
        _, _valid = _kd._build_roster()
        _default = _kd._resolve_default_assignee(_load_cfg(cfg))
        for c in children:
            orig = (c.get("assignee") or "").strip()
            new = _kd._normalize_assignee_choice(orig, default_assignee=_default, valid_names=_valid)
            c["assignee"] = new
            if orig and orig != new:
                reassigned.append({"title": (c.get("title") or "")[:60], "from": orig, "to": new})
    except Exception:  # noqa: BLE001 — validation is best-effort; never block staging
        pass

    def _structural(triage_id):  # no LLM — just stage CC's plan into the real graph
        with kb.connect_closing(_p(kb, db_path), board=board) as conn:
            ids = kb.decompose_triage_task(
                conn, triage_id,
                root_assignee=root_assignee or children[0].get("assignee") or "cto",
                children=children, auto_promote=True)

        class _O:
            ok = ids is not None
            reason = "structural (CC-provided plan, no ①)"
            fanout = True
            child_ids = ids or []
        return _O()

    res = prepare_goal(goal or children[0]["title"], board=board, decompose_fn=_structural,
                       planner_ref=planner_ref or STRUCTURAL_PLANNER_REF,
                       cfg=cfg, db_path=db_path)
    if reassigned and isinstance(res, dict):
        res["reassigned"] = reassigned
        res.setdefault("warnings", []).append(
            "下列 assignee 不是真 profile,已改派到 default_assignee(否则卡会被 dispatcher 判 nonspawnable 搁死):"
            + "; ".join(f"{r['from']}→{r['to']}" for r in reassigned))
    return res


def _outcome_summary(outcome):
    if outcome is None:
        return None
    return {
        "ok": getattr(outcome, "ok", None),
        "reason": getattr(outcome, "reason", None),
        "fanout": getattr(outcome, "fanout", None),
        "children": len(getattr(outcome, "child_ids", None) or []),
    }


def _p(kb, db_path):
    return kb.Path(db_path) if db_path else None


def _title(goal):
    t = goal.strip().splitlines()[0]
    return t[:200]
