"""brain-mcp · plan tools — validate and write a plan into a WorkItem Backlog graph.

THIN GLUE, not a new engine (CLAUDE.md glue-only). It composes existing parts:

  reuse  backlog_graph_writer.write_graph             → the real board card graph

What this adds:
  - Scopes the produced cards to THIS goal only (by child id), never the whole board.
  - assignee profile-landing,判据源是 **OC 自己的 roster** —— 经 `register_roster_port`
    注入的端口拿(不 import team:结构不变量 2「跨域只经 ref」),见 `_apply_profile_landing`。

★ 2026-08-11(S2 拆卡脱钩):
  · **aux-LLM 拆卡路径已废** —— 终态只保留「手读 team://surface 自己规划 → team_commit 落地」
    (`do.md:42-47`);OC 只做校验 + 写图,手是主语。
  · **Engine-① guard 已删** —— 它守的是 aux model 必须跑在①(ADR 0002)。没有 aux model 了,
    留着只会报假警。成本纪律的变更由创始人显式接受。
  · **不再 import `hermes_cli.kanban_decompose`** —— 那三个下划线私有函数是条独立接缝,
    Hermes 一降级就崩,且整段裹在 `except: pass` 里(校验静默不发生)。已切到 roster 端口。

NOTE (2026-06-15): the retired governance overlay and the
dispatcher "prepare-only" guard were REMOVED as premature for a 1.0 not yet run through
(see docs/design/system-model.md). The real gate is the human in
interactive CC + CC's native permission at execution time — uniform across all card
sources. Re-introduce a deterministic gate only when an autonomous-① executor is added.

It NEVER executes/spawns (不具体执行). Hands submit a validated plan and later
claim ready Cards through the Execution lease surface; persisted Cards remain tool-neutral.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # sibling imports

# ── 规划者身份(ADR 0089 ③)────────────────────────────────────────────────────
#
# 规划者身份是落图溯源:它记录哪只 Hand 提交了这张图,不表示 OC 会调用
# 第二个隐式 planner。卡的数量和边必须与 Hand 提交的结构逐字一致。
#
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


def _listed_workitems(listed):
    """Normalize WorkItemStore.list's envelope while tolerating legacy test adapters."""
    return listed.get("items", []) if isinstance(listed, dict) else (listed or [])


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

    板→活按完整二段式身份精确匹配:`kanban://<project>/<unit>`。不能从标题或
    unit 前缀猜 WorkItem id；猜错比少一条溯源更坏。

    **绝不阻断落卡。** 走到这里时卡已经进 Backlog 图了,溯源是元数据:
    写不进去就如实说写不进去,不能反过来让一次成功的落卡看起来失败。
    """
    if not board or not planner_ref:
        return None
    try:
        if _WORKITEM_SERVICE_FACTORY is None:
            return {"recorded": False, "reason": "WorkItemService factory 未注入"}
        service = _WORKITEM_SERVICE_FACTORY()
        parts = str(board).split("/", 1)
        if len(parts) != 2 or not all(parts):
            return {"recorded": False, "reason": "board 不是 <project>/<unit>"}
        listed = service.store.list("project://%s" % parts[0])
        # WorkItemStore.list() 自 ADR 0097 起返回 `{items, errors}` 包装；这里仍按旧的
        # 裸 list 迭代，会依次拿到字符串键 `items` / `errors`，随后 `.get()` 崩掉。
        # 接受旧 list 只为测试端口/老适配器兼容，生产以 envelope 为准。
        candidates = [item for item in _listed_workitems(listed)
                      if (item.get("runtime") or {}).get("board_ref") == "kanban://%s" % board]
        if len(candidates) != 1:
            return {"recorded": False,
                    "reason": "board 精确匹配到 %d 件 WorkItem(要求 1)" % len(candidates)}
        manifest = candidates[0]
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
    """Retired unbound entrypoint.

    Every execution graph must first have a WorkItem and its root Card.  The live
    use case creates/binds that WorkItem and calls :func:`plan_for_root`; retaining
    an entrypoint that invents a standalone root would reopen a second authority.
    """
    if not goal or not goal.strip():
        return {"error": "empty goal"}
    return {"error": "prepare_goal 已退役:执行图必须先创建 WorkItem/root Card。"
                     "请走 team_commit(它会创建或解析 WorkItem),再由 plan_for_root 落图。"}


class SubtaskContractError(ValueError):
    """拆卡契约被违反(ADR 0089 ④)。`problems` 是逐条带 index 的结构化清单。"""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(
            "subtasks[%s]%s: %s" % (p["index"], p.get("field") or "", p["message"])
            for p in self.problems))


def _normalize_subtasks(subtasks):
    """CC-provided plan → shared Backlog graph-writer child shape.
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

    不做的话,CC 拼错或还没安装的角色会落成无法被任何 Hand
    合法领取的**僵尸卡**:它在板上、永远不会被执行、也不报错。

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
            "下列 assignee 不在 roster 里,已改派到 default_assignee(否则没有 Hand 能合法领取):"
            + "; ".join(f"{r['from']}→{r['to']}" for r in reassigned))
    if unresolved:
        # 没有 default_assignee 可回落时**不猜**:明告,别让它悄悄变成僵尸卡(见 `_apply_profile_landing`)。
        res["unresolved_assignee"] = unresolved
        res.setdefault("warnings", []).append(
            "下列卡的 assignee 落不了地且**无 default_assignee 可回落**,它们可能无法被 Hand 领取 "
            "—— 请指定真 profile,或在实例 config.yaml 里配 default_assignee:"
            + "; ".join(f"{r['title']}({r['assignee']}:{r['reason']})" for r in unresolved))
    return res


