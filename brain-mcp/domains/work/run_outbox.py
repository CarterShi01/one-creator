"""run_outbox — run 语义的事件面,落 `oc.db`(ADR 0008 表 A · ADR 0110 阶段 D)。

## 为什么这个模块必须存在

换看板之前,`kanban_tools` 那句注释是成立的:

    「task_events 本就是 append-only 事件日志,**直接当 outbox**」

那是**借** Hermes 的表当事件流。卡搬到 Backlog 之后借不成了 —— **Backlog 没有事件概念**
(它的 CLI 只有 create/list/edit/view/archive/complete/demote,markdown 卡里也没有事件段)。
如果不给事件流一个新落点,新落在 Backlog 的卡在 Hermes 里**一条事件都没有**,于是
`board_digest` 的 `recent_events` 恒为空、`card_observation` 的 `cursor` 恒为 `None` ——
**不报错,但静默失真**,而 `board_digest` 的用途恰恰是「每轮从 board 刷新,不信对话记忆里的
旧看板」(ADR 0009)。那会让它每轮刷出一片空白还显得一切正常。

所以事件流跟着定序一起搬进 `oc.db`:**卡在 Backlog(内容),定序与事件在 `oc.db`(真相)。**

## 与 Hermes 版的三处结构差别(移植时最容易踩的)

1. **一律带 `board`。** Hermes 是一块板一个 SQLite 文件,「board-wide 读」= 整个文件,
   SQL 里没有 board 谓词;`oc.db` 是全局一个库,不带 board 过滤就会把别的板、
   乃至**别的项目**的事件串给调用方。
2. **`id` 是全局序号,不是每板序号。** 游标只在**同一块板内**可比,跨板比较无意义。
   (Hermes 那边每个文件各自从 1 开始,跨板比较同样无意义 —— 语义一致,来源不同。)
3. **run 的权威是租约,不是卡上的 `current_run_id`。** Backlog 卡上没有这个字段,
   也**不应该**有:那是运行期事实,写进 markdown 就会与 `oc.db` 打架(法则 2)。
   故 `check_run` 改问 `work_lease`。

## 边界:本模块只管**事件与 run**,一个字都不碰卡

写卡是 `backlog_backend` 的活。两边的顺序永远是**先这里、后卡**(法则 2:先拿租约再写文件)。
"""
import json
import os
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = _HERE
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402

import oc_store  # noqa: E402

# 与 `kanban_tools` 逐字相同的两个闭集 —— 换后端不是改词汇表的时机。
OUTBOX_KINDS = {"status", "done", "fail", "blocked", "discovery", "note"}
SIGNAL_KINDS = {"done", "blocked", "failed"}


def _conn():
    override = os.environ.get("OC_LEASE_DB")
    return oc_store.connect_closing(
        os.path.abspath(os.path.expanduser(override)) if override else None)


def _now():
    """ISO-8601 UTC,秒精度 —— 与 `record` 表的 `at` 同形状,便于两张表按时间对齐。"""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _board(board):
    """board 一律规整成字符串。**空 board 直接抛,不兜底成 ''。**

    兜底成 `''` 会把「忘了传 board」变成「写进一块名叫空字符串的板」,
    而那块板的事件永远读不回来(读的时候总会带真 board)—— 静默丢事件。
    """
    text = str(board or "").strip()
    if not text:
        raise ValueError("run_outbox 的每次读写都必须带 board(oc.db 是全局库,不带就会串板)")
    return text


def _row(r):
    try:
        payload = json.loads(r["payload"]) if r["payload"] else None
    except Exception:  # noqa: BLE001 — 一条坏 payload 不该让整次读崩掉
        payload = None
    return {"id": r["id"], "card": r["card_id"], "kind": r["kind"],
            "payload": payload, "created_at": r["created_at"]}


# ── 写 ───────────────────────────────────────────────────────────────────────

def append(board, card_id, kind, payload=None, run_id=None):
    """追加一条事件,返回其 `id`。**append-only,不改不删。**

    存在性检查**不在这里做** —— 卡在 Backlog,查它要起进程/读文件,放进本函数就等于
    每条事件多一次 IO,且仍然挡不住 TOCTOU(检查完到写入之间卡可能被归档)。
    调用方(`kanban_tools`)在它那一层判存在性,与 Hermes 版的分工一致。
    """
    board = _board(board)
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO run_event(board, card_id, kind, payload, run_id, created_at) "
            "VALUES(?,?,?,?,?,?)",
            (board, str(card_id), str(kind),
             json.dumps(payload, ensure_ascii=False) if payload else None,
             (str(run_id) if run_id is not None else None), _now()))
        return int(cur.lastrowid)


