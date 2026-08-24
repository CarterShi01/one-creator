"""kanban_backlog_facade — `kanban_tools` **卡语义**那 18 个函数的 Backlog 实现(S4)。

## 为什么是一个独立模块,而不是直接改 `kanban_tools`

旧 `kanban_tools` 在裸 host 上曾因 Hermes kanban import 无法加载；本实现从一开始即可
独立测试。2026-08-12 最后的 `execution_adapter` 与 `hermes_native.kb()` 已删除。
**在跑不了回归网的机器上改那 41 个函数是盲改。**

所以拆成两步:实现放这里(**可独立测试,不需要 hermes_cli**),`kanban_tools` 那边只留
一行选择。切换因此塌成一次可审可回滚的改动,而不是一次 1160 行的重写。

★ 2026-08-11(ADR 0112):那个 `OC_CARD_BACKEND` 开关**已经拆掉** —— Hermes kanban
彻底退役,不再有第二条路可选,`kanban_tools` 退成无条件 `import *` 本模块 +
`kanban_backlog_run`。留一个只有一个合法值的开关,只会让人以为还有回滚路径。
本模块保持独立**不是**为了那个开关,而是为了这条仍然成立的分工:
门面(`kanban_tools`)只承诺公开面,后端分工是实现细节,可以随时重划。

## 签名逐字对齐,语义有三处必然的差别(读的时候别当 bug)

1. **`db_path` / `conn` 一律忽略。** 它们是 Hermes 的**连接**语义(ADR 0097 W5 的连接
   复用优化)。新后端没有"连接":读是直接解析文件、写是起进程。参数保留只为签名兼容,
   **不是没实现**。
2. **`board` 的形状变了**:Hermes 是一个 slug,这里是 `"<project>/<unit>"` ——
   一活一板(ADR 0087)在新落点上就是"一个 unit 一个 Backlog project"。
3. **`ready` / `archived` 是算出来的,不是存出来的**。Backlog 的 `config.yml` 里只存
   `Triage/To Do/In Progress/Blocked/Done`(`backlog_backend.OC_STATUSES`);
   `ready` 由 DAG 算(依赖全终态的 To Do),`archived` 是"在 archive 目录里"。
   把派生量存成状态,就会有"存的和算的不一致"这种永远查不清的 bug。

## 状态词汇不对齐 A2A(ADR 0110 ⑧)

OC 的 8 个值原样保留。`ready`/`triage` 在 A2A 里没有对应物(A2A 无 DAG),`unknown`
是 OC 的诚实值。对齐点在出境边界(`egress.board_status`),不在这里。
"""
import os

from . import backlog as B

_OUTBOX_SIGNALS = None


def register_outbox_signals(latest_signals):
    """Inject the direct-dependency signal reader without importing work."""
    global _OUTBOX_SIGNALS
    _OUTBOX_SIGNALS = latest_signals

# Backlog 存的状态 → OC 词汇。`ready` 不在表里:它是算的(见 `_status_of`)。
_STATUS = {
    "triage": "triage",
    "to do": "todo",
    "todo": "todo",
    "in progress": "running",
    "blocked": "blocked",
    "done": "done",
    "draft": "triage",
}
_OC_TO_BACKLOG = {
    "triage": "Triage", "todo": "To Do", "ready": "To Do",
    "running": "In Progress", "blocked": "Blocked", "done": "Done",
}


def _split(board):
    """`"<project>/<unit>"` → `(project, unit)`。缺一半就抛 —— 不猜。

    猜一个默认 project 会让"写错板名"变成"静默写到别的项目里",那是最难查的一类错。
    """
    parts = str(board or "").split("/", 1)
    if len(parts) != 2 or not all(parts):
        raise ValueError("board 必须是 '<project>/<unit>',实得 %r" % board)
    return parts[0], parts[1]


def _status_of(card, ready_ids):
    raw = str(card.get("status") or "").strip().lower()
    if card.get("id") in ready_ids:
        return "ready"
    return _STATUS.get(raw, "unknown")     # 认不出就 unknown,**绝不兜进 ready**


