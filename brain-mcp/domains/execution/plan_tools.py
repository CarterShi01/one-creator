"""brain-mcp - plan tools: validate and write a plan into a WorkItem
Backlog graph.

Thin glue, not a new engine. It composes existing parts, reusing a
shared graph-writer for the real board card graph.

What this adds:
  - Scopes the produced cards to THIS goal only (by child id), never the
    whole board.
  - Assignee profile-landing, whose source of truth is OC's own roster,
    obtained through an injected port rather than a direct import (see
    the profile-landing function below).

As of the most recent decoupling:
  - The auxiliary-LLM decomposition path is retired — the only surviving
    flow is a hand reading the team surface, planning itself, and
    committing the result; OC only validates and writes the graph, and a
    hand is the one doing the planning.
  - An engine-tier guard was removed, since it existed to enforce that
    an auxiliary model ran on a specific engine tier — with no auxiliary
    model left, keeping it would only raise false alarms. This cost-
    discipline change was explicitly accepted by the founder.
  - No longer imports a Hermes-specific decomposition helper — those
    three underscore-private functions were an independent seam that
    broke the moment Hermes degraded, wrapped in a bare exception
    handler that let validation silently not happen at all. Switched to
    the roster port instead.

NOTE: an earlier governance overlay and a dispatcher "prepare-only" guard
were removed as premature for a 1.0 that hadn't been run through yet. The
real gate is the human in an interactive coding session plus that
session's own native permission system at execution time — uniform
across every card source. A deterministic gate should be reintroduced
only once an autonomous execution tier is added.

This never executes or spawns anything itself. Hands submit a validated
plan and later claim ready cards through the execution lease surface;
persisted cards remain tool-neutral.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # sibling imports

# planner identity
#
# planner identity is provenance for a written graph — it records which
# hand submitted this graph, and doesn't imply OC calls out to some
# second, implicit planner. The number of cards and edges must match the
# structure a hand submitted exactly.
#
STRUCTURAL_PLANNER_REF = "agent://cc-opus"    # marks a graph the
# present, capable model decomposed itself, with no LLM call involved
_WORKITEM_SERVICE_FACTORY = None
# assignee source of truth — a port, not a direct import
#
# switching the source of truth to OC's own roster once imported a
# domain module directly, violating a structural invariant that domains
# never import each other and only cross domain boundaries through a
# ref — a selftest gate requires that invariant's known-violations list
# to stay permanently empty, since the four structural invariants are a
# line of defense, not a debt ledger.
#
#   the new source was right, the wiring was wrong: what execution needs
#   isn't the team module itself, it's the answer to "what's the closed
#   set of legal role names." Writing it as a port lets execution stay
#   ignorant of whether that answer comes from the roster or somewhere
#   else — the same shape used by ports elsewhere in the codebase
_ROSTER_ROLE_NAMES = None


def register_workitem_service_factory(fn):
    global _WORKITEM_SERVICE_FACTORY
    _WORKITEM_SERVICE_FACTORY = fn


def register_roster_port(role_names):
    """Injects the source for the closed set of legal role names; the
composition layer wires this to the team domain."""
    global _ROSTER_ROLE_NAMES
    _ROSTER_ROLE_NAMES = role_names


def _listed_workitems(listed):
    """Normalize WorkItemStore.list's envelope while tolerating legacy test adapters."""
    return listed.get("items", []) if isinstance(listed, dict) else (listed or [])