# root 卡处于这些状态时可以追加；Triage 是首次拆卡。
APPENDABLE_ROOT = frozenset({"todo", "ready", "running", "blocked"})
TERMINAL_ROOT = frozenset({"done", "archived", "canceled"})


def extend_plan(subtasks, *, board, root_id, planner_ref=None, cfg=None, db_path=None):
    """Append children to an existing WorkItem graph through the Backlog writer."""
    try:
        children = _normalize_subtasks(subtasks)
    except SubtaskContractError as error:
        return {"error": "invalid subtasks: %s" % error,
                "invalid_subtasks": error.problems,
                "expected": "[{title, body?, assignee?, depends_on?(本列表内 0-based 下标)}]"}
    if not children:
        return {"error": "empty/invalid subtasks (need [{title, body?, assignee?, depends_on?}])"}

    landing = _apply_profile_landing(children, cfg)
    from backlog_graph_writer import write_graph
    written = write_graph(root_id, children, board=board, mode="append")
    if written.get("error"):
        return _reassign_note(written, landing)
    staged = written.get("staged") or []
    res = {**written,
        "mode": "extend", "counts": {"staged": len(staged)},
        "planner_ref": planner_ref or STRUCTURAL_PLANNER_REF,
        "planner_provenance": _record_planner(board, planner_ref or STRUCTURAL_PLANNER_REF),
        "warnings": [],
        "note": "已在既有执行图上**追加**子卡(未执行任何卡),并把 root 连成它们的下游 —— "
                "这件活要等新卡也干完才谈整体验收。",
    }
    if written.get("root_status") == "running":
        res["warnings"].append(
            "root 卡当时是 running(orchestrator 正在判这件活完没完)。新卡已挂上,"
            "但本次正在运行的验收可能已读取旧图；完成前应重新读取依赖闭包。")
    return _reassign_note(res, landing)


def plan_for_root(subtasks, *, board, root_id, root_assignee=None, planner_ref=None,
                  cfg=None, db_path=None):
    """**声明式** plan:让这件活的执行图存在(使用分层 W1 + W2)。

    `kubectl apply` 的 create-or-extend 语义 —— 调用方不需要知道这次是"建"还是"追加":

        root 卡是 triage(还没拆过)   → 走共享 Backlog graph writer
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

    import kanban_backlog_facade as facade
    root = facade.get(root_id, board=board)
    if root.get("error"):
        return {"error": "root card not found: %s" % root_id, "board": board}
    status = str(root.get("status") or "")

    if status in TERMINAL_ROOT:
        return {"error": "这件活的 root 卡已是终态(%s),不能再往它下面加卡 —— "
                         "要继续做请另起一件 WorkItem。" % status,
                "root_id": root_id, "root_status": status, "board": board}
    if status != "triage":
        return extend_plan(subtasks, board=board, root_id=root_id,
                           planner_ref=planner_ref, cfg=cfg, db_path=db_path)

    # 首次拆:root 已由 WorkItem 的 create_with_root 建好,不再发明独立 root。
    landing = _apply_profile_landing(children, cfg)
    from backlog_graph_writer import write_graph
    written = write_graph(
        root_id, children, board=board, mode="decompose",
        root_assignee=root_assignee or children[0].get("assignee"))
    if written.get("error"):
        return _reassign_note(written, landing)
    staged = written.get("staged") or []
    res = {**written,
        "mode": "decompose",
        "counts": {"staged": len(staged)},
        "planner_ref": planner_ref or STRUCTURAL_PLANNER_REF,
        "planner_provenance": _record_planner(board, planner_ref or STRUCTURAL_PLANNER_REF),
        "warnings": [],
        "note": "已落卡(未执行任何卡)。ready 由 DAG 现算,Hand 经 work lease 主动领取。",
    }
    return _reassign_note(res, landing)


def stage_plan(subtasks, *, goal=None, board=None, root_assignee=None,
               planner_ref=None, cfg=None, db_path=None, root_id=None):
    """Compatibility alias that now requires an already-bound WorkItem root."""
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
    if not board or not root_id:
        return {"error": "stage_plan 不再创建无主 root:必须提供 WorkItem 的 board + root_id；"
                         "正常入口是 team_commit → plan_for_root。", "staged": []}
    return plan_for_root(subtasks, board=board, root_id=root_id,
                         root_assignee=root_assignee,
                         planner_ref=planner_ref or STRUCTURAL_PLANNER_REF,
                         cfg=cfg, db_path=db_path)
