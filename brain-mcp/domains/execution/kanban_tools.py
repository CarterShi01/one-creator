"""brain-mcp · kanban tools — one-creator's brain exposed to Claude Code over MCP.

PURE functions (no MCP framework) so they're unit-testable offline. They wrap
``hermes_cli.kanban_db`` — the SAME module the webui kanban panel and the
dispatcher import — so the board stays a single source of truth (no second task
store, per docs/research/hermes-team-research.md "不是 spawn agent,是所有权/状态追踪").

COST DISCIPLINE (ADR 0002): every function here is a DATA operation (Zone 0) —
it reads/writes the kanban SQLite, it NEVER calls a model. Reasoning stays in
interactive CC (② flat Max) or, later, Hermes-on-LKEAP "think" tools (① cheap).
**This module must never invoke `claude -p` (③).**
"""
import contextlib
import json
import os
import sys

from ports import PortSet
import execution_adapter as ADAPTER
kb = ADAPTER.kb
_PORTS = PortSet()


def register_role_executor(fn):
    _PORTS.configure(role_executor=fn)


def _role_executor(role):
    role_executor = _PORTS.get("role_executor")
    if role_executor is not None:
        return role_executor(role)
    module = sys.modules.get("team_tools")
    if module is not None and hasattr(module, "role_executor"):
        return module.role_executor(role)
    return None


def _open(board=None, db_path=None):
    """Open a kanban connection that auto-closes. db_path overrides board (tests)."""
    return ADAPTER.open_connection(board=board, db_path=db_path, kb_module=kb)


def open_connection(board=None, db_path=None):
    """公开的连接把手(ADR 0097 W5)。**唯一目的**是让一次快照构建能在同一块板上
    跨多个 kanban_tools 调用**复用一条连接**——上游 `connect()` 的整库完整性探针
    每进程每路径只跑一次(`_INITIALIZED_PATHS` 缓存),之后重连本已很轻
    (实测热连接 0.79ms),但 500 块板 × 多次重连仍然乘得起来。

    与 `_open()` 是**同一件东西**,只是给调用方(适配器)一个不必碰 `hermes_native`/`kb`
    的公开入口 —— ADR 0033 的纪律是"kanban_db 只经 hermes_native 一处 import",
    不是"调用方不能拿到一条连接",两者不冲突。
    """
    return _open(board, db_path)


def _open_or_reuse(board, db_path, conn):
    """`conn` 给了就直接用(不接管生命周期,调用方负责关);没给就照旧开一条自己的。

    这是本文件里**所有** `conn=` 可选参数的统一实现 —— 默认行为
    (`conn=None` 时)与改造前逐字节相同,这条是 W5"连接复用不改变任何既有调用方"
    这句话的唯一落点。
    """
    if conn is not None:
        return contextlib.nullcontext(conn)
    return _open(board, db_path)


def _label(board, db_path):
    return ADAPTER.label(board=board, db_path=db_path, kb_module=kb)


def board_known(slug):
    """True if `slug` is an EXISTING board (not merely one connect() would auto-create).
    The project resolver's alignment guard uses this so an auto-resolved slug that
    Hermes doesn't have surfaces loudly instead of silently spawning a divergent board.db
    (脑侧 board 是人显式建的;手侧目录派生的 slug 不匹配 = 串库)."""
    try:
        if slug == kb.DEFAULT_BOARD:   # legacy default DB lives at root; always "known"
            return True
        return bool(kb.board_exists(slug))
    except Exception:
        return None  # can't check (offline/no hermes_cli) → caller must not guard


def known_boards():
    """Existing board slugs, for the guard's error message. Best-effort ([] on failure)."""
    try:
        return [(b.get("slug") if isinstance(b, dict) else str(b)) for b in kb.list_boards()]
    except Exception:
        return []


def _brief(t):
    return {"id": t.id, "title": t.title, "assignee": t.assignee,
            "status": t.status, "priority": t.priority}


def list_ready(board=None, assignee=None, limit=20, db_path=None):
    """List READY cards — the work queue CC pulls from. Optional assignee filter."""
    with _open(board, db_path) as conn:
        tasks = kb.list_tasks(conn, status="ready", assignee=assignee, limit=limit)
        return {"board": _label(board, db_path), "ready": [_brief(t) for t in tasks]}


def list_cards(status=None, board=None, assignee=None, limit=50, db_path=None, conn=None):
    """List cards by STATUS (None=all): ready / blocked / running / done / triage / …
    The general queue view — lets CC see blocked / in-progress cards, not just ready.

    `conn`(可选,ADR 0097 W5):复用一条已开的连接,不是每次都自己开关。"""
    with _open_or_reuse(board, db_path, conn) as c:
        tasks = kb.list_tasks(c, status=status, assignee=assignee, limit=limit)
        return {"board": _label(board, db_path), "status": status or "all",
                "count": len(tasks), "cards": [_brief(t) for t in tasks]}


def list_cards_by_status(board=None, db_path=None, conn=None, per_status=200,
                         statuses=("triage", "todo", "ready", "running", "blocked", "done")):
    """一次连接、一次 `list_tasks` 全量拉取,Python 侧按 status 分桶(ADR 0097 W5)。

    替代"每个 status 各开一条连接各查一次"(六列看板此前的做法)。**为什么这样
    是安全的而不是偷懒**:ADR 0087 之后一个 WorkItem 一块板,一块板的卡天生就少
    (实测生产数据 129 板均分约 9.5 张/板)—— 不设 status 过滤的全量拉取,
    比六次分别过滤、每次各开一条连接便宜得多。这不是"假设小",是这条板粒度的
    architectural 不变式决定的。

    每个桶仍按 `per_status` 截断(`+1` 判断是否被截断,与旧 `per_column+1` 的
    约定一致)——防守式上限保留,只是不再是取数的瓶颈。
    """
    with _open_or_reuse(board, db_path, conn) as c:
        tasks = kb.list_tasks(c, limit=None)   # 板小,不设上限;截断在下面按桶做
    buckets = {status: [] for status in statuses}
    for task in tasks:
        bucket = buckets.get(task.status)
        if bucket is not None:
            bucket.append(task)
    cap = max(1, int(per_status))
    return {"board": _label(board, db_path),
            "columns": {status: [_brief(t) for t in rows[:cap]] for status, rows in buckets.items()},
            "truncated": {status: len(rows) > cap for status, rows in buckets.items()}}


def boards():
    """List all boards + which is current, so CC can discover/choose a board."""
    try:
        current = kb.get_current_board()
    except Exception:
        current = None
    out = []
    for b in kb.list_boards():
        slug = (b.get("slug") if isinstance(b, dict) else str(b)) or ""
        item = {"slug": slug, "current": slug == current}
        if isinstance(b, dict):
            if b.get("name"):
                item["name"] = b["name"]
            if b.get("archived"):
                item["archived"] = True
        out.append(item)
    return {"current": current, "boards": out}