def emit(board, card_id, kind, payload=None, by=None, crosses=None, suggest_role=None,
         target_project=None, idempotency_key=None, run_id=None):
    """内环 OUTBOX 上报。语义与 `kanban_tools.emit_event` 逐字对齐,含幂等。

    幂等的判据与旧实现相同:**同一张卡上**出现过同 `idempotency_key` 就 no-op。
    ⚠️ 幂等查询与插入放在**同一个连接、同一个隐式事务**里 —— 分两次开连接会留一个
    TOCTOU 窗口,两次并发重发就都判"没发过"、各写一条。
    """
    if kind not in OUTBOX_KINDS:
        return {"error": "kind must be one of %s" % sorted(OUTBOX_KINDS)}
    board = _board(board)
    pl = dict(payload or {})
    for key, value in (("by", by), ("crosses", crosses), ("suggest_role", suggest_role),
                       ("target_project", target_project),
                       ("idempotency_key", idempotency_key)):
        if value is not None:
            pl[key] = value
    with _conn() as conn:
        if idempotency_key:
            for r in conn.execute(
                    "SELECT id, payload FROM run_event WHERE board=? AND card_id=? "
                    "ORDER BY id DESC", (board, str(card_id))).fetchall():
                try:
                    old = json.loads(r["payload"]) if r["payload"] else {}
                except Exception:  # noqa: BLE001
                    continue
                if (old or {}).get("idempotency_key") == idempotency_key:
                    return {"ok": True, "event_id": r["id"], "kind": kind, "dedup": True}
        cur = conn.execute(
            "INSERT INTO run_event(board, card_id, kind, payload, run_id, created_at) "
            "VALUES(?,?,?,?,?,?)",
            (board, str(card_id), str(kind), json.dumps(pl, ensure_ascii=False) if pl else None,
             (str(run_id) if run_id is not None else None), _now()))
        eid = int(cur.lastrowid)
    return {"ok": True, "event_id": eid, "kind": kind, "run_id": run_id}


def signal(board, card_id, run_id, sig, result=None, summary=None, reason=None,
           by="claude-code"):
    """外部手 → bridge 的信号。语义与 `kanban_tools.signal` 逐字对齐。

    `result` vs `summary` 的分工原样保留(别混):`result` 是这张卡的交付物/结论,
    `summary` 是**给下游子卡的交接**。旧实现的那段注释解释了为什么两个通道都要有。
    """
    if sig not in SIGNAL_KINDS:
        return {"error": "sig must be one of %s" % sorted(SIGNAL_KINDS)}
    payload = {"sig": sig, "run_id": run_id, "by": by}
    for key, value in (("result", result), ("summary", summary), ("reason", reason)):
        if value is not None:
            payload[key] = value
    append(board, card_id, "signal", payload, run_id=run_id)
    return {"ok": True, "card": card_id, "run_id": run_id, "sig": sig}


def read_signal(board, card_id, run_id):
    """取 `(card, run_id)` 最新的一条 signal,没有则 None。**run-scoped**:只认本 run 的。"""
    board = _board(board)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT payload FROM run_event WHERE board=? AND card_id=? AND kind='signal' "
            "ORDER BY id DESC", (board, str(card_id))).fetchall()
    for r in rows:
        try:
            pl = json.loads(r["payload"]) if r["payload"] else None
        except Exception:  # noqa: BLE001
            continue
        if pl and str(pl.get("run_id")) == str(run_id):
            return pl
    return None


# ── 读 ───────────────────────────────────────────────────────────────────────

def events_since(board, since_id=0, limit=500, kinds=None):
    """id > `since_id`,oldest-first。外环 reconcile 的消费游标。

    ⚠️ `kinds` 过滤放在 **SQL 之后**(与旧实现一致):`limit` 先切窗口、再按 kind 筛,
    所以传了 `kinds` 时返回条数可能少于 `limit`。**这不是 bug,是游标语义** ——
    游标要能单调推进,不能因为过滤而跳过中间那些不匹配的 id。
    """
    board = _board(board)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, card_id, kind, payload, created_at FROM run_event "
            "WHERE board=? AND id > ? ORDER BY id ASC LIMIT ?",
            (board, int(since_id), int(limit))).fetchall()
    return [_row(r) for r in rows if not kinds or r["kind"] in kinds]


def events_after(board, since, limit=500, kinds=None):
    """按墙钟读:`created_at` 严格晚于 `since`。"""
    board = _board(board)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, card_id, kind, payload, created_at FROM run_event "
            "WHERE board=? AND created_at > ? ORDER BY created_at ASC, id ASC LIMIT ?",
            (board, str(since or ""), int(limit))).fetchall()
    return [_row(r) for r in rows if not kinds or r["kind"] in kinds]


def latest_event(board, card_id):
    """一张卡最新的一条事件(`card_observation` 的游标),没有则 None。"""
    board = _board(board)
    with _conn() as conn:
        r = conn.execute(
            "SELECT id, card_id, kind, payload, created_at, run_id FROM run_event "
            "WHERE board=? AND card_id=? ORDER BY id DESC LIMIT 1",
            (board, str(card_id))).fetchone()
    if r is None:
        return None
    out = _row(r)
    out["run_id"] = r["run_id"]
    return out


