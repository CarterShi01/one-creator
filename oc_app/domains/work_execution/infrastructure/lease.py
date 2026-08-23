"""work_lease — work_next 的乐观领取租约(F2 修复,2026-07-14 Mode B 实测:两手并发
work_next 各自把同批卡完整重做一遍——数据层有 run-id 守卫不会脏,但执行层算力全浪费)。

机制:work_next 首次把某卡端给一只手时对该卡记一条租约(`oc.db` 事务写);租约
有效期内(默认 45min,OC_WORK_LEASE_SECS 覆盖)其他 work_next 调用者看到它在
`leased`(已被别手领取中)而非 `awaiting` —— 第二只手当场知道"有人在做",不再重复劳动。

设计边界(**2026-08-11 起分两层,读的时候别混**):

- **呈现层**(`split_and_acquire` / `split_and_acquire_multi`)——**建议性乐观锁**:
  只影响 work_next 的呈现,不写 board、不碰 Card 状态机。
- **权威层**(`acquire` / `verify` / `held_by`,S3-2 新增)——**没有租约就不许写**。
  它是所有 Hand 共用的 run 定序点，与 Provider 类型无关。

★ **事务实现一行没改**:同一张表、同一段 `BEGIN IMMEDIATE`、同样的 TTL 与 holder 语义。
  变的只是**授权语义** —— 选型档 §5.1 那句「改归属,不是造轮子」指的正是这件事。
  `run_id` 从此必须写(此前恒 NULL):权威 claim 必须把租约绑到一次具体的 run 上,
  否则"迟到的 complete"无从拒绝。
- TTL 过期自动回到 awaiting(手挂了不永久卡死);work_signal 任何终态即时释放。
- 存储(ADR 0097 W3):中央 `oc.db` 的 `work_lease` 表,
  `(owner_ref, board, card_id)` 为键,**不导出**
  (瞬时、带 TTL——恢复一个过期的租约比没有更糟,见 `docs/design/1-storage/storage.md` §4)。

## 2026-08-04(实施计划 W3)三处改动

### ① 租约带 **holder 身份**

原注释写着「租约无持有者身份(手侧无稳定 identity):同一只手断线重连后自己的卡也会显示
leased……leased ≠ 禁止,是"先想想是不是你的"」。**W1 之后手有稳定身份了**
(token → user,见 `kernel/boundary/admission.py`),那条缺陷可以真的修掉:同一 holder 再来,
自己的租约**不算 leased**,续租后直接接着做。

### ② 跨用户抢单**不靠这里挡**

租约是**同一用户多台手之间**的防重复,它从来挡不住跨用户 —— 建议性锁挡不住任何事。
跨用户由 `work_api.work_next` 的**派发闸**结构性消除(别人的卡根本不出现在你的响应里)。
两者是纵深,不是替代:少了派发闸,租约挡不住;少了租约,同一个人的两台机器会重复劳动。

### ③ fail-safe 方向**反转**(必须读懂再改)

原代码:`except: return list(cards), []` —— 注释写「宁可重复劳动,不可漏派」。
**那个取舍在单用户下是对的**:最坏结果是自己的两台机器做了同一件事,浪费算力而已。

多用户下它反了。租约**不可用**时把**所有卡**当 fresh 全派出去,意味着
**别人的卡可能被派给你** —— 而这不会报错,只会安静地串台。

所以现在:异常 → **一张都不派**(`([], [])`)。判据变了:
宁可漏派(有人会喊"我的活怎么没来"),不可派错人(没人会喊,直到数据串了)。

⚠️ 这条**别按"修 bug"改回去**。它是一次有署名的取舍反转,不是遗漏。

### ④(ADR 0097 W3 追加)存储从"按板一个 JSON 文件"换成共享 `oc.db` 一张表

`(board, card_id)` 是表的主键,语义与"文件按板分片"逐字等价 —— 换存储没有改变
"一块板一份租约命名空间"这个事实,只是命名空间现在由主键前缀表达而不是目录路径。

**fail-closed 的粒度也跟着变粗一点,这是已知代价**:改造前一块板的 JSON 文件坏了不
影响别的板;现在所有板共享一个 `oc.db` 连接,DB 层的问题(如磁盘满)会同时命中全部板。
`split_and_acquire` 整段仍包在 `except Exception` 里 —— 见 ③,行为不变:**不可用时一张都不派**,
只是"不可用"的触发面从"单个文件"变成了"一个连接"。
"""
import os
import secrets
import time
from contextlib import contextmanager