def get(task_id, board=None, db_path=None):
    """Full card = native ``build_worker_context`` (the EXACT 6-item brief a native LLM
    worker receives) + structured fields.

    ★ The ``context`` field reuses ``kb.build_worker_context`` so the human-driven bridge CC
    and a native LLM worker read IDENTICAL context — title, body(8KB), prior attempts,
    structured handoff of every done parent, cross-task role history, comment thread,
    attachments. No drift between the two execution paths. Structured fields below are kept
    for programmatic callers and back-compat.
    """
    with _open(board, db_path) as conn:
        t = kb.get_task(conn, task_id)
        if not t:
            return {"error": f"unknown task {task_id}"}
        parents = [{"id": pid, "result": res}
                   for pid, res in kb.parent_results(conn, task_id)]
        comments = [{"author": c.author, "body": c.body}
                    for c in kb.list_comments(conn, task_id)]
        # attachments: metadata only — ``stored_path`` is brain-host-absolute and useless to a
        # REMOTE hand; fetch the bytes via ``attachment_get()`` over MCP instead (no dir mount).
        atts = [{"filename": a.filename, "content_type": a.content_type, "size": a.size}
                for a in kb.list_attachments(conn, task_id)]
        try:
            context = kb.build_worker_context(conn, task_id)   # the full native 6-item brief
        except Exception as e:  # never break get() on a context-render hiccup
            context = f"(build_worker_context unavailable: {e})"
        return {"id": t.id, "title": t.title, "body": t.body,
                "assignee": t.assignee, "status": t.status, "priority": t.priority,
            "current_run_id": getattr(t, "current_run_id", None),
                "result": getattr(t, "result", None),
                "skills": list(getattr(t, "skills", None) or []),
                "parents": parents, "comments": comments,
                "attachments": atts, "context": context}


_ATTACH_MAX_BYTES = 2 * 1024 * 1024  # 2 MB cap when streaming an attachment over MCP


def attachment_get(task_id, filename, board=None, db_path=None, max_bytes=_ATTACH_MAX_BYTES):
    """Fetch one attachment's BYTES over MCP — closes the REMOTE-hand attachment gap.

    ``build_worker_context`` surfaces attachments by their brain-host-absolute ``stored_path``,
    which a hand on ANOTHER machine cannot read. brain-mcp runs ON the brain host where the
    blob lives, so it reads the file and returns the content here — the remote CC fetches over
    the same tailnet MCP channel, no attachments-dir mount needed. Text → utf-8 string; binary
    → base64. Capped at ``max_bytes`` (raise it or mount the dir for bigger blobs).
    """
    import base64
    with _open(board, db_path) as conn:
        match = next((a for a in kb.list_attachments(conn, task_id) if a.filename == filename), None)
    if not match:
        return {"error": f"no attachment {filename!r} on task {task_id}"}
    path = match.stored_path
    if not os.path.isfile(path):
        return {"error": f"attachment blob missing on brain host: {path} "
                         f"(stored_path unreadable — check kanban attachments dir)"}
    size = os.path.getsize(path)
    if size > max_bytes:
        return {"error": f"attachment {filename!r} is {size} B > cap {max_bytes} B; "
                         f"raise max_bytes or mount the attachments dir", "size": size}
    raw = open(path, "rb").read()
    meta = {"filename": filename, "content_type": match.content_type, "size": size}
    try:
        return {**meta, "encoding": "utf-8", "content": raw.decode("utf-8")}
    except UnicodeDecodeError:
        return {**meta, "encoding": "base64", "content": base64.b64encode(raw).decode("ascii")}


def claim(task_id, board=None, claimer="claude-code", db_path=None):
    """Atomically take a ready card (ready->running) so CC owns it. Returns **run_id** —
    carry it as expected_run_id in complete/report and poll it via check_run, so a
    superseded (archived/reclaimed/re-planned) run's completion bounces off Hermes's
    run-id guard (ADR 0010 一致性接缝)。"""
    with _open(board, db_path) as conn:
        t = kb.claim_task(conn, task_id, claimer=claimer)
        if not t:
            return {"ok": False, "reason": "not ready or already claimed"}
        return {"ok": True, "status": t.status, "run_id": getattr(t, "current_run_id", None)}


def comment(task_id, body, board=None, author="claude-code", db_path=None):
    """Append a progress/decision note to the card (audit trail)."""
    with _open(board, db_path) as conn:
        cid = kb.add_comment(conn, task_id, author, body)
        return {"ok": True, "comment_id": cid}


def comments_since(since, board=None, db_path=None, limit=500):
    """Comments whose `created_at` is strictly newer than `since`(ISO text,oldest-first)."""
    with _open(board, db_path) as conn:
        rows = conn.execute(
            "SELECT id, task_id, author, body, created_at FROM task_comments "
            "WHERE created_at > ? ORDER BY created_at ASC, id ASC LIMIT ?",
            (str(since or ""), int(limit)),
        ).fetchall()
    return [{"id": row["id"], "card": row["task_id"], "author": row["author"],
             "body": row["body"], "created_at": row["created_at"]} for row in rows]


def comments_of(task_id, board=None, db_path=None, limit=500, conn=None):
    """One card's comments, oldest-first。

    待人项(HITL)的 pending↔resolved 关联要按**单张卡**读全量评论,
    `comments_since` 那条按时间水位的路读不了(答复可能远早于本次水位)。

    `conn`(可选,ADR 0097 W5):复用一条已开的连接。
    """
    with _open_or_reuse(board, db_path, conn) as c:
        rows = c.execute(
            "SELECT id, task_id, author, body, created_at FROM task_comments "
            "WHERE task_id = ? ORDER BY created_at ASC, id ASC LIMIT ?",
            (str(task_id), int(limit)),
        ).fetchall()
    return [{"id": row["id"], "card": row["task_id"], "author": row["author"],
             "body": row["body"], "created_at": row["created_at"]} for row in rows]


# 待人项可能挂在哪些状态的卡上。
#
# ★ 2026-08-06 修正:**不能只扫 blocked**。`work_signal(sig=blocked, question=…)` 会
#   立刻把 marker 落进评论,但卡的状态要等 **bridge** 下一拍才真的变 blocked
#   (ADR 0010:手不直接改卡状态)。只扫 blocked 的话:
#     · 有 bridge 时 → 有一个 ~5s 的窗口期,待人项已提出却谁都看不见;
#     · **没有 bridge 时(runner 直驱 / 人手动 claim)→ 永远看不见。**
#   这正是 `pending.py` docstring 里说的「`blocked` 是语义重载」咬回来了 ——
#   待人项的真相是**评论里的 marker**,不是卡的 status。
#   (这个洞是旅程 e2e `x1-hitl.sh` 第一次跑就抓出来的,状态断言测不出它。)
PENDING_HOST_STATUSES = ("blocked", "running")


def blocked_cards(board=None, db_path=None, limit=200):
    """待人项**可能**挂在其上的卡(见 `PENDING_HOST_STATUSES`)。

    名字保留是为了不动调用方;它现在的含义是"待人项的宿主卡候选",不只是 blocked。
    """
    seen, out = set(), []
    for status in PENDING_HOST_STATUSES:
        for card in list_cards(status=status, board=board, db_path=db_path,
                               limit=limit)["cards"]:
            key = card.get("id")
            if key in seen:
                continue
            seen.add(key)
            out.append(card)
    return out


def complete(task_id, result, summary=None, expected_run_id=None, board=None, db_path=None,
             holder=None):
    """Finish a card (->done). Pass expected_run_id (from claim) so a superseded run's
    completion is ATOMICALLY REJECTED by Hermes's run-id guard (complete_task WHERE
    current_run_id=? ) — a cancelled/re-planned hand's late completion writes nothing.

    `holder`(2026-08-11,ADR 0110 阶段 D):**Hermes 路径忽略它**,守卫在这边是 Hermes 原生的
    run-id 比对(`complete_task WHERE current_run_id=?`),不需要外部身份。它在签名里是为了
    **两个后端共用一份契约** —— Backlog 路径的定序点在 `oc.db` 的租约上,那里必须知道
    "是谁在写"(见 `kanban_backlog_run._gate`)。调用方一次带上,切后端时不用再改一遍。
    """
    with _open(board, db_path) as conn:
        ok = kb.complete_task(conn, task_id, result=result, summary=summary,
                              expected_run_id=expected_run_id)
        if not ok and expected_run_id is not None:
            return {"ok": False, "stale": True,
                    "reason": "run superseded — 卡已被撤销/改/reclaim,完成被 run-id 守卫拒绝(无过期写入)"}
        return {"ok": bool(ok)}