def _assignee(card):
    """Backlog 的 `assignee` 是**列表**,Hermes/OC 的是**单个字符串** —— 在这里收口。

    ⚠️ 取第一个,不是拼接:下游(`list_for_roles` / `awaiting_hand` / `external_executor`)
    拿它去查角色表,拼接出来的 "a,b" 查不到任何角色,会静默变成"没有外部手"。
    多指派在 OC 里本来就不是合法状态(一张卡一个执行者),多出来的是数据问题,
    不该在这里被悄悄合并掉。
    """
    raw = card.get("assignee")
    if isinstance(raw, (list, tuple)):
        return str(raw[0]) if raw else None
    text = str(raw).strip() if raw is not None else ""
    return text or None


def _brief(card, ready_ids):
    return {"id": card.get("id"), "title": card.get("title"),
            "assignee": _assignee(card), "status": _status_of(card, ready_ids),
            "board": None, "dependencies": card.get("dependencies") or [],
            "parent_task_id": card.get("parent_task_id"),
            "milestone": card.get("milestone"), "ordinal": card.get("ordinal"),
            "skills": list(card.get("skills") or []), "created_by": card.get("created_by"),
            "run_id": card.get("run_id"), "result": card.get("result")}


def _worker_context(body, sections):
    """Compile the agent-facing Card context from the Backlog-native fields.

    Backlog has no legacy ``build_worker_context`` column.  The durable inputs
    are the Card DESCRIPTION plus the two agent-audience mailbox edges.  Keep
    FINDING/ACCEPTANCE out: those are the human projection, not worker prompt
    material.  The labels make the three sources explicit without inventing a
    second authority.
    """
    parts = []
    if str(body or "").strip():
        parts.append("## Card instructions\n%s" % str(body).strip())
    sections = sections if isinstance(sections, dict) else {}
    for name, label in (("INHERITED", "Inherited context"),
                        ("NOTES", "Execution notes")):
        value = str(sections.get(name) or "").strip()
        if value:
            parts.append("## %s\n%s" % (label, value))
    return "\n\n".join(parts)


def _dependency_handoffs(card, board):
    """Project direct dependency ``done`` payloads into the downstream brief.

    Card content lives in Backlog while external-hand outcomes live in the
    durable oc.db outbox.  A completion sink must see both without copying
    runtime facts back into the Card markdown authority.
    """
    deps = [str(value) for value in (card.get("dependencies") or []) if value]
    if not deps or not callable(_OUTBOX_SIGNALS):
        return ""
    try:
        latest = _OUTBOX_SIGNALS(board, deps)
    except Exception:  # noqa: BLE001 -- context read remains available if outbox is degraded
        return ""
    lines = []
    for dep in deps:
        row = (latest or {}).get(dep) or {}
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        if payload.get("sig") != "done":
            continue
        text = str(payload.get("summary") or payload.get("result") or "").strip()
        if text:
            lines.append("### %s\n%s" % (dep, text))
    return "\n\n".join(lines)


def _all(board, include_archive=False):
    project, unit = _split(board)
    cards = B.list_cards(project, unit, include_archive=include_archive)
    ready = {c.get("id") for c in B.ready_cards(project, unit)}
    out = []
    for c in cards:
        b = _brief(c, ready)
        b["board"] = board
        out.append(b)
    return out


# ── 只读 ─────────────────────────────────────────────────────────────────────

def board_known(slug):
    try:
        project, unit = _split(slug)
    except ValueError:
        return False
    return B.board_exists(project, unit)


def known_boards():
    """扫中心 Memory 下所有 `<project>/<unit>` 里带 `backlog/tasks` 的。

    ⚠️ Hermes 时代这个函数**随历史线性增长且永不回落**(没有删板原语),
    `workitem_boards.live_boards()` 是为此写的补偿层。新落点下关单 = 整个 unit 目录
    archive,**板会真的消失** —— 那层补偿因此可以拆(见 briefs 附录 A)。
    """
    # 经 `backlog_backend` 的 memory 空间端口拿,不 import memory 域(结构不变量 2)。
    return B.boards()


