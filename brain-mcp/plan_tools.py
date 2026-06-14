"""brain-mcp · plan tools — ADR-0002 "prepare-only" leverage glue (#1).

THIN GLUE, not a new engine (CLAUDE.md glue-only). It composes existing parts and
adds ONLY the safety envelope hermes's raw `kanban decompose` lacks:

  reuse  hermes_cli.kanban_decompose.decompose_task  → the ① decomposition (NOT reimplemented)
  reuse  hermes_cli.kanban_db                          → the real board + STICKY block
  reuse  team_tools.governance_check (slice 4)         → the canonical 7 HITL hard gates

What this adds (its whole reason to exist — verified necessary, see the critic notes
in plan.py / docs):
  1. **Dispatcher guard (HARD)** — refuse while `kanban.dispatch_in_gateway: true`.
     Under a live 60s dispatcher, staging cards == auto-spawning them, and you cannot
     reliably gate after the fact (race; `todo` cards aren't blockable; `block_task`
     only acts on ready/running). So "prepare-only" is only TRUE with auto-spawn off.
     This makes the invariant asserted, not hoped. (ADR 0002: no unattended fleet.)
  2. **Engine-① guard (SOFT warn)** — the decomposer's aux model must reason on ①
     (LKEAP/non-Anthropic). We best-effort detect an Anthropic route and warn (the
     router config is gitignored, so we can't hard-prove it from here).
  3. **HITL gate overlay** — gate-tripping cards get the REAL sticky `block_task`
     (emits the "blocked" event `recompute_ready` respects), so they wait for the
     founder's YES instead of being auto-promoted/spawned.
     ⚠ LIMITATION: the gate match is team_tools.governance_check = KEYWORD/regex
     heuristic. A dangerous card phrased without a listed keyword ("decommission the
     cluster", "纳管下线") is NOT caught → it lands in `staged` and would execute. This
     overlay is DEFENSE-IN-DEPTH (a cheap pre-filter), NOT exhaustive enforcement. The
     authoritative gates live elsewhere and are what you actually rely on: the 7 hard
     gates injected into each role's SOUL, CC's native permission layer, and the
     `kanban_block`/`report(gate)` escalation path (ADR 0016 retired governance_check
     from the MCP hand surface for exactly this reason — it is kept here only as an
     internal best-effort pre-filter, never as the line of defense).

The cards produced are scoped to THIS goal only (by child id), never the whole board.

It NEVER executes/spawns (不具体执行). It front-loads on ①; the founder executes in
② interactive CC. Front-loaded cards are tool-neutral kanban cards (不锁死).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # sibling imports
import team_tools as TEAM  # noqa: E402  (slice-4 governance: the 7 hard gates)

# hermes_cli lives in the agent image; OC_HERMES_SRC points at vendor for dev/selftest.
_SRC = os.environ.get("OC_HERMES_SRC")
if _SRC and _SRC not in sys.path:
    sys.path.insert(0, _SRC)


def _kb():
    from hermes_cli import kanban_db as kb
    return kb


def _load_cfg(cfg=None):
    if cfg is not None:
        return cfg
    try:
        from hermes_cli.config import load_config
        return load_config() or {}
    except Exception:
        return {}


def dispatcher_live(cfg=None):
    """True if the in-gateway auto-spawn dispatcher is on (code default is True)."""
    cfg = _load_cfg(cfg)
    k = cfg.get("kanban", {}) if isinstance(cfg, dict) else {}
    return bool(k.get("dispatch_in_gateway", True))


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


def _classify(kb, conn, t):
    """HITL overlay for ONE card. Returns ('staged'|'gated'|'pending_gated', dict).
      - no gate           → staged.
      - gate + ready/running → REAL sticky block_task (enforced)        → gated.
      - gate + todo/other → can't block_task (it only acts on ready/running) → leave a
        visible comment so the signal isn't lost when it later promotes → pending_gated.
    """
    gc = TEAM.governance_check(f"{t.title}\n{getattr(t, 'body', '') or ''}")
    brief = {"id": t.id, "title": t.title, "status": t.status, "assignee": t.assignee}
    if not gc.get("blocked"):  # no hard gate tripped (or empty) → safe to stage
        return "staged", brief
    keys = [g["gate"] for g in gc.get("gates", [])]
    brief["gates"] = keys
    if t.status in ("ready", "running"):
        reason = f"HITL 硬门: {', '.join(keys)} — 需创始人 YES 才可执行(prepare 自动 sticky-block)"
        blocked = bool(kb.block_task(conn, t.id, reason=reason))
        brief["blocked"] = blocked
        # block_task returns False on a race (card left ready/running between our
        # snapshot and the write). Don't mislabel an unblocked card as handled (M1).
        return ("gated" if blocked else "gate_failed"), brief
    # todo / not-yet-ready: block_task can't act; flag with a comment for promote-time.
    kb.add_comment(conn, t.id, "plan",
                   f"⚠ 预判撞 HITL 硬门: {', '.join(keys)} — promote 到 ready 时需创始人 YES "
                   f"(prepare 阶段 todo 卡无法 sticky-block,故此评论留痕)")
    brief["blocked"] = False
    return "pending_gated", brief


def prepare_goal(goal, *, board=None, context=None, assignee=None,
                 decompose_fn=None, cfg=None, db_path=None,
                 allow_live_dispatcher=False):
    """Prepare a goal into a reviewed board WITHOUT executing anything (ADR 0002).

    Flow: dispatcher-guard → ①-guard(warn) → create triage card → decompose on ①
    (reuse) → HITL gate overlay (sticky block on gate-tripping cards) → summary.
    Returns a dict; on guard refusal returns {"refused": True, ...} and does NOTHING.
    """
    if not goal or not goal.strip():
        return {"error": "empty goal"}
    cfg = _load_cfg(cfg)
    warnings = []

    # 1. Dispatcher guard (HARD): staging under a live dispatcher == auto-spawn.
    if dispatcher_live(cfg) and not allow_live_dispatcher:
        return {
            "refused": True,
            "reason": "kanban.dispatch_in_gateway=true:在 60s 自动派发 dispatcher 下,"
                      "铺卡=自动 spawn,且事后无法可靠拦门 → 'prepare-only' 不成立。",
            "decision": "把 kanban.dispatch_in_gateway 设为 false(退役自动 spawn,"
                        "= ADR 0002 的人在环模型;这是创始人 config/stack-change 硬门),"
                        "或显式 allow_live_dispatcher=True 承担风险。",
        }

    # 2. Engine-① guard (SOFT): warn if decomposition would not run on ①.
    ok1, detail1 = engine_one_status(cfg)
    if not ok1:
        warnings.append(f"engine-① guard: {detail1}")

    kb = _kb()
    decompose_fn = decompose_fn or _default_decompose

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

    # 5. HITL gate overlay — ONLY this goal's cards (scoped by id).
    buckets = {"staged": [], "gated": [], "pending_gated": [], "gate_failed": []}
    with kb.connect_closing(_p(kb, db_path), board=board) as conn:
        for tid in target_ids:
            t = kb.get_task(conn, tid)
            if not t:
                continue
            kind, brief = _classify(kb, conn, t)
            buckets[kind].append(brief)

    return {
        "goal": goal.strip(),
        "triage_id": triage_id,
        "fanout": fanout,
        "decompose": _outcome_summary(outcome),
        "staged": buckets["staged"],
        "gated": buckets["gated"],
        "pending_gated": buckets["pending_gated"],
        "gate_failed": buckets["gate_failed"],
        "counts": {k: len(v) for k, v in buckets.items()},
        "warnings": warnings,
        "note": "prepare-only:未执行任何卡。撞门 ready 卡已 sticky-block 等你 YES;"
                "依赖未就绪/单卡(todo)撞门→pending_gated 评论留痕,promote 时需你 YES;"
                "block 失败(竞态)→gate_failed 需复查;其余 staged 在交互式 CC(②)拉卡执行。",
    }


def _default_decompose(triage_id):
    """Real decomposer (① aux LLM). Only importable inside the agent container."""
    from hermes_cli import kanban_decompose as kd
    return kd.decompose_task(triage_id)


def _normalize_subtasks(subtasks):
    """CC-provided plan → kb.decompose_triage_task children shape.
    Each item: {title, body?, assignee?, depends_on?(0-based indices into this list)}."""
    n = len(subtasks or [])
    children = []
    for i, st in enumerate(subtasks or []):
        if not isinstance(st, dict):
            continue
        title = str(st.get("title", "")).strip()
        if not title:
            continue
        deps = st.get("depends_on", st.get("parents")) or []
        parents = [p for p in deps if isinstance(p, int) and 0 <= p < n and p != i]
        children.append({"title": title[:200],
                         "body": str(st.get("body", "") or "").strip(),
                         "assignee": st.get("assignee"),
                         "parents": parents})
    return children


def stage_plan(subtasks, *, goal=None, board=None, root_assignee=None,
               cfg=None, db_path=None, allow_live_dispatcher=False):
    """在场入口(ADR 0006):CC(Opus,走 Max ②)已自己把目标拆好 → 结构化落卡(**不调①**)。

    Same safety envelope as prepare_goal (dispatcher guard + sticky HITL gate + scope +
    prepare-only/no-execute) — only the ① decompose step is replaced by CC's own plan.
    `subtasks`: list of {title, body?, assignee?, depends_on?(0-based indices)}.
    This is the entrance that lets the strong model plan while you're in the loop; the
    cheap-① entrance is prepare_goal (for when you're away). Both converge here.
    """
    children = _normalize_subtasks(subtasks)
    if not children:
        return {"error": "empty/invalid subtasks (need [{title, body?, assignee?, depends_on?}])"}
    kb = _kb()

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

    return prepare_goal(goal or children[0]["title"], board=board, decompose_fn=_structural,
                        cfg=cfg, db_path=db_path, allow_live_dispatcher=allow_live_dispatcher)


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
