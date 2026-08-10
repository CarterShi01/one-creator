"""brain-mcp · plan tools — stage a goal/plan into the native kanban as a card graph.

THIN GLUE, not a new engine (CLAUDE.md glue-only). It composes existing parts:

  reuse  hermes_cli.kanban_db.decompose_triage_task   → the real board card graph

What this adds:
  - Scopes the produced cards to THIS goal only (by child id), never the whole board.
  - assignee profile-landing,判据源是 **OC 自己的 roster** —— 经 `register_roster_port`
    注入的端口拿(不 import team:结构不变量 2「跨域只经 ref」),见 `_apply_profile_landing`。

★ 2026-08-11(S2 拆卡脱钩):
  · **aux-LLM 拆卡路径已废** —— 终态只保留「手读 team://surface 自己规划 → team_commit 落地」
    (`do.md:42-47`);OC 只做校验 + 写图,手是主语。`_default_decompose` 现在直接抛。
  · **Engine-① guard 已删** —— 它守的是 aux model 必须跑在①(ADR 0002)。没有 aux model 了,
    留着只会报假警。成本纪律的变更由创始人显式接受。
  · **不再 import `hermes_cli.kanban_decompose`** —— 那三个下划线私有函数是条独立接缝,
    Hermes 一降级就崩,且整段裹在 `except: pass` 里(校验静默不发生)。已切到 roster 端口。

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
    import execution_adapter
    return execution_adapter.kb


# ── 规划者身份(ADR 0089 ③)────────────────────────────────────────────────────
#
# 可插拔规划器**早就实现了**(`prepare_goal` 的 `decompose_fn` 是注入参数),而且两个规划器
# 已经在生产并行跑。缺的一直是:落完卡分不出**哪张图是谁拆的**。单规划者时这不算事,
# 多规划者时它就是个现存缺陷 —— 拆得少到底是 planner 判断如此,还是被谁悄悄吃了,查不出来。
#
# 两个默认值对应两条已存在的路径,不是新增能力:
NATIVE_PLANNER_REF = "agent://hermes-aux"     # ⛔ 已废(2026-08-11):原生 aux LLM 那条老路的身份,留作历史 ref
STRUCTURAL_PLANNER_REF = "agent://cc-opus"    # ② `_structural` → 在场的强模型自己拆好的图,不调 LLM
_WORKITEM_SERVICE_FACTORY = None
# assignee 判据源 —— **端口,不是 import**。
#
# ★ 2026-08-11:S2 把判据源换成 OC 自己的 roster 时,这里直接 `import team_tools`,
#   撞了结构不变量 2「域之间不互相 import,跨域只经 ref」
#   (`selftest_architecture`;那条闸的 `KNOWN_VIOLATIONS` 明确要求恒为空 ——
#   四条结构不变量是防线,不是债务账本)。
#
#   判据源换对了,接法错了:**execution 需要的不是 team 这个模块,是"合法角色名闭集"
#   这一件事**。写成端口,execution 就不必知道它从 roster 来、还是从别处来 ——
#   与 workitem 的 `configure_ports`、project_scope 的 `register_board_ports` 同一形状。
_ROSTER_ROLE_NAMES = None


def register_workitem_service_factory(fn):
    global _WORKITEM_SERVICE_FACTORY
    _WORKITEM_SERVICE_FACTORY = fn


def register_roster_port(role_names):
    """注入「合法角色名闭集」的来源(组装层在 `app/wiring.py` 里接 team)。"""
    global _ROSTER_ROLE_NAMES
    _ROSTER_ROLE_NAMES = role_names


def _load_cfg(cfg=None):
    # ADR 0033 步③:直读 $HERMES_HOME/config.yaml,不 import hermes_cli.config.load_config
    # (去一个内部符号;直读 yaml 足够,与 oc-reflux-reflect 同范式)。今天唯一的读者是 `_default_assignee`。
    if cfg is not None:
        return cfg
    import yaml
    home = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
    try:
        with open(os.path.join(home, "config.yaml"), encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:  # noqa: BLE001 — 读不到/无效 → 空,调用方走兜底,绝不崩
        return {}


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
        if _WORKITEM_SERVICE_FACTORY is None:
            return {"recorded": False, "reason": "WorkItemService factory 未注入"}
        service = _WORKITEM_SERVICE_FACTORY()
        manifest = service.store.get_by_id(board)
        ref = service.contract.workitem_ref(manifest["project_ref"], manifest["id"])
        # ★ 2026-08-11(ADR 0103 · G8):`workitem_service.record_planner` 已删,
        #   继任者 `workitem.manager.record_planner`(@write · exposure=internal)。
        #   **不在这里接端口** —— 那是组装层的活(不变量 2c);本函数外面那层
        #   `except Exception` 照旧兜住:溯源写不进去只是如实说写不进去,
        #   绝不反过来让一次已经成功的落卡看起来失败。
        import citizen_reflect as reflect                      # noqa: PLC0415
        from workitem.manager import WorkItemManager            # noqa: PLC0415
        saved = reflect.call_write(WorkItemManager, "record_planner",
                                   {"workitem_ref": ref, "planner_ref": planner_ref})
        return {"recorded": True, "workitem_ref": ref,
                "revision": (saved.get("entry") or {}).get("revision")}
    except Exception as error:  # noqa: BLE001 — 溯源写失败不得回滚已落的卡
        return {"recorded": False,
                "reason": "%s: %s" % (type(error).__name__, str(error)[:180])}


def prepare_goal(goal, *, board=None, context=None, assignee=None,
                 decompose_fn=None, planner_ref=None, cfg=None, db_path=None):
    """Stage a goal into the native kanban as a scoped card graph (no execution).

    Flow: create triage card → decompose(注入的 decompose_fn) → stamp the planner →
    return the staged cards (scoped to this goal). NEVER executes/spawns; the dispatcher
    picks up ready cards and routes them (to the human-driven bridge, for hand!=none roles).

    `planner_ref` (ADR 0089): who is doing the planning. Defaults to the identity of the
    decomposer that actually runs — the caller may override to name itself precisely.
    """
    if not goal or not goal.strip():
        return {"error": "empty goal"}
    cfg = _load_cfg(cfg)
    warnings = []

    # ⛔ Engine-① guard 已于 2026-08-11 随 aux-LLM 拆卡路径一并删除。
    #    它守的是"拆卡的 aux model 必须跑在①(便宜引擎)上"(ADR 0002)。终态里拆卡由
    #    **在场的手**自己做(`do.md:42-47`),没有 aux model 可守 —— 留着它只会对每次
    #    拆卡报一次假警。成本纪律的变更已由创始人显式接受(拆卡搬到强模型上)。
    # 规划者身份跟着**真正跑的那个 decomposer** 走,不跟着入口走 —— 否则 stage_plan 借道
    # 本函数时会被记成原生 aux,溯源就在唯一需要它的地方说了谎。
    #
    # ⚠️ 这道守卫必须在 `_kb()` **之前** —— `_kb()` 会 import `hermes_cli`,裸 host 上直接
    #    ModuleNotFoundError,调用方看到的就成了"Hermes 没装",而真实原因是"没传 decompose_fn"。
    #    参数校验永远排在副作用前面。
    if decompose_fn is None:
        # 老路(OC 调 aux LLM 去拆)已废。**不静默回落** —— 静默回落等于把拆卡偷偷送回 Hermes,
        # 而那正是本次要脱钩的东西。让误调在入口就看得见。
        return {"error": "decompose_fn 未提供:aux-LLM 拆卡路径已废弃(2026-08-11)。"
                         "走 `/do` → team_commit(手自己拆好图交进来),或显式注入 decompose_fn。"}

    kb = _kb()

    # 3. Create the triage card. Align the board env so the REUSED decomposer (which
    #    opens its OWN connection, ignoring our board/db_path) resolves the SAME board —
    #    otherwise it 404s the triage id and silently yields zero children (critic C1).
    if board:
        os.environ["HERMES_KANBAN_BOARD"] = board
    body = goal.strip() if not context else f"{goal.strip()}\n\n背景:{context}"
    with kb.connect_closing(_p(kb, db_path), board=board) as conn:
        triage_id = kb.create_task(conn, title=_title(goal), body=body,
                                   assignee=assignee, triage=True, board=board)

    # 4. Decompose —— 由注入的规划者做(终态:在场的手自己拆好图交进来)。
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
    """⛔ **已废弃(2026-08-11)。** 原生 aux LLM 拆卡 —— 那条「OC 调一个 LLM 去拆」的老路。

    终态只保留一条:**手读 `team://surface/{project}` 自己规划,`team_commit` 落地**
    (`do.md:42-47`),OC 只做校验 + 写图。手是主语,不是 OC 调 planner。

    留这个函数只为让**误调**看得见:它现在直接抛,不会静默把拆卡打回 Hermes。
    真要恢复廉价引擎路线,把 `decompose_fn` 显式注入即可 —— 那才是 ADR 0089 的可插拔本意。
    """
    raise RuntimeError(
        "aux-LLM 拆卡路径已于 2026-08-11 废弃(创始人裁决:手的平级 task 规划)。"
        "请显式传 decompose_fn,或走 `/do` → team_commit(手自己拆好图交进来)。")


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
    _reject_cycles(children)
    return children


def _topo_order(children):
    """返回**原始下标**的拓扑序(父先于子)。前置:`_reject_cycles` 已过。

    追加路径需要它:`kb.create_task(parents=…)` 在**建卡时**就要父卡 id,
    所以必须先建父后建子。`decompose_triage_task` 不需要,因为它整批原子建图。
    """
    n = len(children)
    pending = {i: set(children[i]["parents"]) for i in range(n)}
    order, done = [], set()
    while len(order) < n:
        ready = [i for i in range(n) if i not in done and not (pending[i] - done)]
        if not ready:                      # 不该发生 —— _reject_cycles 已经拦过
            raise SubtaskContractError([{"index": -1, "field": "",
                                         "message": "依赖图无法拓扑排序(有环?)"}])
        for i in sorted(ready):
            order.append(i)
            done.add(i)
    return order


def _reject_cycles(children):
    """`depends_on` 里有环 → 显式报错(ADR 0089 ④ 的同一条纪律)。

    `_normalize_subtasks` 只拦得住**自环**(`depends_on` 指向自己)。A→B→A 这种两步环
    它看不见,而一个有环的"DAG"落到板上就是一组**永远不会 ready** 的卡 ——
    没有任何报错,只是静静地不动。这正是"静默失败"的另一种形态。
    """
    n = len(children)
    color = [0] * n                        # 0=未访问 1=在栈上 2=完成

    def visit(node, stack):
        color[node] = 1
        stack.append(node)
        for parent in children[node]["parents"]:
            if color[parent] == 1:
                loop = stack[stack.index(parent):] + [parent]
                raise SubtaskContractError([{
                    "index": node, "field": ".depends_on",
                    "message": "依赖成环:%s —— 环里的卡永远不会 ready(不会报错,只是不动)"
                               % " → ".join(str(x) for x in loop)}])
            if color[parent] == 0:
                visit(parent, stack)
        stack.pop()
        color[node] = 2

    for i in range(n):
        if color[i] == 0:
            visit(i, [])


def _default_assignee(cfg=None):
    """默认 assignee —— 只从实例 `config.yaml` 读,**不硬编码角色名**。

    ADR 0038 ⑦ 已把 `cto` 的"唯一编排器"硬编码从 roster 拆掉;在这里写死任何角色名
    等于把它从后门装回来。读不到就返回 None,由调用方决定怎么办(见 `_apply_profile_landing`)。
    """
    cfg = _load_cfg(cfg)
    v = cfg.get("default_assignee") if isinstance(cfg, dict) else None
    return str(v).strip() or None if v else None


def _apply_profile_landing(children, cfg=None):
    """把 assignee 校验/改写到真 profile —— 判据源换成 **OC 自己的 roster**。

    不做的话,CC 拼错或还没安装的角色会落成一张 dispatcher 判 `profile_exists=False`
    → `skipped_nonspawnable` 的**僵尸卡**:它在板上、永远不会被执行、也不报错。

    ## 2026-08-11:从 Hermes 私有 API 切到 OC 自己的 roster(经端口)

    此前这里 `from hermes_cli import kanban_decompose as _kd`,调它的**三个下划线私有函数**
    (`_build_roster` / `_resolve_default_assignee` / `_normalize_assignee_choice`)。两个问题:

    1. **Hermes 一降级就崩** —— 而这处不在 `kanban_tools` 那 41 个函数里,是条独立接缝,
       盘点时漏掉过。
    2. **整段裹在 `except Exception: pass` 里** —— Hermes 不可导入(离线/降级/裸 host)时
       校验**完全不发生且完全静默**,僵尸卡照落。号称的 best-effort 实际是 best-silence。

    现在判据源是 `register_roster_port()` 注入的闭集(实现是 `team_tools.roster_role_names`,
    读 OC 自己的 `team/core/roster.yaml`)。execution 不认识 team,只认识
    「合法角色名闭集」这一件事 —— 换个来源不用改这里,
    不依赖 Hermes,所以**总是会跑**。这也让"拆卡靠对 team 的运用"名副其实:
    用的是 OC 的 team,不是借 Hermes 的 roster。

    ## 无默认值时不静默

    `default_assignee` 只从实例 config 读(见 `_default_assignee`)。取不到时**不猜**:
    原样保留 assignee 并记一条 `unresolved`,由 `_reassign_note` 明告用户。
    宁可让人看见"这张卡的 assignee 可能落不了地",也不要它悄悄变成僵尸卡。

    返回 `(reassigned, unresolved)` 两张清单(供响应明告用户,不静默)。
    """
    reassigned, unresolved = [], []
    if _ROSTER_ROLE_NAMES is None:
        return reassigned, [{"title": "*", "assignee": "*",
                             "reason": "roster 端口未注入,本次未做 assignee 校验"}]
    try:
        valid = {n for n in (_ROSTER_ROLE_NAMES() or []) if n}
    except Exception as exc:  # noqa: BLE001 — roster 读不到 = 判据源缺失,记下来但不阻断落卡
        return reassigned, [{"title": "*", "assignee": "*",
                             "reason": "roster 不可读(%s),本次未做 assignee 校验" % type(exc).__name__}]
    if not valid:
        return reassigned, [{"title": "*", "assignee": "*", "reason": "roster 为空,本次未做 assignee 校验"}]

    default = _default_assignee(cfg)
    for c in children:
        orig = (c.get("assignee") or "").strip()
        if orig and orig in valid:
            continue
        title = (c.get("title") or "")[:60]
        if default and default in valid:
            c["assignee"] = default
            if orig:
                reassigned.append({"title": title, "from": orig, "to": default})
        else:
            unresolved.append({
                "title": title, "assignee": orig or "(空)",
                "reason": "不在 roster 里" if orig else "未指定",
            })
    return reassigned, unresolved


def _reassign_note(res, landing):
    """把 `_apply_profile_landing` 的两张清单挂进响应。`landing` = (reassigned, unresolved)。"""
    reassigned, unresolved = landing if isinstance(landing, tuple) else (landing, [])
    if not isinstance(res, dict):
        return res
    if reassigned:
        res["reassigned"] = reassigned
        res.setdefault("warnings", []).append(
            "下列 assignee 不在 roster 里,已改派到 default_assignee(否则卡会被 dispatcher 判 nonspawnable 搁死):"
            + "; ".join(f"{r['from']}→{r['to']}" for r in reassigned))
    if unresolved:
        # 没有 default_assignee 可回落时**不猜**:明告,别让它悄悄变成僵尸卡(见 `_apply_profile_landing`)。
        res["unresolved_assignee"] = unresolved
        res.setdefault("warnings", []).append(
            "下列卡的 assignee 落不了地且**无 default_assignee 可回落**,它们可能被 dispatcher 判 "
            "nonspawnable 搁死 —— 请指定真 profile,或在实例 config.yaml 里配 default_assignee:"
            + "; ".join(f"{r['title']}({r['assignee']}:{r['reason']})" for r in unresolved))
    return res


# root 卡处于这些状态时可以**追加**子卡。
# `triage` 不在里面 —— 那是第一次拆,走 `decompose_triage_task`(它硬性要求 triage)。
APPENDABLE_ROOT = frozenset({"todo", "ready", "running", "blocked"})
TERMINAL_ROOT = frozenset({"done", "archived", "canceled"})


def extend_plan(subtasks, *, board, root_id, planner_ref=None, cfg=None, db_path=None):
    """给**已经拆过**的一件活追加子卡(使用分层 W1)。

    ## 它修的是一个静默失败

    第一次 `plan` 之后 root 卡从 `triage → todo`,而 `kanban_decompose.decompose_task`
    **硬性检查 `task.status != "triage"` 即拒绝**。所以"对已有 WorkItem 再 plan"
    如果还走那条路,会**一张卡都落不上去而且不报错** —— 用户以为加上了。

    追加路径因此不调 `decompose_triage_task`,直接建子卡 + 连边到 root。

    ## 三条边界

    ① **不把 root 状态改回 `triage` 来"复用"分诊路径** —— 那会让 dispatcher
       重新分诊整张图,已经在跑的卡被重新编排。
    ② **assignee 校验复用同一套**(`_apply_profile_landing`),否则追加的卡会落成
       dispatcher 判 `nonspawnable` 的僵尸卡 —— 与首次拆卡同一个坑。
    ③ **终态明确报错**,不静默无操作:给一件已经 done/archived 的活追加卡,
       几乎一定是用户搞错了对象。
    """
    try:
        children = _normalize_subtasks(subtasks)
    except SubtaskContractError as error:
        return {"error": "invalid subtasks: %s" % error,
                "invalid_subtasks": error.problems,
                "expected": "[{title, body?, assignee?, depends_on?(本列表内 0-based 下标)}]"}
    if not children:
        return {"error": "empty/invalid subtasks (need [{title, body?, assignee?, depends_on?}])"}

    landing = _apply_profile_landing(children, cfg)
    kb = _kb()
    staged = []
    with kb.connect_closing(_p(kb, db_path), board=board) as conn:
        root = kb.get_task(conn, root_id)
        if not root:
            return {"error": "root card not found: %s" % root_id, "board": board}
        status = str(getattr(root, "status", "") or "")
        if status in TERMINAL_ROOT:
            return {"error": "这件活的 root 卡已是终态(%s),不能再追加子卡 —— "
                             "要继续做请另起一件 WorkItem。" % status,
                    "root_id": root_id, "root_status": status}
        if status == "triage":
            return {"error": "root 卡仍是 triage(还没拆过第一次)—— 走首次拆卡路径,"
                             "不要用追加。", "root_id": root_id, "root_status": status}
        if status not in APPENDABLE_ROOT:
            return {"error": "root 卡状态 %s 不支持追加" % status,
                    "root_id": root_id, "root_status": status}

        by_index = {}
        for i in _topo_order(children):
            child = children[i]
            # 只连**兄弟依赖**。没有兄弟依赖 = 这张卡现在就能开工 → 空 parents。
            # ⚠️ 这里**绝不能**回退成 `or [root_id]`:`parents` 的原生语义是
            #    "本卡依赖这些卡"(`create_task`:无 parents 才 ready),写成 root
            #    就是让新卡**倒过来等 root**,而 root 又在等它的老子卡 ——
            #    新卡永远卡在 todo,且 root 根本不等它。实测过:追加的卡一张都不会动。
            parents = [by_index[p] for p in child["parents"]]
            new_id = kb.create_task(conn, title=child["title"], body=child["body"],
                                    assignee=child["assignee"], parents=parents, board=board)
            by_index[i] = new_id
        # root 反过来**依赖**每一张新卡 —— 与原生 `decompose_triage_task` 逐字同法
        # (kanban_db.py:4487「link the ROOT task as a child of every leaf child」,
        # 它也不算叶子、直接连全部,理由是无环且更简单)。不连这一步的话,
        # root 会在新卡还没干完时就 ready,orchestrator 提前判完成 = 整体验收失真。
        for new_id in by_index.values():
            kb.link_tasks(conn, new_id, root_id)
        # 依赖判 ready/todo 交给原生重算 —— 我们**不自己写 status**(同 unblock 那条纪律)。
        kb.recompute_ready(conn)
        root_after = kb.get_task(conn, root_id)
        root_status_after = str(getattr(root_after, "status", "") or "")
        for i in range(len(children)):
            t = kb.get_task(conn, by_index[i])
            if t:
                staged.append({"id": t.id, "title": t.title,
                               "status": t.status, "assignee": t.assignee})

    res = {
        "mode": "extend",
        "root_id": root_id,
        "board": board,
        "staged": staged,
        "counts": {"staged": len(staged)},
        "planner_ref": planner_ref or STRUCTURAL_PLANNER_REF,
        "planner_provenance": _record_planner(board, planner_ref or STRUCTURAL_PLANNER_REF),
        "warnings": [],
        "root_status": root_status_after,
        "note": "已在既有执行图上**追加**子卡(未执行任何卡),并把 root 连成它们的下游 —— "
                "这件活要等新卡也干完才谈整体验收。",
    }
    if status == "running":
        # root 已经在跑 = orchestrator 正在判完成。`link_tasks` 只把 ready 降回 todo,
        # **降不动 running**(降它等于腰斩一个活着的 run)。所以这一种情况下,
        # 新卡确实挂上去了,但那个 run 可能在它们干完之前就把 root 判 done。
        res["warnings"].append(
            "root 卡当时是 running(orchestrator 正在判这件活完没完)。新卡已挂上,"
            "但那次运行可能在它们完成之前就把 root 判 done —— 若已发生,"
            "去看板上把 root 重新打开(kanban_unblock / 重新分诊)再验收。")
    return _reassign_note(res, landing)


def plan_for_root(subtasks, *, board, root_id, root_assignee=None, planner_ref=None,
                  cfg=None, db_path=None):
    """**声明式** plan:让这件活的执行图存在(使用分层 W1 + W2)。

    `kubectl apply` 的 create-or-extend 语义 —— 调用方不需要知道这次是"建"还是"追加":

        root 卡是 triage(还没拆过)   → 走原生 `decompose_triage_task`(整批原子建图)
        root 卡已拆过、还没终态        → 走 `extend_plan` 追加
        root 卡终态(done/archived)   → **明确报错**(不是静默无操作)

    这层路由必须在这里而不是在提示词里:第一次拆之后 root 从 `triage → todo`,
    而 `decompose_task` 硬拒非 triage —— 靠"记得换一条路"来避免这件事,
    等于把一个**静默失败**留给每一个未来的调用方。
    """
    try:
        children = _normalize_subtasks(subtasks)
    except SubtaskContractError as error:
        return {"error": "invalid subtasks: %s" % error,
                "invalid_subtasks": error.problems,
                "expected": "[{title, body?, assignee?, depends_on?(本列表内 0-based 下标)}]"}
    if not children:
        return {"error": "empty/invalid subtasks (need [{title, body?, assignee?, depends_on?}])"}

    kb = _kb()
    with kb.connect_closing(_p(kb, db_path), board=board) as conn:
        root = kb.get_task(conn, root_id)
        if not root:
            return {"error": "root card not found: %s" % root_id, "board": board}
        status = str(getattr(root, "status", "") or "")

    if status in TERMINAL_ROOT:
        return {"error": "这件活的 root 卡已是终态(%s),不能再往它下面加卡 —— "
                         "要继续做请另起一件 WorkItem。" % status,
                "root_id": root_id, "root_status": status, "board": board}
    if status != "triage":
        return extend_plan(subtasks, board=board, root_id=root_id,
                           planner_ref=planner_ref, cfg=cfg, db_path=db_path)

    # 首次拆:root 已经存在(WorkItem 的 `create_with_root` 建的),**不再另建一张 triage 卡**。
    landing = _apply_profile_landing(children, cfg)
    staged = []
    with kb.connect_closing(_p(kb, db_path), board=board) as conn:
        ids = kb.decompose_triage_task(
            conn, root_id,
            root_assignee=root_assignee or children[0].get("assignee") or "cto",
            children=children, auto_promote=True)
        for tid in list(ids or []):
            t = kb.get_task(conn, tid)
            if t:
                staged.append({"id": t.id, "title": t.title,
                               "status": t.status, "assignee": t.assignee})
    res = {
        "mode": "decompose",
        "root_id": root_id,
        "board": board,
        "staged": staged,
        "counts": {"staged": len(staged)},
        "planner_ref": planner_ref or STRUCTURAL_PLANNER_REF,
        "planner_provenance": _record_planner(board, planner_ref or STRUCTURAL_PLANNER_REF),
        "warnings": [],
        "note": "已落卡(未执行任何卡)。dispatcher 促 ready 卡 → hand!=none 路由到人驱动 bridge。",
    }
    return _reassign_note(res, landing)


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

    # Profile-landing parity with native ① decompose —— 与追加路径共用同一套(见 `_apply_profile_landing`)。
    landing = _apply_profile_landing(children, cfg)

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
    if isinstance(res, dict):
        res.setdefault("mode", "decompose")
    return _reassign_note(res, landing)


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