def boards():
    known = known_boards()
    # OC 没有 Provider-global "current board"。当前 Project/WorkItem 由调用上下文
    # 显式给出；读 HERMES_KANBAN_BOARD 会把 Provider 私有选择泄漏成 Brain 业务状态。
    return {"boards": known, "current": None}


def ensure_board(slug):
    """确保这块板的 Backlog project 已初始化,幂等。

    WorkItem 绑 root 时显式调用,使 saga 的失败点清晰可记录。`create_card`
    同时保留惰性初始化,作为其他合法 Card producer 的单写边界防线；两者共用
    `tasks_dir` 存在性判据,不会产生第二份 board authority。

    已初始化就直接放行(按 `tasks_dir` 是否已存在判断,不重复调 `init`——
    `backlog init` 对已初始化的目录什么行为没验证过,不去赌它是幂等的)。
    """
    project, unit = _split(slug)
    if B.board_exists(project, unit):
        return {"ok": True, "already": True}
    return B.init_unit(project, unit)


# ── ⚠️ 返回形状必须与 `kanban_tools` 逐字一致,不只是参数名 ────────────────────
#
# 签名对齐闸(`selftest_kanban_facade` ①-2)比的是**参数名与顺序**,它看不见返回值。
# 于是这一层曾经整片漂掉:`list_cards` 那边返回 `{board,status,count,cards}`,
# 这边返回一个**裸 list** —— 所有 `list_cards(...)["cards"]` 的调用点在切后端之后
# 会当场 `TypeError: list indices must be integers`。
#
# 这不是洁癖:整个 S4 策略("保签名换实现 → 16 个调用方一行不改")押的就是返回形状也一致。
# 形状漂了,那句承诺就是假的。已补一道**返回形状**闸(见 `selftest_kanban_facade` ①-4)。

def _cards_envelope(board, cards, status=None):
    return {"board": board, "status": status or "all",
            "count": len(cards), "cards": cards}


def list_cards(status=None, board=None, assignee=None, limit=50, db_path=None, conn=None):
    cards = _all(board)
    if status:
        cards = [c for c in cards if c["status"] == status]
    if assignee:
        cards = [c for c in cards if c.get("assignee") == assignee]
    return _cards_envelope(board, cards[:limit], status)


def list_ready(board=None, assignee=None, limit=20, db_path=None):
    """⚠️ 键是 `ready` 不是 `cards` —— 与 `kanban_tools.list_ready` 一致。"""
    cards = [c for c in _all(board) if c["status"] == "ready"]
    if assignee:
        cards = [c for c in cards if c.get("assignee") == assignee]
    return {"board": board, "ready": cards[:limit]}


def list_cards_by_status(board=None, db_path=None, conn=None, per_status=200,
                         statuses=("triage", "todo", "ready", "running", "blocked", "done")):
    """⚠️ 分桶包在 `columns` 里 —— `kanban_tools` 那边是 `{board, columns:{...}}`。"""
    full = {s: [] for s in statuses}
    for card in _all(board):
        if card["status"] in full:
            full[card["status"]].append(card)
    # `truncated` 不是可选的装饰:座舱靠它判断"这一列还有没有没显示的",
    # 缺了就会把"截断了"显示成"就这些"。
    return {"board": board,
            "columns": {s: rows[:per_status] for s, rows in full.items()},
            "truncated": {s: len(rows) > per_status for s, rows in full.items()}}


def blocked_cards(board=None, db_path=None, limit=200):
    """裸 list —— 这个**本来就是** list(`kanban_tools` 那边 `return out`),别包。"""
    return [c for c in _all(board) if c["status"] == "blocked"][:limit]


def list_for_roles(roles, status="ready", board=None, db_path=None, limit=50):
    wanted = {str(r) for r in (roles or [])}
    out = [c for c in _all(board)
           if c["status"] == status and c.get("assignee") in wanted][:limit]
    return {"board": board, "roles": sorted(wanted), "status": status,
            "count": len(out), "cards": out}