def cancel(task_id, board=None, db_path=None, holder=None):
    """Supersede/cancel a card (-> archived):关闭其 run(current_run_id→NULL),于是任何在飞外部手
    的晚到完成都会撞 run-id 守卫弹回,并 recompute 解阻依赖。这是外部手 cancel 通道的【板侧】半边;
    【手侧】半边是 check_run(手轮询自停)。注:archive 不杀远程进程,只让其结果作废。"""
    with _open(board, db_path) as conn:
        ok = kb.archive_task(conn, task_id)
    return {"ok": bool(ok),
            "note": ("已 supersede(archived);run 关闭,过期完成将被拒。外部手靠 check_run 自停。"
                     if ok else "卡不存在或已 archived")}


def check_run(task_id, run_id, board=None, db_path=None):
    """外部手的 cooperative-cancel 信号(run-scoped)。手在内环 checkpoint 轮询本接口;alive=False
    ⇒ 它的 run 已被 supersede(archived/reclaim/re-plan)⇒ **停手**(它的完成反正会被弹)。这是远程
    手的拉式 cancel 通道(Hermes 原生只 SIGKILL host-local worker,够不到远程手)。"""
    with _open(board, db_path) as conn:
        t = kb.get_task(conn, task_id)
    if not t:
        return {"alive": False, "reason": "task gone (deleted)"}
    cur = getattr(t, "current_run_id", None)
    alive = bool(t.status == "running" and run_id is not None and cur == run_id)
    return {"alive": alive, "status": t.status, "current_run_id": cur,
            "reason": ("ok — 继续" if alive else
                       f"superseded: status={t.status}, current_run_id={cur}≠你的 {run_id} → 停手")}


def block(task_id, reason, expected_run_id=None, board=None, db_path=None, holder=None):
    """Block for uncertainty (->blocked). CC stops, founder decides. Pass
    expected_run_id (like complete) so a superseded run's block is atomically REJECTED by the
    run-id guard — never block a run you no longer own (bridge: don't sever a reclaimed run)."""
    with _open(board, db_path) as conn:
        ok = kb.block_task(conn, task_id, reason=reason, expected_run_id=expected_run_id)
        if not ok and expected_run_id is not None:
            return {"ok": False, "stale": True,
                    "reason": "run superseded — block 被 run-id 守卫拒绝(无过期写入)"}
        return {"ok": bool(ok)}


# ── 创始人放行面(ADR 0070 §放行表 · 补 ADR 0083 P3 的缺口)────────────────────
#
# ADR 0083 §3 把「解除阻塞 / 改指派 / 改优先级」记为「Brain 侧当前确实没有对应工具」并推到 P3。
# 那句话说的是**本模块没有包装**,不是引擎没有 —— `kb.unblock_task` 一直在,
# `workflows/scripts/selftest_workflow.py` 的完整放行流就在用它。所以这三件不是安全裁决,
# 是功能缺口;按 ADR 0071 的判据(「属功能限制 → 删掉。范围保守不是安全」)补上。
#
# ★ 为什么必须补:`kernel/boundary/egress.py::decision_queue` 把 blocked 卡派生成「等你 YES」队列,
#   那是座舱 exception-first 的核心面。没有 unblock,座舱把事推到你面前却给不了动作 ——
#   只能跳 hermes-webui,而它绑 127.0.0.1、公网终端够不到(`docs/remote-access.md` §19)。

_PRIORITY_RANGE = (0, 5)          # 1=最高 … 5=最低;0 = 未定级(create 的默认)
_CLOSED_STATUSES = frozenset(("archived", "done"))


def _guard_card(conn, task_id, expected_run_id=None):
    """三个放行动作共用的陈旧守卫(ADR 0010 守卫 + ADR 0083 §4 的 UI 穿透)。

    返回 `(task, None)` 表示可以继续;`(None, payload)` 表示不许写。
    `stale: True` 一律**禁止自动重试** —— 吞掉它去重试 = 把并发保护废掉;
    只能刷新并告诉人「这张卡已经被推进了」。
    """
    t = kb.get_task(conn, task_id)
    if not t:
        return None, {"ok": False, "error": f"unknown task {task_id}"}
    if expected_run_id is not None:
        cur = getattr(t, "current_run_id", None)
        if cur != expected_run_id:
            return None, {
                "ok": False, "stale": True, "status": t.status, "current_run_id": cur,
                "reason": f"run superseded — 卡上现在是 run {cur},不是你看到的 {expected_run_id};"
                          "刷新后重判,别自动重试",
            }
    if t.status in _CLOSED_STATUSES:
        return None, {"ok": False, "stale": True, "status": t.status,
                      "reason": f"卡已 {t.status} —— 退场态不再接受放行面的写"}
    return t, None


def unblock(task_id, reason=None, expected_run_id=None, board=None, db_path=None, holder=None):
    """Release a blocked card so its DAG can move again (blocked → recompute_ready)。

    人闸(`workflows` 的 `gate: human`)与手自陈的 blocked 走**同一条**放行路:
    `kb.unblock_task` 清掉 sticky 标记,`recompute_ready` 再按依赖决定进不进 ready。
    **本函数不自己写 status** —— 依赖没满足时它该停在 todo,那是引擎判的,不是这里判。

    守卫:状态必须**仍是** blocked。人读看板到点按钮之间卡可能已被推走(dispatcher 完成了、
    或被 cancel)。`expected_run_id` 可选,传了就一并核对 —— 挡的是
    「blocked → 别人放行 → 被领 → 又 blocked」这种状态相同但已换了一轮的情形。
    """
    with _open(board, db_path) as conn:
        t, bad = _guard_card(conn, task_id, expected_run_id)
        if bad:
            return bad
        if t.status != "blocked":
            return {"ok": False, "stale": True, "status": t.status,
                    "reason": f"卡现在是 {t.status},不是 blocked —— 它已经被推走了,不重复放行"}
        kb.unblock_task(conn, task_id)
        if (reason or "").strip():
            kb.add_comment(conn, task_id, "cockpit", f"unblocked: {reason.strip()}")
        promoted = list(kb.recompute_ready(conn) or [])
        after = kb.get_task(conn, task_id)
    status = getattr(after, "status", None)
    return {"ok": True, "status": status,
            "promoted": [str(p) for p in promoted],
            # 解阻 ≠ 立刻可跑。说清它现在到底在哪一格,别让人以为按完就有手接。
            "note": ("已放行 → ready,等 dispatcher 派" if status == "ready" else
                     f"已解阻,当前 {status} —— 还有未完成的父卡;依赖满足后自动进 ready")}


