"""kanban_backlog_facade — `kanban_tools` **卡语义**那 18 个函数的 Backlog 实现(S4)。

## 为什么是一个独立模块,而不是直接改 `kanban_tools`

`kanban_tools` 在裸 host 上**根本 import 不了**:`execution_adapter` 模块级就
`kb = hermes_native.kb()`,需要 `hermes_cli`;而那 36 个测试文件正是换后端的回归网。
**在跑不了回归网的机器上改那 41 个函数是盲改。**

所以拆成两步:实现放这里(**可独立测试,不需要 hermes_cli**),`kanban_tools` 那边只留
一行选择。切换因此塌成一次可审可回滚的改动,而不是一次 1160 行的重写。

    # kanban_tools.py 里最终只需要这样一段:
    if os.environ.get("OC_CARD_BACKEND") == "backlog":
        from kanban_backlog_facade import *   # noqa: F403 —— 卡语义 18 个
    # run 语义那 9 个仍走 oc.db;混合那 9 个按两段式改(先 oc.db 判 run,再写卡)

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

## 状态词汇不对齐 A2A(ADR 0109 ⑧)

OC 的 8 个值原样保留。`ready`/`triage` 在 A2A 里没有对应物(A2A 无 DAG),`unknown`
是 OC 的诚实值。对齐点在出境边界(`egress.board_status`),不在这里。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import backlog_backend as B  # noqa: E402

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


def _brief(card, ready_ids):
    return {"id": card.get("id"), "title": card.get("title"),
            "assignee": None, "status": _status_of(card, ready_ids),
            "board": None, "dependencies": card.get("dependencies") or [],
            "parent_task_id": card.get("parent_task_id"),
            "milestone": card.get("milestone"), "ordinal": card.get("ordinal")}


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
    return os.path.isdir(B.tasks_dir(project, unit))


def known_boards():
    """扫中心 Memory 下所有 `<project>/<unit>` 里带 `backlog/tasks` 的。

    ⚠️ Hermes 时代这个函数**随历史线性增长且永不回落**(没有删板原语),
    `workitem_boards.live_boards()` 是为此写的补偿层。新落点下关单 = 整个 unit 目录
    archive,**板会真的消失** —— 那层补偿因此可以拆(见 briefs 附录 A)。
    """
    # 经 `backlog_backend` 的 memory 空间端口拿,不 import memory 域(结构不变量 2)。
    out = []
    for project in B.projects():
        for unit in B.units(project):
            if os.path.isdir(B.tasks_dir(project, unit)):
                out.append("%s/%s" % (project, unit))
    return sorted(out)


def boards():
    known = known_boards()
    return {"boards": known, "current": os.environ.get("HERMES_KANBAN_BOARD") or None}


def list_cards(status=None, board=None, assignee=None, limit=50, db_path=None, conn=None):
    cards = _all(board)
    if status:
        cards = [c for c in cards if c["status"] == status]
    if assignee:
        cards = [c for c in cards if c.get("assignee") == assignee]
    return cards[:limit]


def list_ready(board=None, assignee=None, limit=20, db_path=None):
    return list_cards(status="ready", board=board, assignee=assignee, limit=limit)


def list_cards_by_status(board=None, db_path=None, conn=None, per_status=200,
                         statuses=("triage", "todo", "ready", "running", "blocked", "done")):
    buckets = {s: [] for s in statuses}
    for card in _all(board):
        if card["status"] in buckets and len(buckets[card["status"]]) < per_status:
            buckets[card["status"]].append(card)
    return buckets


def blocked_cards(board=None, db_path=None, limit=200):
    return list_cards(status="blocked", board=board, limit=limit)


def list_for_roles(roles, status="ready", board=None, db_path=None, limit=50):
    wanted = {str(r) for r in (roles or [])}
    return [c for c in list_cards(status=status, board=board, limit=10 ** 6)
            if c.get("assignee") in wanted][:limit]


def get(task_id, board=None, db_path=None):
    project, unit = _split(board)
    card = B.get_card(project, unit, task_id)
    if not card:
        return None
    ready = {c.get("id") for c in B.ready_cards(project, unit)}
    out = _brief(card, ready)
    out["board"] = board
    out["sections"] = card.get("sections") or {}
    return out


def subgraph(root_id, board=None, db_path=None, limit=1000, conn=None):
    """root 的**依赖闭包**(沿 `dependencies[]` 与 `parent_task_id` 向下)。

    与 Hermes 同义:执行卡是 root 的依赖,`task_links` 沿执行流最终汇入 root。
    """
    cards = {c["id"]: c for c in _all(board)}
    seen, stack, out = set(), [root_id], []
    while stack and len(out) < limit:
        cid = stack.pop()
        if cid in seen or cid not in cards:
            continue
        seen.add(cid)
        card = cards[cid]
        out.append(card)
        stack.extend(card.get("dependencies") or [])
        stack.extend(c["id"] for c in cards.values() if c.get("parent_task_id") == cid)
    return out


def graph_roots(board=None, db_path=None, limit=50, conn=None):
    """图的 sink:没有被任何卡依赖、也不是任何卡的父 —— 执行图的自然根(ADR 0083)。"""
    cards = _all(board)
    depended = set()
    for c in cards:
        depended.update(c.get("dependencies") or [])
        if c.get("parent_task_id"):
            depended.add(c["parent_task_id"])
    return [c for c in cards if c["id"] not in depended][:limit]


def board_activity(board=None, db_path=None, conn=None):
    """一块板的时间维度摘要。`last_activity` 从卡的 mtime 取 —— 新后端没有事件表,
    事件是 run 语义那一堆(→ `oc.db`),不在卡语义这一侧。"""
    project, unit = _split(board)
    latest, oldest_blocked = None, None
    for card in B.list_cards(project, unit):
        try:
            mt = os.path.getmtime(card["path"])
        except OSError:
            continue
        latest = mt if latest is None else max(latest, mt)
        if str(card.get("status") or "").lower() == "blocked":
            oldest_blocked = mt if oldest_blocked is None else min(oldest_blocked, mt)
    return {"board": board, "last_activity_at": latest, "oldest_blocked_at": oldest_blocked}


def comments_of(task_id, board=None, db_path=None, limit=500, conn=None):
    """Backlog 的 comments 是卡内一节。**空表也是答案** —— 与"这张卡不存在"不同,
    调用方靠 `get()` 判存在性,不靠这里返回空。"""
    project, unit = _split(board)
    card = B.get_card(project, unit, task_id)
    if not card:
        return []
    text = (card.get("sections") or {}).get("COMMENTS") or ""
    return [{"body": ln.strip(), "created_at": None}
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

def create(title, assignee=None, body=None, board=None, db_path=None, skills=None,
           created_by=None, idempotency_key=None, triage=False):
    project, unit = _split(board)
    res = B.create_card(project, unit, title, body=body, assignee=assignee)
    if res.get("ok") and triage and res.get("id"):
        B.edit_card(project, unit, res["id"], status="Triage")
    return res


def comment(task_id, body, board=None, author="claude-code", db_path=None):
    """⛔ **不实现。** 评论在新模型里被四条边取代:进展 → `NOTES`(原生 append)、
    发现 → `FINDING`(append-only)。留一条既不是进展也不是发现的自由文本流,
    等于把"卡上的话该放哪"这个刚被回答的问题重新打开。"""
    raise NotImplementedError(
        "comment 已被四条边取代:进展走 card_mailbox.write_notes,发现走 append_finding")


def reassign(task_id, assignee, expected_run_id=None, board=None, db_path=None):
    project, unit = _split(board)
    return B.edit_card(project, unit, task_id, assignee=assignee)


def set_priority(task_id, priority, expected_run_id=None, board=None, db_path=None):
    """Backlog 有原生 `priority`;`ordinal` 才是排序键,两者不是一回事,别混。"""
    project, unit = _split(board)
    with B._WRITE_LOCK:
        proc = B._cli(project, unit, ["task", "edit", str(task_id), "--priority", str(priority)])
    return {"ok": proc.returncode == 0,
            "error": "" if proc.returncode == 0 else (proc.stderr or proc.stdout)[-300:]}


def set_status(task_id, oc_status, board=None):
    """OC 词汇 → Backlog 词汇再落盘。`ready` 映到 `To Do` —— **ready 是算出来的**,
    存一个 "Ready" 会让存的和算的打架。"""
    project, unit = _split(board)
    mapped = _OC_TO_BACKLOG.get(str(oc_status).lower())
    if not mapped:
        return {"ok": False, "error": "未知状态 %r(OC 闭集:%s)" % (oc_status, sorted(_OC_TO_BACKLOG))}
    return B.edit_card(project, unit, task_id, status=mapped)