def get(task_id, board=None, db_path=None):
    project, unit = _split(board)
    card = B.get_card(project, unit, task_id)
    if not card:
        # ⚠️ 是 `{"error": …}` 不是 `None` —— `kanban_tools.get` 的契约。调用方普遍写
        #    `get(...)["error"]` / `.get("error")`;返 None 会让它们当场 AttributeError,
        #    而不是走"卡不存在"那条正常分支。
        return {"error": "unknown task %s" % task_id}
    ready = {c.get("id") for c in B.ready_cards(project, unit)}
    out = _brief(card, ready)
    out["board"] = board
    out["sections"] = card.get("sections") or {}
    # `body` 是正文那一段;Hermes 的 `get` 给 body,调用方(card_observation 等)读它。
    out["body"] = (card.get("sections") or {}).get("DESCRIPTION") or None
    # Public ``work_context`` historically promises a ready-to-consume
    # ``context`` string.  When Card authority moved to Backlog, only the raw
    # body survived and this field silently disappeared; unattended Drivers
    # consequently received ``Context: None``.  Rebuild the projection from
    # the same Card file, while retaining the raw fields for structured users.
    out["context"] = _worker_context(out["body"], out["sections"])
    handoffs = _dependency_handoffs(card, board)
    if handoffs:
        out["context"] += "\n\n## Dependency handoffs\n" + handoffs
    return out


def subgraph(root_id, board=None, db_path=None, limit=1000, conn=None):
    """root 的**依赖闭包**(沿 `dependencies[]` 与 `parent_task_id` 向下)。

    与 Hermes 同义:执行卡是 root 的依赖,`task_links` 沿执行流最终汇入 root。
    """
    cards = {c["id"]: c for c in _all(board)}
    if root_id not in cards:
        return {"error": "unknown task %s" % root_id}
    seen, stack, out, links = set(), [root_id], [], []
    depth = {root_id: 0}
    truncated = False
    while stack:
        cid = stack.pop()
        if cid in seen or cid not in cards:
            continue
        if len(out) >= limit:
            truncated = True          # 说清"还有没走完的",别把截断显示成"就这些"
            break
        seen.add(cid)
        card = dict(cards[cid])
        card["depth"] = depth.get(cid, 0)
        out.append(card)
        for dep in (card.get("dependencies") or []):
            links.append({"parent": dep, "child": cid})
            depth.setdefault(dep, depth.get(cid, 0) + 1)
            stack.append(dep)
        for kid in [c["id"] for c in cards.values() if c.get("parent_task_id") == cid]:
            links.append({"parent": cid, "child": kid})
            depth.setdefault(kid, depth.get(cid, 0) + 1)
            stack.append(kid)
    return {"board": board, "root_id": root_id, "cards": out,
            "links": links, "truncated": truncated}


def graph_roots(board=None, db_path=None, limit=50, conn=None):
    """图的 sink:没有被任何卡依赖、也不是任何卡的父 —— 执行图的自然根(ADR 0083)。"""
    cards = _all(board)
    depended = set()
    for c in cards:
        depended.update(c.get("dependencies") or [])
        if c.get("parent_task_id"):
            depended.add(c["parent_task_id"])
    # ⚠️ `roots` 是 **id 列表**,不是卡对象列表(`kanban_tools` 那边 `[row["id"] for …]`)。
    return {"board": board, "roots": [c["id"] for c in cards if c["id"] not in depended][:limit]}


# ⚠️ `board_activity` **不在本模块** —— 它被移到 `kanban_backlog_run`(2026-08-11)。
#
# 附录 B.1 把它归进"卡语义 18 个"是**分类错了**:Hermes 那版整个函数读的是
# `task_events`(`SELECT MAX(created_at) … FROM task_events`),没有一行碰卡表 ——
# 它是彻头彻尾的**事件**函数,属 run 语义。
#
# 曾经在这里放过一版按卡 mtime 算的,它返回 `{last_activity_at: <float mtime>}`,
# 而两个真实消费者读的是 `last_move_at`(ISO 串):
#     `app/adapters/kanban.py:90` → `act.get("last_move_at")`
#     `kernel/boundary/egress.py:205` → `_ts(b.get("last_move_at"))`
# 键名与类型双双对不上 ⇒ 取到 None ⇒ 座舱那一列**静默变空**。正确的那份在
# `kanban_backlog_run.board_activity`,它从 `oc.db` 的 OUTBOX 出,契约与 Hermes 版逐字一致。