def reassign(task_id, assignee, expected_run_id=None, board=None, db_path=None):
    """Hand a card to a different role/hand。

    **running 卡拒改**:在飞的手仍持着那个 run,改 assignee 只改标签不改所有权,
    会造出一张「看起来归 A、实际 B 在跑」的卡 —— 与 ADR 0083 不放行 `kanban_claim`
    同一条理由(不制造所有权与状态对不上的卡)。要换人先 cancel 或等它停。
    """
    who = (assignee or "").strip()
    if not who:
        return {"ok": False, "error": "empty assignee"}
    with _open(board, db_path) as conn:
        t, bad = _guard_card(conn, task_id, expected_run_id)
        if bad:
            return bad
        if t.status == "running":
            return {"ok": False, "status": "running",
                    "reason": "running 卡不改指派 —— 在飞的手仍持着这个 run,改了会造出"
                              "『看起来归 A、实际 B 在跑』的卡。先 kanban_cancel 或等它停。"}
        before = t.assignee
        with kb.write_txn(conn):
            conn.execute("UPDATE tasks SET assignee=? WHERE id=?", (who, task_id))
        # 审计走 comment 而非自造事件 kind:kind 是上游闭集,凭空加一个会在 webui 的事件
        # 渲染与 `egress.event()` 白名单两处成为未知值。
        kb.add_comment(conn, task_id, "cockpit", f"reassigned: {before or '(未指派)'} → {who}")
    return {"ok": True, "assignee": who, "previous": before, "status": t.status}


def set_priority(task_id, priority, expected_run_id=None, board=None, db_path=None):
    """Re-rank a card(1=最高 … 5=最低;0=未定级)。

    **超出范围直接拒,不夹紧** —— 悄悄把 9 改成 5,人会以为设了最高优先级而实际没有。
    """
    try:
        value = int(priority)
    except (TypeError, ValueError):
        return {"ok": False, "error": f"priority 必须是整数,收到 {priority!r}"}
    lo, hi = _PRIORITY_RANGE
    if not lo <= value <= hi:
        return {"ok": False,
                "error": f"priority 超出 {lo}-{hi}(1=最高,5=最低,0=未定级),收到 {value}"}
    with _open(board, db_path) as conn:
        t, bad = _guard_card(conn, task_id, expected_run_id)
        if bad:
            return bad
        before = t.priority
        with kb.write_txn(conn):
            conn.execute("UPDATE tasks SET priority=? WHERE id=?", (value, task_id))
        kb.add_comment(conn, task_id, "cockpit", f"priority: {before} → {value}")
    return {"ok": True, "priority": value, "previous": before, "status": t.status}


def create(title, assignee=None, body=None, board=None, db_path=None, skills=None,
           created_by=None, idempotency_key=None, triage=False):
    """Create (stage) a card — low-level primitive (Hermes orchestrates via its own native
    kanban; this is used internally / by selftests). Hands don't create cards (ADR 0009).

    ``skills`` tags the card (e.g. [BRIDGE_SKILL]) so the patched dispatcher routes it to the
    handoff worker (bridge → discuss driver) instead of a native LLM worker (_handoff_worker_argv)."""
    if not (title or "").strip():
        return {"error": "empty title"}
    with _open(board, db_path) as conn:
        tid = kb.create_task(
            conn, title=title.strip(), body=body, assignee=assignee, skills=skills,
            created_by=created_by, idempotency_key=idempotency_key, triage=bool(triage))
        return {"ok": True, "id": tid, "assignee": assignee, "skills": list(skills or []),
                "created_by": created_by, "board": _label(board, db_path),
                "triage": bool(triage)}


def find_by_created_by(created_by, board=None, db_path=None, include_archived=True):
    """Recover Card identity for a Task binding saga marker.

    ``created_by`` is written by Hermes ``create_task`` in the same native
    transaction as the Card row and its ``created`` event. The exact marker is
    therefore recoverable after a crash between native create and local binding
    commit without adding a second Hermes table or editing vendor schema.
    """
    marker = str(created_by or "").strip()
    if not marker:
        return {"error": "created_by is required"}
    with _open(board, db_path) as conn:
        query = (
            "SELECT id,title,assignee,status,priority,created_by,current_run_id "
            "FROM tasks WHERE created_by=?"
        )
        params = [marker]
        if not include_archived:
            query += " AND status != 'archived'"
        query += " ORDER BY created_at,id"
        rows = conn.execute(query, params).fetchall()
    cards = [{
        "id": row["id"], "title": row["title"], "assignee": row["assignee"],
        "status": row["status"], "priority": row["priority"],
        "created_by": row["created_by"], "run_id": row["current_run_id"],
    } for row in rows]
    return {"board": _label(board, db_path), "created_by": marker,
            "count": len(cards), "cards": cards}


def card_observation(task_id, board=None, db_path=None, conn=None):
    """Read one HermesCard plus its latest native event cursor.

    `conn`(可选,ADR 0097 W5):复用一条已开的连接。"""
    with _open_or_reuse(board, db_path, conn) as c:
        row = c.execute(
            "SELECT id,title,body,assignee,status,priority,created_by,current_run_id,result "
            "FROM tasks WHERE id=?", (task_id,)
        ).fetchone()
        if row is None:
            return {"error": f"unknown task {task_id}"}
        event = c.execute(
            "SELECT id,kind,created_at,run_id FROM task_events "
            "WHERE task_id=? ORDER BY id DESC LIMIT 1", (task_id,)
        ).fetchone()
    return {
        "board": _label(board, db_path),
        "card": {
            "id": row["id"], "title": row["title"], "body": row["body"],
            "assignee": row["assignee"], "status": row["status"],
            "priority": row["priority"], "created_by": row["created_by"],
            "run_id": row["current_run_id"], "result": row["result"],
        },
        "cursor": str(event["id"]) if event else None,
        "last_event": ({"id": event["id"], "kind": event["kind"],
                        "created_at": event["created_at"], "run_id": event["run_id"]}
                       if event else None),
    }


def _decomposed_child_ids(conn, root_id):
    row = conn.execute(
        "SELECT payload FROM task_events WHERE task_id=? AND kind='decomposed' "
        "ORDER BY id DESC LIMIT 1", (root_id,)
    ).fetchone()
    if row is None or not row["payload"]:
        return []
    try:
        child_ids = json.loads(row["payload"]).get("child_ids") or []
    except (TypeError, ValueError):
        return []
    return [str(value) for value in child_ids if value]