from oc_app.persistence.object_db import connect, immediate_transaction


TTL = int(os.environ.get("OC_WORK_LEASE_SECS", "2700"))   # 45min:S2 实测单卡执行 9min+,留裕量


@contextmanager
def _conn():
    override = os.environ.get("OC_LEASE_DB")
    connection = connect(os.path.abspath(os.path.expanduser(override)) if override else None)
    try:
        yield connection
    finally:
        connection.close()


def _owner_ref(value=None):
    text = str(value or "anonymous").strip().lower()
    return text if text.startswith("principal://") else "principal://%s" % text


def holder_key(holder):
    """`{"user":…, "hand":…}` → 稳定字符串。无身份 → `"?"`(旧行为)。

    ★ 用 `user/hand` 而不是只用 hand:同一个人换台机器接着做**是**常见的;
      而两个人的机器碰巧同名(`cc-mac`)也是可能的,只用 hand 会把两个人判成同一个 holder。
    """
    if isinstance(holder, dict):
        user = str(holder.get("user") or "").strip()
        hand = str(holder.get("hand") or "").strip()
        key = "%s/%s" % (user or "?", hand or "?")
        return key if key != "?/?" else "?"
    text = str(holder or "").strip()
    return text or "?"


def split_and_acquire(board, cards, holder=None):
    """cards(awaiting_hand 的 awaiting 列表)→ (fresh, leased)。

    fresh  = 本次调用者可以做的卡(新领到租约的 + 本来就是自己持有的);
    leased = 租约仍鲜活**且属于别的 holder**的卡。

    ★ fail-closed:任何异常 → `([], [])`。见模块 docstring §③,**别改回全派**。
    整段在一个 `BEGIN IMMEDIATE` 事务里做完(过期淘汰 + 判定 + 续租/新领),
    与旧实现"读整个文件→改内存 dict→原子替换整个文件"是同一个原子性等级,
    粒度从"整个板的租约表"细到"这次调用碰到的那些行"。
    """
    try:
        now = time.time()
        me = holder_key(holder)
        board_key = str(board or "")
        fresh, leased = [], []
        with _conn() as conn:
            with immediate_transaction(conn):
                # 过期的先淘汰 —— 与旧实现 `_read()` 时过滤 TTL 是同一时机(读入时清)。
                # ★ 判据走 `expires_at`,不再用 `acquired_at < now - TTL`(S3-2 顺修)。
                #   `expires_at` 这一列 INSERT 时一直在写,却**从没有被读过** —— 旧判据用的是
                #   **当前**的 TTL 去回算,于是改一次 `OC_WORK_LEASE_SECS` 会追溯性地改变
                #   已存在租约的有效期。按写入时钉住的 `expires_at` 判才是那一列存在的理由。
                conn.execute(
                    "DELETE FROM work_lease WHERE owner_ref=? AND board=? AND expires_at < ?",
                    (_owner_ref(), board_key, now))
                for card in cards:
                    tid = card.get("id")
                    if not tid:
                        fresh.append(card)
                        continue
                    row = conn.execute(
                        "SELECT holder,run_id,acquired_at FROM work_lease "
                        "WHERE owner_ref=? AND board=? AND card_id=?",
                        (_owner_ref(), board_key, tid)).fetchone()
                    if row is None:
                        # bridge 退役后，work_next **就是**权威 claim 的入口。旧实现仍沿用
                        # “呈现层租约”写法把 run_id 存成 NULL，结果响应里也只能给 None；
                        # MCP 的 work_signal 因而根本无法被合法调用。
                        # run token 是不透明标识，不是可计算的数。SQLite 本来就用
                        # TEXT 存它，Hand/MCP wire 也一律用带前缀的字符串，避免
                        # JSON/JavaScript 把过去的 63-bit number 舍入后回传成另一次 run。
                        run_id = "run_" + secrets.token_hex(16)
                        conn.execute(
                            "INSERT INTO work_lease(owner_ref,board,card_id,holder,run_id,"
                            "acquired_at,expires_at) VALUES (?,?,?,?,?,?,?)",
                            (_owner_ref(), board_key, tid, me, run_id, now, now + TTL))
                        card["run_id"] = run_id
                        fresh.append(card)
                    elif me != "?" and row["holder"] == me:
                        # ★ 是我自己没做完的活 —— 续租并当 fresh 端回去。
                        #   这正是原注释里那条"同一只手断线重连后自己的卡也显示 leased"的缺陷,
                        #   W1 给了手稳定身份之后才修得掉。
                        conn.execute(
                            "UPDATE work_lease SET acquired_at=?, expires_at=?"
                            " WHERE owner_ref=? AND board=? AND card_id=?",
                            (now, now + TTL, _owner_ref(), board_key, tid))
                        card["run_id"] = str(row["run_id"])
                        fresh.append(card)
                    else:
                        leased.append({**card, "leased_ago_s": int(now - row["acquired_at"])})
        return fresh, leased
    except Exception:  # noqa: BLE001
        # fail-closed(实施计划 W3 §③):租约不可用 → 一张都不派。
        # 旧行为是全派(`return list(cards), []`),那在多用户下会把别人的卡派给你,
        # 且**不报错**。漏派有人会喊,派错人没人会喊。
        return [], []