def comments_of(task_id, board=None, db_path=None, limit=500, conn=None):
    """Backlog 的 comments 是卡内一节。**空表也是答案** —— 与"这张卡不存在"不同,
    调用方靠 `get()` 判存在性,不靠这里返回空。"""
    project, unit = _split(board)
    card = B.get_card(project, unit, task_id)
    if not card:
        return []
    text = (card.get("sections") or {}).get("COMMENTS") or ""
    # 键与 `kanban_tools.comments_of` 一致(id/card/author/body/created_at)。
    # `id`/`author`/`created_at` 给 None —— markdown 里没有这三样,**给 None 不给假值**:
    # 编一个 author="claude-code" 会让调用方以为它知道是谁写的。
    return [{"id": None, "card": task_id, "author": None,
             "body": ln.strip(), "created_at": None}
            for ln in text.splitlines() if ln.strip()][:limit]


def comments_since(since, board=None, db_path=None, limit=500):
    """⛔ **不实现。** 它按 wall-clock 游标读全板评论,是**外环 reconcile 的消费游标**
    —— 那属于 run 语义(事件/游标 → `oc.db`),不属于卡语义。放在这里会造出第二套
    事件源。调用方应改读 `oc.db` 的 OUTBOX。"""
    raise NotImplementedError(
        "comments_since 是 run 语义(reconcile 游标),归 oc.db 的 OUTBOX,不在卡语义后端")


# ── 写 ───────────────────────────────────────────────────────────────────────
#
# ⚠️ 这里的写**不含定序**。定序是调用方的责任:先 `work_lease.acquire`/`verify`,
#    再调这里(法则 2:租约是锁,文件是内容)。facade 不自己拿租约 —— 那会让
#    "谁在定序"这件事散到两个地方。

# 建卡者标记。**它是 saga 的幂等锚,不是装饰。**
#
# `workitem_service.bind_root` 是一个带崩溃恢复的 saga:建 root 卡 → 写 manifest 绑定。
# 崩在两步之间时,重试要先问「我是不是已经建过了」—— 靠的就是这个标记
# (`oc-workitem:<id>`)。Hermes 把它存在 `tasks.created_by` 列上;
# **Backlog 没有这一列**,`task create` 也不接受自定义 frontmatter。
#
# 所以落在**正文**里(正文是我们自己写的,一定回得来)。少了它的后果不是"少个字段",
# 是**崩溃重试会建出第二张 root 卡** —— 而那是静默的:两张卡都合法,只是活分叉了。
_MARKER = "<!-- oc:created_by="


def _marked_body(body, created_by):
    marker = str(created_by or "").strip()
    if not marker:
        return body
    return "%s%s -->\n\n%s" % (_MARKER, marker, body or "")


def created_by_of(card):
    """从卡正文里取回建卡者标记;没有则 None。与 `_marked_body` 成对,别各写各的。"""
    text = (card.get("sections") or {}).get("DESCRIPTION") or ""
    if _MARKER not in text:
        return None
    rest = text.split(_MARKER, 1)[1]
    return rest.split("-->", 1)[0].strip() or None


def create(title, assignee=None, body=None, board=None, db_path=None, skills=None,
           created_by=None, idempotency_key=None, triage=False):
    if not str(title or "").strip():
        return {"error": "empty title"}
    project, unit = _split(board)
    res = B.create_card(project, unit, title, body=_marked_body(body, created_by),
                        assignee=assignee)
    if not res.get("ok"):
        return {"error": res.get("error") or "create failed"}
    if triage and res.get("id"):
        B.edit_card(project, unit, res["id"], status="Triage")
    if res.get("id") and hasattr(B, "annotate"):
        B.annotate(res["id"], skills=list(skills or []), created_by=created_by or "")
    return {"ok": True, "id": res.get("id"), "assignee": assignee,
            "skills": list(skills or []), "created_by": created_by, "board": board,
            "triage": bool(triage)}