def instantiate_template_graph(root_id, children, workflow_template_id, root_assignee,
                               board=None, db_path=None):
    """Idempotently decompose a WorkItem root into one native Hermes template graph."""
    if not children or not workflow_template_id:
        return {"error": "workflow template requires children and an id"}
    step_keys = [str(child.get("step_key") or "") for child in children]
    if any(not value for value in step_keys) or len(set(step_keys)) != len(step_keys):
        return {"error": "workflow step keys must be non-empty and unique"}

    with _open(board, db_path) as conn:
        root = kb.get_task(conn, root_id)
        if root is None:
            return {"error": f"unknown task {root_id}"}
        rows = conn.execute(
            "WITH RECURSIVE graph(id) AS ("
            " SELECT id FROM tasks WHERE id=?"
            " UNION SELECT l.parent_id FROM task_links l JOIN graph ON l.child_id=graph.id"
            ") SELECT t.id,t.current_step_key FROM graph JOIN tasks t ON t.id=graph.id "
            "WHERE t.workflow_template_id=? AND t.current_step_key!='__root__'",
            (root_id, workflow_template_id),
        ).fetchall()
        existing = {row["current_step_key"]: row["id"] for row in rows}
        if len(rows) == len(step_keys) and set(existing) == set(step_keys):
            return {"ok": True, "deduped": True, "root_id": root_id, "tasks": existing}
        if rows:
            return {"error": "existing workflow graph has conflicting step metadata"}

        child_ids = []
        if root.status == "triage":
            native_children = [{
                "title": child["title"], "body": child.get("body"),
                "assignee": child.get("assignee"),
                "parents": list(child.get("parents") or []),
                "workspace_kind": child.get("workspace_kind", "scratch"),
            } for child in children]
            child_ids = kb.decompose_triage_task(
                conn, root_id, root_assignee=root_assignee,
                children=native_children, author="workflow-instantiate",
                auto_promote=False) or []
        if not child_ids:
            child_ids = _decomposed_child_ids(conn, root_id)
        if len(child_ids) != len(children) or len(set(child_ids)) != len(child_ids):
            return {"error": "Hermes root decomposition is missing or has the wrong shape"}
        marks = ",".join("?" for _ in child_ids)
        rows_by_id = {row["id"]: row for row in conn.execute(
            f"SELECT id,title,assignee,created_by FROM tasks WHERE id IN ({marks})", child_ids
        ).fetchall()}
        for child_id, child in zip(child_ids, children):
            row = rows_by_id.get(child_id)
            if (row is None or row["created_by"] != "workflow-instantiate"
                    or row["title"] != child["title"]
                    or row["assignee"] != child.get("assignee")):
                return {"error": "Hermes root was decomposed by another authority or shape"}

        with kb.write_txn(conn):
            conn.execute(
                "UPDATE tasks SET workflow_template_id=?,current_step_key='__root__' WHERE id=?",
                (workflow_template_id, root_id),
            )
            for child_id, child in zip(child_ids, children):
                skills = child.get("skills")
                conn.execute(
                    "UPDATE tasks SET priority=?,max_runtime_seconds=?,skills=?,"
                    "workflow_template_id=?,current_step_key=? WHERE id=?",
                    (int(child.get("priority", 0)), child.get("timeout"),
                     json.dumps(list(skills), ensure_ascii=False) if skills else None,
                     workflow_template_id, child["step_key"], child_id),
                )
                if child.get("gate") == "human":
                    conn.execute("UPDATE tasks SET status='blocked' WHERE id=?", (child_id,))
                    kb._append_event(conn, child_id, "blocked", {
                        "reason": "HITL: unblock after human review",
                        "by": "workflow-instantiate",
                    })
        kb.recompute_ready(conn)
        return {"ok": True, "deduped": False, "root_id": root_id,
                "tasks": dict(zip(step_keys, child_ids))}


def subgraph(root_id, board=None, db_path=None, limit=1000, conn=None):
    """Read the bounded dependency closure that flows into a WorkItem root Card.

    `conn`(可选,ADR 0097 W5):复用一条已开的连接。

    ★ 只查 2 次,不是 3 次:CTE 的**基例**就是 `SELECT id,0 FROM tasks WHERE id=?`——
    `root_id` 不存在时基例本身产 0 行,整条 CTE 与后面的 JOIN 跟着产 0 行。
    "root 存不存在"因此**不需要单独一次查询**,`rows` 是否为空就是那个答案 ——
    与改造前"先查一次 SELECT id FROM tasks WHERE id=? 判存在"逻辑等价,只是省了那一趟。
    """
    maximum = max(1, min(int(limit), 5000))
    with _open_or_reuse(board, db_path, conn) as c:
        rows = c.execute(
            "WITH RECURSIVE graph(id,depth) AS ("
            " SELECT id,0 FROM tasks WHERE id=?"
            " UNION"
            " SELECT l.parent_id,graph.depth+1 FROM task_links l JOIN graph ON l.child_id=graph.id"
            ") SELECT t.id,t.title,t.assignee,t.status,t.current_run_id,MAX(graph.depth) AS depth "
            "FROM graph JOIN tasks t ON t.id=graph.id GROUP BY t.id "
            "ORDER BY depth,t.created_at,t.id LIMIT ?",
            (root_id, maximum + 1),
        ).fetchall()
        if not rows:
            return {"error": f"unknown task {root_id}"}
        truncated = len(rows) > maximum
        rows = rows[:maximum]
        ids = [row["id"] for row in rows]
        links = []
        if ids:
            marks = ",".join("?" for _ in ids)
            links = [{"parent_id": row["parent_id"], "child_id": row["child_id"]}
                     for row in c.execute(
                         f"SELECT parent_id,child_id FROM task_links "
                         f"WHERE parent_id IN ({marks}) AND child_id IN ({marks}) "
                         "ORDER BY parent_id,child_id", (*ids, *ids)).fetchall()]
    return {
        "board": _label(board, db_path),
        "root_id": root_id,
        "cards": [{
            "id": row["id"], "title": row["title"], "assignee": row["assignee"],
            "status": row["status"], "run_id": row["current_run_id"],
            "depth": int(row["depth"]),
        } for row in rows],
        "links": links,
        "truncated": truncated,
    }


def graph_roots(board=None, db_path=None, limit=50, conn=None):
    """List the sink Cards of a board — the natural roots of execution graphs (ADR 0083).

    Edges are `task_links(parent_id, child_id)` meaning *child depends on parent*, so a card
    that is never a `parent_id` is a sink: nothing waits on it. Those are the cards a
    `subgraph()` should be rooted at. Isolated cards (no edges at all) are **excluded** —
    a one-node graph is a card, not a graph, and drawing it wastes the reader's attention.

    `conn`(可选,ADR 0097 W5):复用一条已开的连接 —— 典型用法是紧跟着按同一块板
    对每个 root 调 `subgraph(..., conn=同一条)`,一块板一条连接跑完整个 graphs() 扇出。
    """
    maximum = max(1, min(int(limit), 500))
    with _open_or_reuse(board, db_path, conn) as c:
        rows = c.execute(
            "SELECT t.id FROM tasks t "
            "WHERE EXISTS (SELECT 1 FROM task_links l WHERE l.child_id=t.id) "
            "  AND NOT EXISTS (SELECT 1 FROM task_links l WHERE l.parent_id=t.id) "
            "ORDER BY t.created_at DESC, t.id DESC LIMIT ?",
            (maximum,),
        ).fetchall()
    return {"board": _label(board, db_path), "roots": [row["id"] for row in rows]}


def cancel_subgraph(root_id, board=None, db_path=None, limit=1000):
    """Archive all non-terminal Cards in one root graph, deepest first."""
    graph = subgraph(root_id, board=board, db_path=db_path, limit=limit)
    if graph.get("error") or graph.get("truncated"):
        return {"error": graph.get("error") or "WorkItem graph exceeds cancellation limit"}
    active = [card for card in graph["cards"] if card["status"] not in ("done", "archived")]
    archived = []
    failed = []
    with _open(board, db_path) as conn:
        for card in sorted(active, key=lambda item: (item["depth"], str(item["id"])), reverse=True):
            if kb.archive_task(conn, card["id"]):
                archived.append(card["id"])
            else:
                failed.append(card["id"])
    return {"ok": not failed, "root_id": root_id, "archived": archived, "failed": failed}


def list_for_roles(roles, status="ready", board=None, db_path=None, limit=50):
    """List cards whose assignee is one of `roles` (a human-driven hand lists the cards for
    every role whose hand == that executor; read-only pick, not autonomous pull — ADR 0014)."""
    rs = set(roles or [])
    with _open(board, db_path) as conn:
        tasks = kb.list_tasks(conn, status=status, limit=200)
    out = [_brief(t) for t in tasks if t.assignee in rs][:limit]
    return {"board": _label(board, db_path), "roles": sorted(rs),
            "status": status, "count": len(out), "cards": out}


# ── OUTBOX (ADR 0008):内环自陈事件流。task_events 本就是 append-only 事件日志,直接当 outbox。
#    内环只写"关于自己这张卡的事实"(worker 报状态),外环 reconcile 单写者消费并 reconcile 成结构。
OUTBOX_KINDS = {"status", "done", "fail", "blocked", "discovery"}