def latest_events(board, card_ids):
    """一次拿多张卡各自最新的事件 → `{card_id: event}`。

    给 `active_runs` 用。逐卡查是 N+1,板一大就是几百次往返 —— 与
    `egress.py` 对 `work_lease.held_map` 的判断同一条理由。
    """
    board = _board(board)
    ids = [str(c) for c in (card_ids or [])]
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT e.id, e.card_id, e.kind, e.payload, e.created_at FROM run_event e "
            "JOIN (SELECT card_id, MAX(id) AS id FROM run_event "
            "      WHERE board=? AND card_id IN (%s) GROUP BY card_id) latest "
            "ON latest.id = e.id" % marks, (board, *ids)).fetchall()
    return {r["card_id"]: _row(r) for r in rows}


def latest_signals(board, card_ids):
    """一次拿多张卡各自最新的一条 signal → ``{card_id: event}``。

    下游 completion sink 只需要它的直接依赖交接。不能用
    ``events_since(..., limit=N)`` 从事件流头部扫：大板超过 N 条事件后，最新交接会
    被窗口截掉。这里在 SQL 内按 card 收窄，再从 newest-first 结果中各取第一条。
    """
    board = _board(board)
    ids = [str(c) for c in (card_ids or [])]
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, card_id, kind, payload, created_at FROM run_event "
            "WHERE board=? AND kind='signal' AND card_id IN (%s) ORDER BY id DESC" % marks,
            (board, *ids)).fetchall()
    out = {}
    for row in rows:
        card_id = str(row["card_id"])
        if card_id not in out:
            out[card_id] = _row(row)
    return out


def board_activity(board):
    """一块板的时间维度摘要:`{last_move_at, oldest_blocked_at, event_count}`。

    空板 → 时间字段为 None(**不是 0、不是今天**:没有事件 ≠ 刚刚动过)。

    ⚠️ 与 Hermes 版有一处**必然**差别:那边的 `oldest_blocked_at` 用
    `JOIN tasks t ON t.id=e.task_id WHERE t.status='blocked'` 关联**当前状态**,
    好把「历史上被 block 过、后来放行了」的卡排除掉。这里没有 `tasks` 表可 join
    (卡在 Backlog),所以只能给出"最老的一条 blocked 事件"。调用方要精确值就得
    自己拿当前 blocked 卡集合来筛 —— 见 `kanban_tools.board_activity` 的做法。
    """
    board = _board(board)
    with _conn() as conn:
        row = conn.execute(
            "SELECT MAX(created_at) AS last_move, COUNT(*) AS n FROM run_event WHERE board=?",
            (board,)).fetchone()
        oldest = conn.execute(
            "SELECT MIN(created_at) AS oldest FROM run_event "
            "WHERE board=? AND kind='blocked'", (board,)).fetchone()
    return {"board": board,
            "last_move_at": (row["last_move"] if row else None),
            "oldest_blocked_at": (oldest["oldest"] if oldest else None),
            "event_count": int(row["n"]) if row and row["n"] is not None else 0}


def blocked_since(board, card_ids):
    """给定卡集合各自**最老的一条 blocked 事件**时间 → `{card_id: created_at}`。

    这是上面那处差别的补丁:调用方把"当前仍 blocked 的卡"喂进来,就能算出与
    Hermes 版等价的 `oldest_blocked_at`,而不必把 tasks 表也搬过来。
    """
    board = _board(board)
    ids = [str(c) for c in (card_ids or [])]
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT card_id, MIN(created_at) AS at FROM run_event "
            "WHERE board=? AND kind='blocked' AND card_id IN (%s) GROUP BY card_id" % marks,
            (board, *ids)).fetchall()
    return {r["card_id"]: r["at"] for r in rows}


def closed_runs(board, limit=2000):
    """已关闭的执行 attempt —— Records 投影的确定性来源。

    ⚠️ **这一条与 Hermes 版不是同构的,读之前先知道差在哪。** Hermes 有一张
    `task_runs` 表按 attempt 记 `profile/outcome/ended_at`;`oc.db` 没有那张表,
    我们**不为它新造一张** —— attempt 的开始已经由租约记着,结束由终态事件记着,
    再开一张就是第三套 run 真相(交接单 §8 最忌讳的形状)。

    所以这里从 OUTBOX 的**终态事件**(`done`/`fail`)派生:一条终态事件 = 一次
    已结束的 attempt。`profile` 给 None —— 它是 Hermes worker 的概念,新执行面没有。
    """
    board = _board(board)
    maximum = max(1, min(int(limit), 5000))
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, card_id, kind, run_id, created_at, payload FROM run_event "
            "WHERE board=? AND kind IN ('done','fail') "
            "ORDER BY id DESC LIMIT ?", (board, maximum)).fetchall()
    out = []
    for r in reversed(rows):
        try:
            pl = json.loads(r["payload"]) if r["payload"] else {}
        except Exception:  # noqa: BLE001
            pl = {}
        out.append({"board": board,
                    "run_id": r["run_id"],
                    "card_id": r["card_id"],
                    "profile": None,
                    "outcome": ("done" if r["kind"] == "done" else "fail"),
                    "ended_at": r["created_at"],
                    "created_by": (pl or {}).get("by")})
    return {"board": board, "runs": out}