def comment(task_id, body, board=None, author="claude-code", db_path=None):
    """⛔ **不实现。** 评论在新模型里被四条边取代:进展 → `NOTES`(原生 append)、
    发现 → `FINDING`(append-only)。留一条既不是进展也不是发现的自由文本流,
    等于把"卡上的话该放哪"这个刚被回答的问题重新打开。"""
    raise NotImplementedError(
        "comment 已被四条边取代:进展走 card_mailbox.write_notes,发现走 append_finding")


def reassign(task_id, assignee, expected_run_id=None, board=None, db_path=None):
    """⚠️ **running 卡拒改** —— 与 `kanban_tools.reassign` 同一条判据:在飞的手仍持着那个
    run,改 assignee 只改标签不改所有权,会造出一张「看起来归 A、实际 B 在跑」的卡。
    要换人先 cancel 或等它停。
    """
    who = str(assignee or "").strip()
    if not who:
        return {"ok": False, "error": "empty assignee"}
    project, unit = _split(board)
    before = get(task_id, board=board)
    if before.get("error"):
        return {"ok": False, "error": before["error"]}
    if before.get("status") == "running":
        return {"ok": False, "status": "running",
                "reason": "running 卡不改指派 —— 在飞的手仍持着这个 run,改了会造出"
                          "「看起来归 A、实际 B 在跑」的卡;先 cancel 或等它停"}
    res = B.edit_card(project, unit, task_id, assignee=who)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}
    return {"ok": True, "assignee": who, "previous": before.get("assignee"),
            "status": before.get("status")}


# ⛔ 卡级 priority 退役于 2026-08-11(ADR 0112)——`set_priority` · `_PRIORITY_RANGE` ·
#    `_PRIO_TO_BACKLOG` · `_PRIO_FROM_BACKLOG` · `_priority_int` 与 `_brief` 里那个字段全删。
#
# 判据(逐条实测):
#   ① 本模块的 `ready_cards` / `awaiting_hand` / `list_cards` **没有一处按 priority 排序**
#      —— Hermes 版的 `ORDER BY priority DESC` 没有被继承。写了没人读。
#   ② 座舱**故意不渲染它**(`cockpit/web/src/board-scope.ts` 原话:「刻意不引入一个带
#      可选 `priority` 的宽类型……将来谁渲染 `card.priority` 会顺利通过编译、然后对图
#      来源的卡一律渲染空白」)。
#   ③ 真正在排序的那根轴在**上一层**:`workItemPriority(labels) = impact*4 + urgency`
#      (`cockpit/web/src/work-item-labels.ts`),座舱按它排。卡这一层是重复概念。
#   ④ 顺带消掉那笔烂账:Backlog 只有 High/Medium/Low **三档**,OC 是 0–5,映射**有损**
#      (`2 → high → 读回 1`)。原注释自陈「有损是上游数据模型的事实,该被记录和上报」——
#      **它确实被记录了,只是记在一个没人读的字段上**。退掉它,烂账随之消失。
#
# ⚠️ Backlog 卡上**原生的** `priority` frontmatter 不受影响(人在 Backlog UI/CLI 里
#    照样能设),OC 只是不再解析、不再写、不再出境。`backlog_backend.STABLE_FIELDS`
#    同步去掉它 —— 解析一个没有消费者的字段只会让下次有人以为它还在被用。


def set_status(task_id, oc_status, board=None):
    """OC 词汇 → Backlog 词汇再落盘。`ready` 映到 `To Do` —— **ready 是算出来的**,
    存一个 "Ready" 会让存的和算的打架。"""
    project, unit = _split(board)
    mapped = _OC_TO_BACKLOG.get(str(oc_status).lower())
    if not mapped:
        return {"ok": False, "error": "未知状态 %r(OC 闭集:%s)" % (oc_status, sorted(_OC_TO_BACKLOG))}
    return B.edit_card(project, unit, task_id, status=mapped)


__all__ = ["register_outbox_signals", "board_known", "known_boards", "boards",
           "ensure_board", "list_cards", "list_ready", "list_cards_by_status",
           "blocked_cards", "list_for_roles", "get", "subgraph", "graph_roots",
           "comments_of", "comments_since", "created_by_of", "create", "comment",
           "reassign", "set_status"]