def emit_event(card, kind, payload=None, by=None, crosses=None, suggest_role=None,
               target_project=None, idempotency_key=None, run_id=None, board=None, db_path=None):
    """内环 OUTBOX 上报(ADR 0008 表 A):往卡的事件日志追加一条自陈、幂等事件。Zone 0,无模型。
    内环永不改 board 结构——只投事件;结构变更由外环 reconcile(单写者)做。run_id 让事件 run-scoped
    (ADR 0010):报告挂在你 claim 时拿到的 run 上,run 被 supersede 后可据此识别为过期。
    kind ∈ OUTBOX_KINDS;discovery 用 crosses(role/project)+ suggest_role/target_project 标路由意图。"""
    if kind not in OUTBOX_KINDS:
        return {"error": f"kind must be one of {sorted(OUTBOX_KINDS)}"}
    pl = dict(payload or {})
    for k, v in (("by", by), ("crosses", crosses), ("suggest_role", suggest_role),
                 ("target_project", target_project), ("idempotency_key", idempotency_key)):
        if v is not None:
            pl[k] = v
    with _open(board, db_path) as conn:
        t = kb.get_task(conn, card)
        if not t:
            return {"error": f"unknown card {card}"}
        if idempotency_key:  # 幂等:同 key 已在本卡发过 → no-op(安全重发)
            for ev in kb.list_events(conn, card):
                if (ev.payload or {}).get("idempotency_key") == idempotency_key:
                    return {"ok": True, "event_id": ev.id, "kind": kind, "dedup": True}
        with kb.write_txn(conn):
            kb._append_event(conn, card, kind, pl, run_id=run_id)
            eid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    return {"ok": True, "event_id": eid, "kind": kind, "run_id": run_id}


def board_digest(board=None, since_event_id=0, db_path=None, limit=20):
    """A compact per-turn refresh of the board for HERMES to re-hydrate from (ADR 0009:
    Hermes 每轮从 board 刷新,不信对话记忆里的旧看板)。Returns the live state (running/ready/
    blocked) + recent events since cursor (completed/discovery/blocked/fail) + a ready-to-
    inject `text`. Pull-loop content; zero hermes change (Hermes calls this in conversation)."""
    running = list_cards(status="running", board=board, db_path=db_path, limit=limit)["cards"]
    ready = list_cards(status="ready", board=board, db_path=db_path, limit=limit)["cards"]
    blocked = list_cards(status="blocked", board=board, db_path=db_path, limit=limit)["cards"]
    evs = events_since(since_event_id, board=board, db_path=db_path, limit=200,
                       kinds={"completed", "discovery", "blocked", "fail"})
    cursor = max([e["id"] for e in evs], default=since_event_id)

    def _line(c):
        return f"  · {c['id']} [{c['assignee'] or '-'}] {c['title']}"
    parts = [f"看板快照({_label(board, db_path)}):"]
    parts.append(f"在飞 running({len(running)}):\n" + ("\n".join(_line(c) for c in running) or "  (无)"))
    parts.append(f"就绪 ready({len(ready)}):\n" + ("\n".join(_line(c) for c in ready) or "  (无)"))
    if blocked:
        parts.append(f"⚠ 等审批 blocked({len(blocked)}):\n" + "\n".join(_line(c) for c in blocked))
    if evs:
        parts.append("自上次的变化:\n" + "\n".join(
            f"  · {e['kind']} ← {e['card']}" + (f" ({(e['payload'] or {}).get('need','')})"
                                                if e['kind'] == 'discovery' else "") for e in evs))
    return {"board": _label(board, db_path), "running": running, "ready": ready,
            "blocked": blocked, "recent_events": evs, "cursor": cursor,
            "text": "\n".join(parts)}


# ── bridge:外部手 = 原生 worker 等信号(ADR bridge)─────────────────────────────────────
BRIDGE_SKILL = "external-bridge"   # 带这个 skill 的卡 → dispatcher spawn bridge,不是 LLM worker
# 注:`DISCUSS_SKILL` 删于 2026-08-11(ADR 0111)。议事改同步执行后不再建卡,
#     它的两个消费者(bridge 的 skill 分流、oc-discuss 的 --card-worker)一并删除;
#     `hermes-home/config.yaml` 的 `kanban.handoff_skill: discuss` 也随之无意义。
SIGNAL_KINDS = {"done", "blocked", "failed"}


def awaiting_hand(board=None, db_path=None, limit=50):
    """外部手的取活面(handoff/pickup):列出**正在等外部手**的 running 卡 + run_id。判定与 dispatcher
    一致——卡的 assignee 是"外部手角色"(roster.hand≠none,即 role_executor 非空)**或**卡带
    external-bridge skill。这些卡已被 bridge claim(running),不在 my_work ready 队列里;手据此拿
    run_id 做 check_run/signal,不 claim(bridge 已持 run)。

    ★ 每张卡带 `board`(2026-08-04)。三个理由,每条都不是可选的:
      ① **归属解析要它**:`workitem_dispatch.OwnerResolver.split()` 读的就是 `card["board"]`
         (卡本身没有 owner 字段,归属只能从 board 回溯到 WorkItem)。此前这里不发 board,
         于是**有身份时每张卡都被判成"无主"、谁都领不到** —— 静默失败,而且
         `selftest_work_dispatch` 喂的是带 board 的假卡,所以测试一直是绿的。
      ② **跨板领卡要它**:一次调用会合并多块板的卡(见 `awaiting_hand_multi`),
         不带 board 就分不清哪张卡在哪块板上。
      ③ **回写要它**:手拿到卡之后 `work_context`/`work_signal`/`work_alive` 得把 board 传回来,
         否则会去项目板上找一张其实在 `wi_*` 板上的卡,查无此卡。
    """
    out = []
    executor_by_role = {}
    label = _label(board, db_path)

    def executor_for(role):
        if not role:
            return None
        if role not in executor_by_role:
            executor_by_role[role] = _role_executor(role)
        return executor_by_role[role]

    with _open(board, db_path) as conn:
        for t in kb.list_tasks(conn, status="running", limit=200):
            handoff = (BRIDGE_SKILL in (getattr(t, "skills", None) or [])
                       or (t.assignee and executor_for(t.assignee) is not None))
            if handoff:
                out.append({"id": t.id, "title": t.title, "assignee": t.assignee,
                            "run_id": getattr(t, "current_run_id", None),
                            "board": label})
    return {"board": label, "count": len(out), "awaiting": out[:limit]}


def awaiting_hand_multi(boards, db_path=None, limit=50):
    """跨板取活面(ADR 0087 一活一板的必然结果)。

    ## 为什么需要它

    `awaiting_hand` **不跨板扫**(`with _open(board)` 只开一块),而 ADR 0087 把每件 WorkItem
    的活卡放到它自己的 `wi_<id>` 板上。于是 `/work` 去项目板上找,**一张都找不到**。
    今天没炸只是因为多数卡还经 `/work plan <裸目标>` 落在项目板上;一旦把卡收口到
    WorkItem(姊妹篇 W2),领卡当场断 —— 所以这一步是那一步的硬前置。

    ## 边界

    **不改单板函数的语义**:这里逐板调用 `awaiting_hand`,每板仍各自 `_open`。

    不存在的板**跳过、不开** —— `kb.connect_closing()` 对未知 board 会**静默新建**一个
    board.db,扫一圈就能凭空造出一堆空库。`binding_state=pending` 的 WorkItem 正是这种:
    `board_ref` 已经定了,但 root 卡还没建,板还不存在。

    `limit` 是**每板**上限,与单板语义一致。**板数上限不在这里** —— "该扫哪些板"是业务
    判断(谁的活、哪个项目),归 `workitem_boards.pickup_boards`,原语不做这个决定。
    """
    seen = set()
    ordered = []
    for value in boards or ():
        slug = str(value or "").strip()
        if slug and slug not in seen:
            seen.add(slug)
            ordered.append(slug)

    cards, scanned, skipped, failed = [], [], [], []
    for slug in ordered:
        if db_path is None and not board_known(slug):
            skipped.append(slug)      # 板还不存在 —— 跳过,别让 connect() 造一个空的
            continue
        try:
            one = awaiting_hand(board=slug, db_path=db_path, limit=limit)
        except Exception as error:  # noqa: BLE001 — 一块板坏了不该让整次领卡失败
            failed.append({"board": slug,
                           "error": "%s: %s" % (type(error).__name__, str(error)[:120])})
            continue
        scanned.append(slug)
        cards.extend(one.get("awaiting") or [])

    out = {"boards": scanned, "count": len(cards), "awaiting": cards}
    if skipped:
        out["skipped_boards"] = skipped     # 明说跳过了哪些,不静默
    if failed:
        out["failed_boards"] = failed       # 坏板也明说 —— 静默会表现成"没活了"
    return out