def split_and_acquire_multi(cards, holder=None, default_board=None):
    """跨板版:按 `card["board"]` 分组,逐板走 `split_and_acquire`,再按原顺序合并。

    ## 为什么不能只改成"一次性全表操作"

    每块板独立起一段事务(`split_and_acquire` 内部各自 `BEGIN IMMEDIATE`),
    而不是把所有板的行揉进一个大事务 —— 一块板的失败(如那块板的 card 数据本身有问题)
    不该拖累别的板,这是从旧实现"按板分文件"继承下来的隔离粒度,存储换了但边界没变。

    ## fail-closed 的粒度也跟着变细(这是好事)

    `split_and_acquire` 异常时**该板**一张不派;别的板照常。
    此前是整次调用一张不派 —— 一块坏板会让所有板的活都领不到。

    没有 `board` 的卡(理论上不该有,`awaiting_hand` 现在恒发)落到 `default_board`,
    保持与改造前逐字节相同的行为。
    """
    grouped = {}
    order = []
    for card in cards or []:
        board = str((card or {}).get("board") or default_board or "")
        if board not in grouped:
            grouped[board] = []
            order.append(board)
        grouped[board].append(card)

    fresh_by_id, leased_all = {}, []
    for board in order:
        fresh, leased = split_and_acquire(board, grouped[board], holder=holder)
        for card in fresh:
            fresh_by_id[id(card)] = card
        leased_all.extend(leased)

    # 按输入顺序还原 —— 分组是实现细节,调用方不该看到卡被按板重排。
    fresh_all = [card for card in (cards or []) if id(card) in fresh_by_id]
    return fresh_all, leased_all


