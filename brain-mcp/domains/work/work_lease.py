"""work_lease — work_next 的乐观领取租约(F2 修复,2026-07-14 Mode B 实测:两手并发
work_next 各自把同批卡完整重做一遍——数据层有 run-id 守卫不会脏,但执行层算力全浪费)。

机制:work_next 首次把某卡端给一只手时对该卡记一条租约(`oc.db` 事务写);租约
有效期内(默认 45min,OC_WORK_LEASE_SECS 覆盖)其他 work_next 调用者看到它在
`leased`(已被别手领取中)而非 `awaiting` —— 第二只手当场知道"有人在做",不再重复劳动。

设计边界(有意为之):
- 这是**建议性乐观锁**,不是强一致 claim——bridge 仍是 run 的唯一持有者(ADR 0010 不动);
  租约只影响 work_next 的**呈现**,不写 board、不碰原生状态机。
- TTL 过期自动回到 awaiting(手挂了不永久卡死);work_signal 任何终态即时释放。
- 存储(ADR 0097 W3):`oc.db` 的 `work_lease` 表,`(board, card_id)` 为键,**不导出**
  (瞬时、带 TTL——恢复一个过期的租约比没有更糟,见 `docs/design/runtime-storage-plane.md` §4)。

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

TTL = int(os.environ.get("OC_WORK_LEASE_SECS", "2700"))   # 45min:S2 实测单卡执行 9min+,留裕量


def _conn():
    override = os.environ.get("OC_LEASE_DB")
    return oc_store.connect_closing(os.path.abspath(os.path.expanduser(override)) if override else None)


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
            with oc_store.txn(conn):
                # 过期的先淘汰 —— 与旧实现 `_read()` 时过滤 TTL 是同一时机(读入时清)。
                conn.execute(
                    "DELETE FROM work_lease WHERE board=? AND acquired_at < ?",
                    (board_key, now - TTL))
                for card in cards:
                    tid = card.get("id")
                    if not tid:
                        fresh.append(card)
                        continue
                    row = conn.execute(
                        "SELECT holder, acquired_at FROM work_lease WHERE board=? AND card_id=?",
                        (board_key, tid)).fetchone()
                    if row is None:
                        conn.execute(
                            "INSERT INTO work_lease(board, card_id, holder, run_id, acquired_at, expires_at)"
                            " VALUES (?,?,?,?,?,?)",
                            (board_key, tid, me, None, now, now + TTL))
                        fresh.append(card)
                    elif me != "?" and row["holder"] == me:
                        # ★ 是我自己没做完的活 —— 续租并当 fresh 端回去。
                        #   这正是原注释里那条"同一只手断线重连后自己的卡也显示 leased"的缺陷,
                        #   W1 给了手稳定身份之后才修得掉。
                        conn.execute(
                            "UPDATE work_lease SET acquired_at=?, expires_at=?"
                            " WHERE board=? AND card_id=?",
                            (now, now + TTL, board_key, tid))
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


def release(board, task_id):
    """work_signal 终态(done/blocked/failed)即时释放;失败静默(TTL 兜底)。"""
    try:
        with _conn() as conn:
            with oc_store.txn(conn):
                conn.execute(
                    "DELETE FROM work_lease WHERE board=? AND card_id=?",
                    (str(board or ""), task_id))
    except Exception:  # noqa: BLE001
        pass