def _skills_from_db(value):
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except Exception:
        return []
    if isinstance(parsed, list):
        return [str(item) for item in parsed if item]
    return []


def active_runs(board=None, db_path=None, limit=500, conn=None):
    """Cockpit 的**只读运行投影源**:活跃卡 + run 租约 + 依赖 + 最近真实事件。

    只读 Hermes 的 metadata 列,避免 `kb.list_tasks()` 为每块板/每个状态构造完整
    Task 对象。正文/result/error 不出库,也不在本函数解释。`holder` 只按结构事实判:

    - blocked → human(确实需要人给信息/方向)
    - running 且外部手/bridge → external
    - running 或 ready 的其余项 → system

    拿不到就由上层 probe 标源失败,不把未知编码成空列表。
    """
    statuses = ("running", "ready", "blocked")
    maximum = max(1, min(int(limit), 5000))
    out = []
    executor_by_role = {}

    def executor_for(role):
        if not role:
            return None
        if role not in executor_by_role:
            executor_by_role[role] = _role_executor(role)
        return executor_by_role[role]

    with _open_or_reuse(board, db_path, conn) as c:
        tasks = c.execute(
            "SELECT id, title, assignee, status, current_run_id, skills "
            "FROM tasks WHERE status IN (?,?,?) "
            "ORDER BY CASE status WHEN 'running' THEN 0 WHEN 'ready' THEN 1 ELSE 2 END, "
            "priority DESC, created_at ASC LIMIT ?",
            (*statuses, maximum),
        ).fetchall()

        task_ids = [row["id"] for row in tasks]
        parents_by_child = {task_id: [] for task_id in task_ids}
        children_by_parent = {task_id: [] for task_id in task_ids}
        event_by_task = {}
        if task_ids:
            marks = ",".join("?" for _ in task_ids)
            for row in c.execute(
                    f"SELECT parent_id, child_id FROM task_links "
                    f"WHERE child_id IN ({marks}) ORDER BY child_id, parent_id",
                    task_ids).fetchall():
                parents_by_child.setdefault(row["child_id"], []).append(row["parent_id"])
            for row in c.execute(
                    f"SELECT parent_id, child_id FROM task_links "
                    f"WHERE parent_id IN ({marks}) ORDER BY parent_id, child_id",
                    task_ids).fetchall():
                children_by_parent.setdefault(row["parent_id"], []).append(row["child_id"])
            for row in c.execute(
                    "SELECT e.id, e.task_id, e.kind, e.created_at FROM task_events e "
                    "JOIN (SELECT task_id, MAX(id) AS id FROM task_events "
                    f"WHERE task_id IN ({marks}) GROUP BY task_id) latest "
                    "ON latest.id=e.id ORDER BY e.task_id",
                    task_ids).fetchall():
                event_by_task[row["task_id"]] = row

        for task in tasks:
            task_id = task["id"]
            parents = parents_by_child.get(task_id, [])
            event = event_by_task.get(task_id)
            skills = _skills_from_db(task["skills"])
            external = False
            if task["status"] == "running":
                external = (BRIDGE_SKILL in skills
                            or executor_for(task["assignee"]) is not None)
            holder = ("human" if task["status"] == "blocked" else
                      "external" if task["status"] == "running" and external else
                      "system")
            out.append({
                "board": _label(board, db_path),
                "card_id": task_id,
                "run_id": task["current_run_id"],
                "title": task["title"],
                "assignee": task["assignee"],
                "status": task["status"],
                "holder": holder,
                "depends_on": parents,
                "unlocks": children_by_parent.get(task_id, []),
                "last_event": ({"id": int(event["id"]), "kind": event["kind"],
                                "created_at": event["created_at"]}
                               if event else None),
            })
    return {"board": _label(board, db_path), "runs": out}


def closed_runs(board=None, db_path=None, limit=2000):
    """Closed Hermes attempt history for deterministic Records projection.

    ``task_runs`` is the native authority for one execution attempt. Only the
    identifiers, actor, outcome and end time leave this adapter; summary,
    metadata and error text remain in Hermes.
    """
    maximum = max(1, min(int(limit), 5000))
    label = _label(board, db_path)
    with _open(board, db_path) as conn:
        rows = conn.execute(
            "SELECT run_id,card_id,profile,outcome,ended_at,created_by FROM ("
            "SELECT r.id AS run_id,r.task_id AS card_id,r.profile,r.outcome,r.ended_at,"
            "t.created_by FROM task_runs r JOIN tasks t ON t.id=r.task_id "
            "WHERE r.ended_at IS NOT NULL AND r.outcome IS NOT NULL "
            "ORDER BY r.id DESC LIMIT ?) ORDER BY run_id ASC", (maximum,)
        ).fetchall()
    return {"board": label, "runs": [{
        "board": label,
        "run_id": row["run_id"],
        "card_id": row["card_id"],
        "profile": row["profile"],
        "outcome": row["outcome"],
        "ended_at": row["ended_at"],
        "created_by": row["created_by"],
    } for row in rows]}

# 注:不在此自建订阅。原生 Hermes 在"从某 chat 创建任务"时自动订该 chat(gateway auto-subscribe
# on create);agent 建的卡若要订,应在建卡时用当前对话的 chat 订(编排层的事),不是这里。