def prioritize_owned_multi(cards, holder=None, default_board=None):
    """Put this holder's still-live leases first without acquiring anything.

    Capacity slicing happens before ``split_and_acquire_multi``.  After a Runner
    restart, an already-running external execution must therefore be moved ahead
    of new candidates *before* that slice, or a busy queue can starve recovery
    while the Runner keeps claiming unrelated new Cards.

    This helper is only ordering, never authority.  A later acquire/verify still
    performs the real fenced decision.  On read failure we preserve input order;
    the acquiring call remains fail-closed independently.
    """
    ordered = list(cards or [])
    try:
        me = holder_key(holder)
        if me == "?" or not ordered:
            return ordered
        now = time.time()
        owned = set()
        with _conn() as conn:
            for card in ordered:
                board = str((card or {}).get("board") or default_board or "")
                card_id = str((card or {}).get("id") or "")
                if not card_id:
                    continue
                row = conn.execute(
                    "SELECT 1 FROM work_lease WHERE owner_ref=? AND board=? AND card_id=?"
                    " AND holder=? AND expires_at>=?",
                    (_owner_ref(), board, card_id, me, now)).fetchone()
                if row is not None:
                    owned.add((board, card_id))
        return sorted(
            ordered,
            key=lambda card: 0 if (
                str((card or {}).get("board") or default_board or ""),
                str((card or {}).get("id") or "")) in owned else 1)
    except Exception:  # noqa: BLE001 -- ordering hint only; acquire remains fail-closed
        return ordered


def owned_keys_multi(cards, holder=None, default_board=None):
    """Return fresh ``(board, card_id)`` leases owned by this exact holder.

    This is a read-only placement hint.  Failure returns an empty set; the
    later claim still performs the authoritative fail-closed transaction.
    """
    try:
        me = holder_key(holder)
        if me == "?":
            return set()
        now, owned = time.time(), set()
        with _conn() as conn:
            for card in cards or []:
                board = str((card or {}).get("board") or default_board or "")
                card_id = str((card or {}).get("id") or "")
                if not card_id:
                    continue
                row = conn.execute(
                    "SELECT 1 FROM work_lease WHERE owner_ref=? AND board=? AND card_id=?"
                    " AND holder=? AND expires_at>=?",
                    (_owner_ref(), board, card_id, me, now)).fetchone()
                if row is not None:
                    owned.add((board, card_id))
        return owned
    except Exception:  # noqa: BLE001 -- authority remains split_and_acquire_multi
        return set()


# ── 权威 claim(S3-2,2026-08-11)────────────────────────────────────────────────
#
# 上面的 `split_and_acquire` 是**呈现层**原语:它回答"work_next 该把哪些卡端给这只手",
# 只影响呈现,不写 board、不碰状态机。
#
# 下面三个是**权威层**原语,回答的是另一个问题:"这只手现在到底能不能动这张卡"。
# 判据从「先想想是不是你的」变成「没有租约就不许写」。
#
# ★ 事务实现一行没改 —— 同一张表、同一段 `BEGIN IMMEDIATE`。变的只是**授权语义**:
#   它们是所有 Hand 共用的 run 定序点，与 Provider 类型无关。
#
# `run_id` 从此**必须写**。此前它恒为 NULL(呈现层不需要它),而权威 claim 必须把
# 租约与一次具体的 run 绑起来 —— 否则"迟到的 complete"无从拒绝:一只崩过的手重连回来
# 说"我做完了",没有 run_id 就分不清它说的是不是当前这一轮。