def _load_cfg(cfg=None):
    # reads the config file directly rather than importing an internal
    # config-loading symbol — reading yaml directly is enough, matching
    # the pattern used elsewhere. The only reader today is the default-
    # assignee function below
    if cfg is not None:
        return cfg
    import yaml
    home = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
    try:
        with open(os.path.join(home, "config.yaml"), encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:  # noqa: BLE001 — unreadable or invalid becomes
    # empty; the caller falls back, and this never crashes
        return {}


def _record_planner(board, planner_ref):
    """Writes the planner into the WorkItem that owns this board. Returns a
    readable result, never silently.

    Board-to-work-item matching uses the exact two-segment identity, not
    a guess from a title or unit prefix — guessing wrong is worse than a
    missing provenance entry.

    Never blocks card creation. By the time this runs the cards are
    already in the Backlog graph; provenance is metadata. A failed write
    here is reported honestly as a failure, never inverted into making a
    successful card creation look like it failed.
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
        # a service-layer function was replaced by a manager method
        # marked internal-exposure; a port isn't wired in here, since
        # that's the composition layer's job, and the outer exception
        # handler in this function still catches any failure the same
        # way: a failed provenance write is reported honestly, never
        # inverted into making an already-successful card creation look
        # like it failed
        import citizen_reflect as reflect                      # noqa: PLC0415
        from project.workitem.manager import WorkItemManager            # noqa: PLC0415
        saved = reflect.call_write(WorkItemManager, "record_planner",
                                   {"workitem_ref": ref, "planner_ref": planner_ref})
        return {"recorded": True, "workitem_ref": ref,
                "revision": (saved.get("entry") or {}).get("revision")}
    except Exception as error:  # noqa: BLE001 — a failed provenance
    # write must never roll back cards that already landed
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
    """Raised when the decomposition contract is violated. problems is a
structured list, each entry carrying its own index."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(
            "subtasks[%s]%s: %s" % (p["index"], p.get("field") or "", p["message"])
            for p in self.problems))


def _normalize_subtasks(subtasks):
    """Converts a caller-provided plan into the shared graph-writer's own
    child shape. Each item: title, optional body, optional assignee,
    optional zero-based dependency indices into this same list.

    Raises explicitly rather than silently dropping malformed entries.
    An earlier version skipped any non-dict item, empty title, or out-of-
    range dependency index. With a single planner that read as
    tolerance; with multiple possible planners it becomes
    undiagnosable — finding two cards missing after creation leaves no
    way to tell whether the planner only ever decomposed three, or
    decomposed five and had two silently dropped here. A pluggable
    planner turns that ambiguity into a question that must have an
    answer.

    All problems are collected and raised together, not on the first
    one found — a planner gets to fix everything in one round trip
    rather than a ten-item graph taking ten round trips.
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
        # ``depends_on`` is canonical. ``parents`` was the first public
        # spelling and ``dependencies`` is what both the board projection and
        # real MCP clients naturally call the field. Accept all three at this
        # ingress, then normalize to one graph shape; silently dropping the
        # third spelling produces a valid-looking but incorrectly ready DAG.
        raw_deps = st.get("depends_on", st.get("parents", st.get("dependencies")))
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
                         "body": str(st.get("body", st.get("description", "")) or "").strip(),
                         "assignee": st.get("assignee"),
                         "parents": parents})
    if problems:
        raise SubtaskContractError(problems)
    _reject_cycles(children)
    return children


def _reject_cycles(children):
    """Raises explicitly when dependencies form a cycle, the same discipline
    used for the raise-not-drop rule above.

    Normalization only catches a self-loop, a dependency pointing at
    itself. A two-step cycle like A depends on B depends on A is
    invisible to it, and a cyclic "graph" landed on the board is just a
    set of cards that never becomes ready — no error at all, just
    quietly never moving. This is another shape the same silent-failure
    problem can take.
    """
    n = len(children)
    color = [0] * n                        # 0=unvisited 1=on the stack 2=done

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
    """The default assignee — read only from the instance's own config, never
    a hardcoded role name.

    An earlier decision already removed a hardcoded "sole orchestrator"
    role from the roster; hardcoding any role name here would put it
    back in through a side door. Returns None when unreadable, leaving
    the caller to decide what to do — see the profile-landing function
    below.
    """
    cfg = _load_cfg(cfg)
    v = cfg.get("default_assignee") if isinstance(cfg, dict) else None
    return str(v).strip() or None if v else None


def _apply_profile_landing(children, cfg=None):
    """Validates and rewrites assignees against real profiles — the source of
    truth is OC's own roster.

    Skipping this lets a misspelled or not-yet-installed role land as a
    zombie card no hand can legitimately claim: it sits on the board,
    never gets executed, and never raises an error.

    ## Switched from a Hermes-private API to OC's own roster, through a port

    This previously called three underscore-private functions belonging
    to a Hermes decomposition helper. Two problems:

    1. it broke the moment Hermes degraded — and since this call site
       wasn't among the well-inventoried set of card-semantics functions,
       it was an independent seam that got missed during an earlier audit.
    2. the whole thing was wrapped in a bare exception handler that
       swallowed everything — when Hermes couldn't be imported (offline,
       degraded, or a bare host), validation didn't happen at all, and
       silently: zombie cards landed anyway. What was billed as best-
       effort was actually best-silence.

    The source of truth is now a closed set injected through the roster
    port, backed by a function reading OC's own roster file directly.
    Execution knows nothing about the team domain, only about "the closed
    set of legal role names" — swapping the source doesn't require
    touching this code, and since it has no dependency on Hermes, it
    always runs. This also makes "decomposition relies on team data"
    literally true: it's OC's own team data, not borrowed from Hermes.

    ## No silent guessing when there's no default

    default_assignee is read only from the instance's own config. When
    unavailable, nothing is guessed: the assignee is left as-is and
    marked unresolved, explicitly surfaced to the user. Better to let a
    person see "this card's assignee might not land" than to let it
    quietly become a zombie card.

    Returns two lists, reassigned and unresolved, so the response can
    tell the user explicitly rather than silently.
    """
    reassigned, unresolved = [], []
    if _ROSTER_ROLE_NAMES is None:
        return reassigned, [{"title": "*", "assignee": "*",
                             "reason": "roster 端口未注入,本次未做 assignee 校验"}]
    try:
        valid = {n for n in (_ROSTER_ROLE_NAMES() or []) if n}
    except Exception as exc:  # noqa: BLE001 — an unreadable roster
    # means the source of truth is missing; recorded, but never blocks
    # card creation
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
    """Attaches the profile-landing function's two lists to the response;