def signal(card, run_id, sig, result=None, summary=None, reason=None, by="claude-code",
           board=None, db_path=None):
    """External hand → bridge SIGNAL。手告诉 bridge(原生 run 的持有者)它干完了;bridge 才做原生完成。
    sig ∈ {done,blocked,failed}。带 run_id → 旧 run 的信号不会被新 bridge 误吃。

    ★ `result` vs `summary`(**卡间信息传递的载荷**,别混):原生完成是
    `handoff_summary = summary if summary is not None else result` → 落 `task_runs`,子卡的
    `build_worker_context` 自动注入每个 done parent 的这一段。即:
      · `result`  = 这张卡的交付物/结论(一行,给人看板扫)
      · `summary` = **给下游子卡的交接**(结构化、可直接当上游 spec 读)
    此前手面无 `summary` 通道 → 外部执行的卡永远走 `else result` 回退,交接从结构化摘要降级成一行
    字符串;而 `docs/hermes-orchestration-mechanics.md:110` 的纪律("必须同时带 result+summary")
    在旧签名下**不可能满足**。这里补上通道,让纪律可执行。"""
    if sig not in SIGNAL_KINDS:
        return {"error": f"sig must be one of {sorted(SIGNAL_KINDS)}"}
    payload = {"sig": sig, "run_id": run_id, "by": by}
    if result is not None:
        payload["result"] = result
    if summary is not None:
        payload["summary"] = summary
    if reason is not None:
        payload["reason"] = reason
    # 存在性检查 + 写事件放进同一个 write_txn(BEGIN IMMEDIATE):atomic check-then-write,
    # 不在读、写之间留 TOCTOU 窗口。
    # 注:K.signal 本身 0s(容器内直调实测 0.02s、真 MCP 客户端 0s)。e2e 早先看到的 signal
    # "hang" 跟这个函数无关——是 harness 的 signal 调用漏带 board,server 端 P.resolve 去等
    # 客户端 roots/list(裸客户端不报 roots)而死等。修在 e2e 侧(调用带 board);见
    # e2e/report/oc-cc-iteration-findings.md #7。2026-06-15。
    _missing = object()
    with _open(board, db_path) as conn:
        with kb.write_txn(conn):              # 写事务内做存在检查 + 追加事件
            if not kb.get_task(conn, card):
                _r = _missing
            else:
                kb._append_event(conn, card, "signal", payload, run_id=run_id)
                _r = None
    if _r is _missing:
        return {"error": f"unknown card {card}"}
    return {"ok": True, "card": card, "run_id": run_id, "sig": sig}


def read_signal(card, run_id, board=None, db_path=None):
    """Bridge-side:取 (card, run_id) 最新的一条 signal,没有则 None。run-scoped(只认本 run 的信号)。"""
    with _open(board, db_path) as conn:
        evs = kb.list_events(conn, card)
    for ev in reversed(evs):
        if ev.kind == "signal" and (ev.payload or {}).get("run_id") == run_id:
            return ev.payload
    return None


def events_since(since_id=0, board=None, db_path=None, limit=500, kinds=None, conn=None):
    """Board-wide OUTBOX read: 事件 id > since_id,oldest-first。外环 reconcile 的消费游标。

    `conn`(可选,ADR 0097 W5):复用一条已开的连接。"""
    with _open_or_reuse(board, db_path, conn) as c:
        rows = c.execute(
            "SELECT id, task_id, kind, payload, created_at FROM task_events "
            "WHERE id > ? ORDER BY id ASC LIMIT ?", (int(since_id), int(limit))
        ).fetchall()
    out = []
    for r in rows:
        if kinds and r["kind"] not in kinds:
            continue
        try:
            pl = json.loads(r["payload"]) if r["payload"] else None
        except Exception:
            pl = None
        out.append({"id": r["id"], "card": r["task_id"], "kind": r["kind"],
                    "payload": pl, "created_at": r["created_at"]})
    return out


def events_after(since, board=None, db_path=None, limit=500, kinds=None):
    """Board-wide OUTBOX read by wall-clock: events with `created_at` strictly newer than `since`."""
    with _open(board, db_path) as conn:
        rows = conn.execute(
            "SELECT id, task_id, kind, payload, created_at FROM task_events "
            "WHERE created_at > ? ORDER BY created_at ASC, id ASC LIMIT ?",
            (str(since or ""), int(limit)),
        ).fetchall()
    out = []
    for r in rows:
        if kinds and r["kind"] not in kinds:
            continue
        try:
            pl = json.loads(r["payload"]) if r["payload"] else None
        except Exception:
            pl = None
        out.append({"id": r["id"], "card": r["task_id"], "kind": r["kind"],
                    "payload": pl, "created_at": r["created_at"]})
    return out


def board_activity(board=None, db_path=None, conn=None):
    """一块板的**时间维度**摘要:最后一次动静 + 最老的未解 blocked。

    为什么需要它(ADR 0074 / brief B5 实施期发现):卡结构里**没有时间戳** ——
    `_brief()` 与 `get()` 都只给 id/title/assignee/status/priority。时间只存在于
    `task_events` 表。而 `events_since()` 是 oldest-first + LIMIT,**拿不到"最近一次"**
    (小 limit 只会给你最老的那几条)。

    project-ops 的 checkup 要算 `idle_days`(项目停滞多久)与 blocked 淤积天数,
    两者都只能从这里来。用聚合查询而不是把全表拉出来在 Python 里 max ——
    看板事件是只增的,拉全表会随时间线性变慢。

    返回 `{"board", "last_move_at", "oldest_blocked_at", "event_count"}`;
    空板 → 时间字段为 None(**不是 0、不是今天**:没有事件 ≠ 刚刚动过)。

    `conn`(可选,ADR 0097 W5):复用一条已开的连接。
    """
    with _open_or_reuse(board, db_path, conn) as c:
        row = c.execute(
            "SELECT MAX(created_at) AS last_move, COUNT(*) AS n FROM task_events"
        ).fetchone()
        # 最老的"仍处于 blocked 状态"的卡的 blocked 事件时间。
        # 关联当前状态是必须的:历史上被 block 过、后来放行了的卡不该算淤积。
        oldest = c.execute(
            "SELECT MIN(e.created_at) AS oldest FROM task_events e "
            "JOIN tasks t ON t.id = e.task_id "
            "WHERE e.kind = 'blocked' AND t.status = 'blocked'"
        ).fetchone()
    return {"board": _label(board, db_path),
            "last_move_at": (row["last_move"] if row else None),
            "oldest_blocked_at": (oldest["oldest"] if oldest else None),
            "event_count": int(row["n"]) if row and row["n"] is not None else 0}


# ─────────────────────────────────────────────────────────────────────────────
# ★ 卡语义后端切换(ADR 0110)。**2026-08-11 起默认 `backlog`**;
#   置 `OC_CARD_BACKEND=hermes` 回滚到 Hermes。
#
# **必须放在文件末尾**(所有 `def` 之后):`import *` 是赋值,后面的同名 `def`
# 会把它覆盖回去 —— 放在 import 段等于这一行没写。
#
# 覆盖的是**卡语义那 17 个 + run 9 个 + 混合 9 个**;Hermes 那套实现仍在本模块里,
# 设 `OC_CARD_BACKEND=hermes` 就整套退回去 —— 回滚不需要改代码、不需要重新部署镜像。
#
# ## 判据是**显式白名单**,不是"不等于 backlog 就 hermes"
#
# 写成 `!= "hermes"` 会让**任何拼错的值**(`Backlog`、`blacklog`、空串)静默落到新后端;
# 写成 `== "backlog"` 又会让默认值那一档说不清。所以两个合法值都列出来,
# **第三种值直接抛** —— 后端选错是"写进哪个真相源"级别的错,不该靠猜。
_BACKEND = (os.environ.get("OC_CARD_BACKEND") or "backlog").strip().lower()
if _BACKEND not in ("backlog", "hermes"):
    raise RuntimeError(
        "OC_CARD_BACKEND 只能是 'backlog'(默认)或 'hermes',实得 %r —— "
        "拼错的后端名不该被静默当成默认值" % os.environ.get("OC_CARD_BACKEND"))

# ⚠️ **两次 import 的先后是有意义的,别对调。** `board_activity` 两边都定义了,
#    而正确的那份在 `kanban_backlog_run`(facade 那份返回 `last_activity_at` + mtime 浮点,
#    与两个真实消费者读的 `last_move_at` + ISO 串对不上,会让座舱那一列静默变空)。
#    后 import 的赢 —— run 必须在 facade 之后。
if _BACKEND == "backlog":
    from kanban_backlog_facade import *   # noqa: F403,F401,E402 —— 卡语义 18 个
    from kanban_backlog_run import *      # noqa: F403,F401,E402 —— run 9 个 + 混合 9 个