def acquire(board, card_id, holder, run_id):
    """权威领取一张卡。返回 ``{ok, holder, run_id, reason}``。

    ``ok=True`` 的三种情形:无租约(新领)· 租约已过期(接管)· 本来就是自己持有(续租)。
    ``ok=False`` 只有一种:租约鲜活且属于**别人**。

    ★ **同一 holder 换 run 也算续租**,并把 `run_id` 更新为新的 —— 一只手崩溃后重连、
      起了新 run 继续做同一张卡,是正常路径不是异常。此时旧 run_id 立即失效,
      于是那只手**旧 run 的迟到 complete 会被 `verify` 拒**(正是要的效果)。

    fail-closed:任何异常 → `ok=False`。与 `split_and_acquire` §③ 同向 ——
    领不到有人会喊,领错了没人会喊。
    """
    try:
        now = time.time()
        me = holder_key(holder)
        board_key = str(board or "")
        if not card_id:
            return {"ok": False, "reason": "card_id 缺失"}
        with _conn() as conn:
            with immediate_transaction(conn):
                conn.execute(
                    "DELETE FROM work_lease WHERE owner_ref=? AND board=? AND expires_at < ?",
                    (_owner_ref(), board_key, now))
                row = conn.execute(
                    "SELECT holder,run_id,expires_at FROM work_lease "
                    "WHERE owner_ref=? AND board=? AND card_id=?",
                    (_owner_ref(), board_key, card_id)).fetchone()
                if row is not None and (me == "?" or row["holder"] != me):
                    return {"ok": False, "holder": row["holder"], "run_id": row["run_id"],
                            "reason": "租约由 %s 持有,尚未过期" % row["holder"]}
                if row is None:
                    conn.execute(
                        "INSERT INTO work_lease(owner_ref,board,card_id,holder,run_id,"
                        "acquired_at,expires_at) VALUES (?,?,?,?,?,?,?)",
                        (_owner_ref(), board_key, card_id, me, run_id, now, now + TTL))
                else:
                    conn.execute(
                        "UPDATE work_lease SET run_id=?, acquired_at=?, expires_at=?"
                        " WHERE owner_ref=? AND board=? AND card_id=?",
                        (run_id, now, now + TTL, _owner_ref(), board_key, card_id))
        return {"ok": True, "holder": me, "run_id": run_id,
                "reason": "renewed" if row is not None else "acquired"}
    except Exception as exc:  # noqa: BLE001 — fail-closed,见模块 docstring §③
        return {"ok": False, "reason": "租约不可用(%s)" % type(exc).__name__}


def verify(board, card_id, holder, run_id):
    """写闸:这只手带着这个 run,现在能不能动这张卡?返回 ``{ok, reason}``。

    **每一次写卡之前都要过这里**(法则 2:先拿租约,再写文件)。四种拒绝:

    1. 没有租约 —— 过期了或从没领过
    2. 租约属于别人
    3. 租约属于我,但 `run_id` 对不上 —— **这就是"迟到的 complete"**:
       我崩过、别人接管过、或我自己起了新 run,这一条来自一个已被取代的 run
    4. 租约层不可用 —— fail-closed,不写

    ⚠️ **只读、不续租。** 校验顺手续租会让一只挂死的手靠反复重试把租约永久续下去,
    别的手永远接不了管。续租只在 `acquire` 里发生 —— 那是一个显式的"我要接着做"。
    """
    try:
        now = time.time()
        me = holder_key(holder)
        with _conn() as conn:
            row = conn.execute(
                "SELECT holder,run_id,expires_at FROM work_lease "
                "WHERE owner_ref=? AND board=? AND card_id=?",
                (_owner_ref(), str(board or ""), card_id)).fetchone()
        if row is None:
            return {"ok": False, "reason": "无租约(未领取或已过期)"}
        if float(row["expires_at"] or 0) < now:
            return {"ok": False, "reason": "租约已过期"}
        if me == "?" or row["holder"] != me:
            return {"ok": False, "reason": "租约由 %s 持有" % row["holder"]}
        if str(row["run_id"]) != str(run_id):
            return {"ok": False,
                    "reason": "run 已被取代(租约上是 %s,你带的是 %s)" % (row["run_id"], run_id)}
        return {"ok": True, "reason": "held"}
    except Exception as exc:  # noqa: BLE001 — fail-closed:租约层不可用 → 不许写
        return {"ok": False, "reason": "租约不可用(%s)" % type(exc).__name__}