landing is the reassigned/unresolved pair."""
    reassigned, unresolved = landing if isinstance(landing, tuple) else (landing, [])
    if not isinstance(res, dict):
        return res
    if reassigned:
        res["reassigned"] = reassigned
        res.setdefault("warnings", []).append(
            "下列 assignee 不在 roster 里,已改派到 default_assignee(否则没有 Hand 能合法领取):"
            + "; ".join(f"{r['from']}→{r['to']}" for r in reassigned))
    if unresolved:
        # nothing is guessed when there's no default assignee to fall
        # back on: surfaced explicitly rather than letting it quietly
        # become a zombie card, per the profile-landing function above
        res["unresolved_assignee"] = unresolved
        res.setdefault("warnings", []).append(
            "下列卡的 assignee 落不了地且**无 default_assignee 可回落**,它们可能无法被 Hand 领取 "
            "—— 请指定真 profile,或在实例 config.yaml 里配 default_assignee:"
            + "; ".join(f"{r['title']}({r['assignee']}:{r['reason']})" for r in unresolved))
    return res


# a root card in any of these states can be extended; triage means a
# first-time decomposition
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
    """A declarative plan: makes this work's execution graph exist.

    Create-or-extend semantics similar to a declarative apply — the
    caller doesn't need to know whether this call is creating or
    extending:

        a triage root (never decomposed)     → the shared Backlog graph writer
        a decomposed, non-terminal root       → the extend path, appended
        a terminal root (done/archived)       → an explicit error, never a silent no-op

    This routing has to live here rather than in a prompt: a root moves
    from triage to a working state after its first decomposition, and the
    plain decomposition function hard-rejects anything not in triage —
    relying on "remember to switch paths" would leave a silent failure
    waiting for every future caller.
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

    # first-time decomposition: the root was already created by the
    # work item's own create-with-root path, so a separate root is never
    # invented here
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
        # errors explicitly and creates no cards at all. The whole batch
        # is rejected rather than creating whatever partially validates:
        # half a graph is harder to clean up than no graph — dependency
        # indices are relative to this same list, so dropping one item
        # would misalign every edge that follows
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