def renew(board, card_id, holder, run_id):
    """Explicit heartbeat for a running execution.

    Renewal is intentionally separate from :func:`verify`: only an active
    Runner heartbeat may extend TTL.  Holder and run_id must both match, so a
    stale process cannot keep a reclaimed Card alive.
    """
    try:
        now = time.time()
        me = holder_key(holder)
        board_key = str(board or "")
        with _conn() as conn:
            with immediate_transaction(conn):
                row = conn.execute(
                    "SELECT holder, run_id, expires_at FROM work_lease"
                    " WHERE owner_ref=? AND board=? AND card_id=?",
                    (_owner_ref(), board_key, card_id)).fetchone()
                if row is None:
                    return {"ok": False, "reason": "无租约(未领取或已过期)"}
                if float(row["expires_at"] or 0) < now:
                    return {"ok": False, "reason": "租约已过期"}
                if me == "?" or row["holder"] != me:
                    return {"ok": False, "reason": "租约由 %s 持有" % row["holder"]}
                if str(row["run_id"]) != str(run_id):
                    return {"ok": False,
                            "reason": "run 已被取代(租约上是 %s,你带的是 %s)" %
                                      (row["run_id"], run_id)}
                expires_at = now + TTL
                conn.execute(
                    "UPDATE work_lease SET acquired_at=?, expires_at=?"
                    " WHERE owner_ref=? AND board=? AND card_id=?",
                    (now, expires_at, _owner_ref(), board_key, card_id))
        return {"ok": True, "reason": "renewed", "expires_in_s": TTL,
                "expires_at": expires_at}
    except Exception as exc:  # noqa: BLE001 -- heartbeat failure must not grant a lease
        return {"ok": False, "reason": "租约不可用(%s)" % type(exc).__name__}


def held_by(board, card_id):
    """只读投影:这张卡的租约现状 ``{holder, run_id, expires_in_s}``,没有则 None。

    给座舱用(S4f 要在卡上显示 holder 与过期倒计时 —— Backlog 没有 lease 概念,
    这一列只能由这里出)。
    """
    try:
        now = time.time()
        with _conn() as conn:
            row = conn.execute(
                "SELECT holder,run_id,expires_at FROM work_lease "
                "WHERE owner_ref=? AND board=? AND card_id=?",
                (_owner_ref(), str(board or ""), card_id)).fetchone()
        if row is None or float(row["expires_at"] or 0) < now:
            return None
        return {"holder": row["holder"], "run_id": row["run_id"],
                "expires_in_s": int(float(row["expires_at"]) - now)}
    except Exception:  # noqa: BLE001 — 投影读不到就是没有,不崩座舱
        return None


def held_map(board):
    """一块板上**全部**鲜活租约:`{card_id: {holder, run_id, expires_in_s}}`。

    给座舱投影用。**一次查询,不是逐卡查** —— 一块板 200 张卡走 `held_by` 就是 200 次
    往返(N+1),而看板每次刷新都要全量。座舱的成本敏感度在 `adapters/kanban.py:26`
    那条注释里已经吃过一次亏(扫描随历史线性增长),不重复。
    """
    try:
        now = time.time()
        with _conn() as conn:
            rows = conn.execute(
                "SELECT card_id, holder, run_id, expires_at FROM work_lease"
                " WHERE owner_ref=? AND board=? AND expires_at >= ?",
                (_owner_ref(), str(board or ""), now)).fetchall()
        return {r["card_id"]: {"holder": r["holder"], "run_id": r["run_id"],
                               "expires_in_s": int(float(r["expires_at"]) - now)}
                for r in rows}
    except Exception:  # noqa: BLE001 — 投影读不到就是没有,不崩座舱
        return {}


def release(board, task_id):
    """work_signal 终态(done/blocked/failed)即时释放;失败静默(TTL 兜底)。"""
    try:
        with _conn() as conn:
            with immediate_transaction(conn):
                conn.execute(
                    "DELETE FROM work_lease WHERE owner_ref=? AND board=? AND card_id=?",
                    (_owner_ref(), str(board or ""), task_id))
    except Exception:  # noqa: BLE001
        pass


__all__ = ["TTL", "holder_key", "split_and_acquire", "split_and_acquire_multi",
           "prioritize_owned_multi", "owned_keys_multi", "acquire", "verify", "renew",
           "held_by", "held_map", "release"]
