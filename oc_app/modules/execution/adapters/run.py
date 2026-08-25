"""Execution run state adapter and fenced transition primitives
(ADR 0110 阶段 D)。

## 与 `kanban_backlog_facade` 的分工

| 模块 | 管什么 | 落点 |
|---|---|---|
| `kanban_backlog_facade` | 卡语义 18 个 | Backlog markdown |
| **本模块** | run 语义 9 个 + 混合 9 个 | `oc.db`(`work_lease` 定序 + `run_event` 事件)**+** 卡 |

`kanban_tools` 末尾按 **facade 先、本模块后**的顺序 `import *` —— 顺序是必需的:
`board_activity` 两边都有,而正确的那份是本模块的(见下)。

## 法则 2 在这里的具体落地

每个**写**函数都是同一个两段式,顺序不可换:

    v = LEASE.verify(board, card_id, holder, run_id)   # ① 先在 oc.db 判 run
    if not v["ok"]: return {...拒绝...}
    F.set_status(card_id, "done", board=board)          # ② 再写卡

顺序反了就是并发 bug:先写卡再判租约,等于两只手都可能先把卡写了才发现自己没资格。

⚠️ **`verify` 只读不续租** —— 挂死的手靠反复重试就能永久占住租约,别的手永远接不了管。

## `holder` 为什么进了签名(2026-08-11 创始人裁决)

`LEASE.verify` 需要 `(board, card_id, holder, run_id)`,而 `complete`/`block`/`unblock`/
`cancel` 原签名里只有 `expected_run_id`,**没有 holder**。三个选项里选了「加参数」,判据:

- 写闸必须在**写原语**上。放到上层(`usecases/`)意味着 `kanban_tools` 是一个没有闸的公开
  写口,谁直调谁就绕过定序 —— 那是"靠纪律保证"而不是"靠结构保证",正是交接单 §8
  说最容易踩的那类坑。
- 代价比预估小得多:这四个函数的**非测试调用点一共 8 处**(不是 17 —— 那个数把测试算进去了)。
- 不撞 facade 的签名逐字对齐闸:那道闸只覆盖**卡语义 18 个**(`selftest_kanban_facade`
  的 `CARD_SEMANTICS`),这四个是混合的,不在其中。

**`holder=None` → 拒绝写(fail-closed)。** 不兜底成"匿名持有者":那会让忘了传 holder
静默变成"谁都能写",把刚立起来的定序点废掉。
"""
from . import plan_gateway as B
from . import plan_gateway as F
from . import events as _EVENTS
from . import lease as _LEASE

# ── run 面端口(execution 不直接 import work 域 —— 结构不变量 2)──────────────
#
# 需要的不是 `work_lease` / `run_outbox` 这两个模块,是**「一个定序点」**和
# **「一条事件流」**这两件事。与 `backlog_backend.register_memory_space`、
# `card_mailbox.register_card_backend` 同一形状,接线在 `app/wiring.py`。
_PLANE = {}


def register_run_plane(*, lease=None, outbox=None, external_executor=None, records=None):
    """组装层注入 run 面的四样(见 `app/wiring.py`)。

    `records` **可选** —— 收尾回执写不进去不该拖累已经成功的收尾动作,与
    `workitem_service._write_receipt` 同一条纪律(见 `_write_run_receipt`)。
    """
    _PLANE.update({k: v for k, v in
                   {"lease": lease, "outbox": outbox, "external_executor": external_executor,
                    "records": records}.items()
                   if v is not None})


def _plane(name):
    port = _PLANE.get(name)
    if port is not None:
        return port
    native = {"lease": _LEASE, "outbox": _EVENTS}.get(name)
    if native is not None:
        return native
    raise RuntimeError("WorkExecution runtime port is not configured: %s" % name)


def _lease():
    return _plane("lease")


def _outbox():
    return _plane("outbox")


def _external_executor(role):
    fn = _PLANE.get("external_executor")
    return fn(role) if (fn and role) else None


def _write_run_receipt(board, task_id, holder, outcome):
    """收尾即回执:一次收尾动作(收卡/作废)成功之后,直接写一条 Records(P5)。

    2026-08-12:取代原来 `run_outcomes.sync()` 那套"周期扫描 OUTBOX 再翻译 Hermes 词汇"
    的机制 —— 那套此前已经全量空转(词汇表对不上新 OUTBOX 的 done/fail,时间戳格式也
    对不上,而且触发点已经随 housekeeping 一起退役)。改成在**唯一知道结果的地方**
    直接写,不用翻译表:`complete()`/`cancel()` 写的时候就知道结果是什么,没必要等一趟
    事后扫描再猜。旧 Hermes 词汇里 `blocked` 故意不产生回执(它是可续,不是收尾)——
    这条判据原样保留:本函数只在 `complete`/`cancel` 里调,不在 `block` 里调。

    **回执写不进去不回滚业务写**(与 `workitem_service._write_receipt` 同一条纪律)——
    走到这里时卡已经收尾了,让一次账本写失败倒回去撤销一次已经成立的收尾,代价与收益
    完全不成比例。
    """
    writer = _PLANE.get("records")
    if writer is None:
        return
    try:
        import time
        ref = "kanban://%s/%s" % (board, task_id)
        receipt_id = "run:%s:%s" % (str(board or "").replace("/", ":"), task_id)
        # `cancel` 是接管动作、不要求持有租约(见它的 docstring),所以常常没有 holder ——
        # 落一个通用 actor,总比因为没有 holder 就整条回执不写更诚实。
        writer(receipt_id, "run", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              str(holder) if holder else "system", [ref], outcome, [ref])
    except Exception:  # noqa: BLE001 —— 回执写不进去不该拖累已经成功的收尾
        pass


BRIDGE_SKILL = "external-bridge"
_TERMINAL = frozenset(("done", "archived"))


def _gate(board, card_id, holder, run_id):
    """写闸:四个写函数共用。返回 `None` 表示放行,否则返回**拒绝的 payload**。

    `holder is None` → 直接拒。见模块 docstring:不兜底成匿名持有者。
    """
    if holder is None:
        return {"ok": False, "error": "no-holder",
                "reason": "写卡必须带 holder(定序点在 oc.db 的租约上;"
                          "无 holder 无法判定这只手是否仍持有这张卡)"}
    verdict = _lease().verify(board, card_id, holder, run_id)
    if not verdict.get("ok"):
        # `stale: True` 一律禁止自动重试 —— 吞掉它去重试 = 把并发保护废掉。
        return {"ok": False, "stale": True, "reason": verdict.get("reason")}
    return None


# ── run 语义 9 个 ────────────────────────────────────────────────────────────

def emit_event(card, kind, payload=None, by=None, crosses=None, suggest_role=None,
               target_project=None, idempotency_key=None, run_id=None, board=None,
               db_path=None):
    """内环 OUTBOX 上报 → `oc.db` 的 `run_event`。

    存在性检查在这一层做(与 Hermes 版同分工):卡不在就不投事件,免得事件流里
    躺着一堆指向不存在的卡的记录。
    """
    if F.get(card, board=board).get("error"):
        return {"error": "unknown card %s" % card}
    return _outbox().emit(board, card, kind, payload=payload, by=by, crosses=crosses,
                          suggest_role=suggest_role, target_project=target_project,
                          idempotency_key=idempotency_key, run_id=run_id)


def events_since(since_id=0, board=None, db_path=None, limit=500, kinds=None, conn=None):
    """`conn`/`db_path` 忽略(新后端无"连接"语义,见 ADR 0110 §4-1)。"""
    return _outbox().events_since(board, since_id=since_id, limit=limit, kinds=kinds)


def events_after(since, board=None, db_path=None, limit=500, kinds=None):
    return _outbox().events_after(board, since, limit=limit, kinds=kinds)


def signal(card, run_id, sig, result=None, summary=None, reason=None, by="claude-code",
           board=None, db_path=None):
    """外部手 → bridge 的信号。`result`/`summary` 两个通道的分工原样保留。"""
    if F.get(card, board=board).get("error"):
        return {"error": "unknown card %s" % card}
    return _outbox().signal(board, card, run_id, sig, result=result, summary=summary,
                            reason=reason, by=by)


def read_signal(card, run_id, board=None, db_path=None):
    return _outbox().read_signal(board, card, run_id)


def check_run(task_id, run_id, board=None, db_path=None):
    """外部手的 cooperative-cancel 探针(run-scoped)。

    ⚠️ **判据换了源,语义没换。** Hermes 版问的是卡上的 `current_run_id`;
    Backlog 卡上**没有也不该有**这个字段(运行期事实写进 markdown 会与 `oc.db` 打架)。
    新的权威是租约:租约还在我手上、且 run 对得上 → 继续;否则停手。
    """
    card = F.get(task_id, board=board)
    if card.get("error"):
        return {"alive": False, "reason": "task gone (deleted)"}
    status = card.get("status")
    held = _lease().held_by(board, task_id)
    current = (held or {}).get("run_id")
    alive = bool(status not in _TERMINAL and run_id is not None
                 and current is not None and str(current) == str(run_id))
    return {"alive": alive, "status": status, "current_run_id": current,
            "reason": ("ok — 继续" if alive else
                       "superseded: status=%s, current_run_id=%s≠你的 %s → 停手"
                       % (status, current, run_id))}


def active_runs(board=None, db_path=None, limit=500, conn=None):
    """座舱的只读运行投影源:活跃卡 + run 租约 + 依赖 + 最近真实事件。

    `holder` 的三分类判据与 Hermes 版逐字相同(只按结构事实判,不解释正文):
    blocked → human · running 且外部手/bridge → external · 其余 → system。
    """
    maximum = max(1, min(int(limit), 5000))
    project, unit = F._split(board)
    cards = B.list_cards(project, unit)
    ready = {c["id"] for c in B.ready_cards(project, unit)}

    live = [c for c in cards if F._status_of(c, ready) in ("running", "ready", "blocked")]
    order = {"running": 0, "ready": 1, "blocked": 2}
    live.sort(key=lambda c: order.get(F._status_of(c, ready), 3))
    live = live[:maximum]

    ids = [c["id"] for c in live]
    held = _lease().held_map(board) or {}
    for card in live:
        if card.get("run_id"):
            held.setdefault(card["id"], {"run_id": card.get("run_id"), "holder": "prefect"})
    events = _outbox().latest_events(board, ids)

    unlocks = {}
    for c in cards:
        for dep in (c.get("dependencies") or []):
            unlocks.setdefault(dep, []).append(c["id"])

    out = []
    for c in live:
        status = F._status_of(c, ready)
        skills = c.get("skills") or []
        # ⚠️ 走 `F._assignee` 归一:本函数读的是 `B.list_cards()` 的**原始卡**,
        #    绕过了 facade 的 `_brief`。而 Backlog 的 `assignee` 是**列表**,
        #    直接拿去查角色表永远查不到 —— 于是"外部手"恒判成 system,
        #    座舱的在飞归属静默全错(选测 ⑨ 抓到的正是这个)。
        assignee = F._assignee(c)
        # ★ 「在飞」判据是**租约**,不是卡上的 status(ADR 0110 §⑨)。
        #   Hermes 版只能问 `status == "running"`,因为那边 dispatcher 会把卡置 running;
        #   新执行面没有 dispatcher,一张 `ready` 卡被手领走之后**状态不变**,
        #   变的是它在 `oc.db` 上多了一条租约。照抄旧判据会让座舱的"在飞"永远是空的。
        in_flight = c["id"] in held
        external = in_flight and (BRIDGE_SKILL in skills
                                  or _external_executor(assignee) is not None)
        out.append({
            "board": board,
            "card_id": c["id"],
            "run_id": (held.get(c["id"]) or {}).get("run_id"),
            "title": c.get("title"),
            "assignee": assignee,
            "status": status,
            "holder": ("human" if status == "blocked" else
                       "external" if external else "system"),
            "depends_on": list(c.get("dependencies") or []),
            "unlocks": unlocks.get(c["id"], []),
            "last_event": events.get(c["id"]),
        })
    return {"board": board, "runs": out}


def closed_runs(board=None, db_path=None, limit=2000):
    return _outbox().closed_runs(board, limit=limit)


# ── 混合 9 个 —— 两段式 ──────────────────────────────────────────────────────

def complete(task_id, result, summary=None, expected_run_id=None, board=None, db_path=None,
             holder=None):
    """收卡(→ done)。**迟到的 complete 必须在这里被拒。**

    这是全表调用点最密的一个,也是两段式最要紧的一个:先判租约,再写卡。
    """
    bad = _gate(board, task_id, holder, expected_run_id)
    if bad:
        bad.setdefault("reason", "")
        return {"ok": False, "stale": True,
                "reason": "run superseded — %s(无过期写入)" % bad.get("reason")} \
            if bad.get("stale") else bad
    res = F.set_status(task_id, "done", board=board)
    if res.get("ok"):
        _outbox().emit(board, task_id, "done",
                       payload={"result": result, "summary": summary},
                       run_id=expected_run_id)
        # 终态即时释放租约 —— 不等 TTL 自然过期,别的手才不用干等 45 分钟。
        _lease().release(board, task_id)
        _write_run_receipt(board, task_id, holder, "completed")
    return {"ok": bool(res.get("ok")), **({} if res.get("ok") else {"error": res.get("error")})}


def block(task_id, reason, expected_run_id=None, board=None, db_path=None, holder=None):
    """挂起等人(→ blocked)。守卫与 `complete` 同 —— 不许 block 一个你已经不持有的 run。"""
    bad = _gate(board, task_id, holder, expected_run_id)
    if bad:
        return {"ok": False, "stale": True,
                "reason": "run superseded — block 被租约守卫拒绝(%s)" % bad.get("reason")} \
            if bad.get("stale") else bad
    res = F.set_status(task_id, "blocked", board=board)
    if res.get("ok"):
        _outbox().emit(board, task_id, "blocked", payload={"reason": reason},
                       run_id=expected_run_id)
        # ★ 释放租约。`blocked` 对**卡**不是终态(等人放行),但对**这只手的 run** 是:
        #   它已经交回去了。不放的话卡要干等 45min TTL 才轮得到下一只手,
        #   而 `unblock` 之后本该立刻可领。(旧模型里这一步是 bridge 进程退出隐含完成的。)
        _lease().release(board, task_id)
    return {"ok": bool(res.get("ok")), **({} if res.get("ok") else {"error": res.get("error")})}


def unblock(task_id, reason=None, expected_run_id=None, board=None, db_path=None, holder=None):
    """放行(blocked → 重算 ready)。

    ⚠️ **本函数不自己写 ready。** `ready` 在新后端是**算出来的**(依赖全终态的 To Do),
    存一个 Ready 会让存的和算的打架。所以这里只把卡放回 `To Do`,
    进不进 ready 由 DAG 下次计算时决定 —— 与 Hermes 版"交给 recompute_ready 判"同义。

    守卫:状态必须**仍是** blocked(人读看板到点按钮之间,卡可能已被推走)。

    ⚠️ **不走 `_gate`,是接管动作 —— 同 `cancel` 的道理(实测修复,2026-08-13)**:
    `block()` 进入 blocked 状态时**已经释放了原持有者的租约**("卡在等人,但这只手的 run
    已经交回去了"),所以走到这里永远没有一个仍然鲜活的 `(holder, run_id)` 能通过
    `_gate` 的 `LEASE.verify` —— 之前按 `_gate` 实现,导致 `work_respond` 答完 HITL
    问题、以及座舱 `kanban_unblock` 手动放行两条**唯一的真实调用路径都必然 no-holder
    拒绝**,卡答完/点了放行也永远出不了 blocked。安全性同 cancel:来自状态闸(必须仍是
    blocked,人/答复到达与放行生效之间卡可能已被推走)和"旧持有者的租约早已不在、
    它的迟到写会被 fencing 拒绝",不是靠再验一次根本不存在的租约。
    """
    card = F.get(task_id, board=board)
    if card.get("error"):
        return {"ok": False, "error": "unknown task %s" % task_id}
    if card.get("status") != "blocked":
        return {"ok": False, "stale": True, "status": card.get("status"),
                "reason": "卡现在是 %s,不是 blocked —— 它已经被推走了,不重复放行"
                          % card.get("status")}
    # ★ 只 release,不 acquire——同 cancel 的写法。第一版这里 acquire 了一个 admin 租约
    #   想留痕,结果它一直占着直到 45min TTL 才过期,别的手在那之前完全领不到这张卡
    #   (release 反而没做):放行了个"放不出去"的 bug。留痕交给 `_write_run_receipt`,
    #   不需要真的占一把锁。
    admin_holder = holder or {"user": "system", "hand": "admin"}
    _lease().release(board, task_id)
    _write_run_receipt(board, task_id, admin_holder, "unblocked")
    res = F.set_status(task_id, "todo", board=board)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}
    _outbox().emit(board, task_id, "status",
                   payload={"from": "blocked", "to": "todo", "reason": reason},
                   run_id=expected_run_id)
    after = F.get(task_id, board=board).get("status")
    return {"ok": True, "status": after, "promoted": [],
            "note": ("已放行 → ready，等对应 Hand 领取或 resident trigger 启动" if after == "ready" else
                     "已解阻,当前 %s —— 还有未完成的父卡;依赖满足后自动进 ready" % after)}


def cancel(task_id, board=None, db_path=None, holder=None):
    """作废一张卡(→ archived):关掉它的 run,于是在飞外部手的晚到完成会撞守卫弹回。

    ⚠️ **cancel 不走 `_gate`。** 它是**接管**动作(创始人/座舱把一张别人在跑的卡撤掉),
    要求"你得先持有这张卡"就等于永远撤不掉一只挂死的手 —— 那正是 cancel 存在的理由。
    它的安全性来自别处:释放租约之后,原持有者的 `verify` 必然失败,写不进来。
    """
    # ⚠️ 走 `archive` 不是 `set_status("archived")` —— `archived` 不是状态,是**位置**
    #    (ADR 0110 §4-3:它是"在归档目录里")。OC 的状态闭集里根本没有它。
    project, unit = F._split(board)
    res = B.archive_card(project, unit, task_id)
    if not res.get("ok"):
        return {"ok": False, "note": "卡不存在或已 archived", "error": res.get("error")}
    _lease().release(board, task_id)          # 关 run:等价于 current_run_id → NULL
    _outbox().emit(board, task_id, "status", payload={"to": "archived", "by": "cancel"})
    _write_run_receipt(board, task_id, holder, "canceled")
    return {"ok": True,
            "note": "已 supersede(archived);run 关闭,过期完成将被拒。外部手靠 check_run 自停。"}


def card_observation(task_id, board=None, db_path=None, conn=None):
    """一张卡 + 它最新的事件游标。卡那半读 Backlog,事件那半读 `oc.db`。"""
    card = F.get(task_id, board=board)
    if card.get("error"):
        return {"error": "unknown task %s" % task_id}
    event = _outbox().latest_event(board, task_id)
    held = _lease().held_by(board, task_id) or {}
    current_run_id = held.get("run_id") or card.get("run_id")
    return {
        "board": board,
        "card": {"id": card.get("id"), "title": card.get("title"),
                 "body": card.get("body"), "assignee": card.get("assignee"),
                 "status": card.get("status"),
                 "created_by": card.get("created_by"),
                 "run_id": current_run_id, "result": card.get("result")},
        "cursor": (str(event["id"]) if event else None),
        "last_event": ({"id": event["id"], "kind": event["kind"],
                        "created_at": event["created_at"], "run_id": event.get("run_id")}
                       if event else None),
    }


def board_digest(board=None, since_event_id=0, db_path=None, limit=20):
    """每轮从板刷新的紧凑快照(ADR 0009)。卡那半读 Backlog,事件那半读 `oc.db` OUTBOX。"""
    running = F.list_cards(status="running", board=board, limit=limit)["cards"]
    ready = F.list_cards(status="ready", board=board, limit=limit)["cards"]
    blocked = F.list_cards(status="blocked", board=board, limit=limit)["cards"]
    evs = _outbox().events_since(board, since_id=since_event_id, limit=200,
                                 kinds={"done", "discovery", "blocked", "fail"})
    cursor = max([e["id"] for e in evs], default=since_event_id)

    def _line(c):
        return "  · %s [%s] %s" % (c["id"], c.get("assignee") or "-", c.get("title"))

    parts = ["看板快照(%s):" % board]
    parts.append("在飞 running(%d):\n" % len(running) +
                 ("\n".join(_line(c) for c in running) or "  (无)"))
    parts.append("就绪 ready(%d):\n" % len(ready) +
                 ("\n".join(_line(c) for c in ready) or "  (无)"))
    if blocked:
        parts.append("⚠ 等审批 blocked(%d):\n" % len(blocked) +
                     "\n".join(_line(c) for c in blocked))
    if evs:
        parts.append("自上次的变化:\n" + "\n".join(
            "  · %s ← %s" % (e["kind"], e["card"]) +
            ((" (%s)" % (e["payload"] or {}).get("need", "")) if e["kind"] == "discovery" else "")
            for e in evs))
    return {"board": board, "running": running, "ready": ready, "blocked": blocked,
            "recent_events": evs, "cursor": cursor, "text": "\n".join(parts)}


def board_activity(board=None, db_path=None, conn=None):
    """板的时间维度摘要 —— **必须覆盖 facade 那份**,所以本模块要在 facade 之后 import。

    ⚠️ facade 里也有一个 `board_activity`,但它返回的是
    `{last_activity_at: <float mtime>}`;而两个真实消费者读的是别的东西:

      · `app/adapters/kanban.py:90`  → `act.get("last_move_at")`
      · `kernel/boundary/egress.py:205` → `_ts(b.get("last_move_at"))`

    键名对不上 ⇒ 取到 `None` ⇒ 座舱那一列**静默变空**(不报错)。这正是本次迁移
    最该防的一类失真,所以这一份按 Hermes 版的契约给:
    `{board, last_move_at, oldest_blocked_at, event_count}`,时间是 ISO 串不是 mtime 浮点。

    它本来就该算混合而不是卡语义 —— Hermes 版整个函数读的是 `task_events`。
    """
    stats = _outbox().board_activity(board)
    # 「最老的仍处于 blocked 的卡」—— 关联**当前状态**是必须的:历史上被 block 过、
    # 后来放行了的卡不该算进淤积(与 Hermes 版那句 JOIN 同义)。
    still = [c["id"] for c in F.list_cards(status="blocked", board=board, limit=500)["cards"]]
    oldest = min(_outbox().blocked_since(board, still).values(), default=None)
    return {"board": board,
            "last_move_at": stats.get("last_move_at"),
            "oldest_blocked_at": oldest,
            "event_count": stats.get("event_count", 0)}


_PICKABLE = ("ready", "running")


def awaiting_hand(board=None, db_path=None, limit=50):
    """外部手的取活面:**可被外部手接手的卡** + run_id。

    判定:assignee 是需外部拉取的手(`external_executor` 非空)**或**卡带
    `external-bridge` skill。★ 每张卡必须带 `board` —— 归属解析、跨板领卡、回写三处都要它。

    ## ★ 为什么筛 `ready ∪ running`,而 Hermes 版只筛 `running`

    Hermes 那边卡在被列出来之前**已经被 dispatcher claim 成 running**(bridge 代持着 run),
    所以"等外部手"= running。**新执行面没有 dispatcher** —— 没有任何东西会把卡置 running,
    只筛 running 会让取活**恒空**(而且是静默的:一张卡都不返回,看起来像"没活")。

    新模型里"谁在飞"由 `oc.db` 的**租约**回答,不由卡上的状态回答(ADR 0110 §⑨:
    lease 列 holder + 剩余秒数「只能由 OC 出」)。所以这里给的是**候选**:

      · `ready`   —— 依赖已满足、没人领 → 调用方 `split_and_acquire` 领到就能做
      · `running` —— 已在飞;是我自己的会被判成 `fresh`(断线重连接着做),
                     是别人的会被判成 `leased` 排除掉

    **本函数不写卡、不置 running** —— 在飞是租约的事。把它同时存成卡状态就是第二套真相,
    正是 ADR 0110「把派生量存成状态,就会有『存的和算的不一致』」要防的。
    """
    held = _lease().held_map(board) or {}
    out = []
    for status in _PICKABLE:
        for c in F.list_cards(status=status, board=board, limit=200)["cards"]:
            skills = c.get("skills") or []
            if BRIDGE_SKILL in skills or _external_executor(c.get("assignee")) is not None:
                out.append({"id": c["id"], "title": c.get("title"),
                            "assignee": c.get("assignee"),
                            "run_id": c.get("run_id") or (held.get(c["id"]) or {}).get("run_id"),
                            "board": board})
    return {"board": board, "count": len(out), "awaiting": out[:limit]}


def awaiting_hand_multi(boards, db_path=None, limit=50):
    """跨板取活面(ADR 0087 一活一板的必然结果)。`limit` 是**每板**上限。

    不存在的板**跳过、不建** —— 与 Hermes 版同一条纪律(那边是怕 `connect()` 静默造空库,
    这边是怕 `backlog init` 凭空造出一堆空 project)。
    """
    seen, ordered = set(), []
    for value in boards or ():
        slug = str(value or "").strip()
        if slug and slug not in seen:
            seen.add(slug)
            ordered.append(slug)

    cards, scanned, skipped, failed = [], [], [], []
    for slug in ordered:
        if not F.board_known(slug):
            skipped.append(slug)
            continue
        try:
            one = awaiting_hand(board=slug, limit=limit)
        except Exception as error:  # noqa: BLE001 — 一块板坏了不该让整次领卡失败
            failed.append({"board": slug,
                           "error": "%s: %s" % (type(error).__name__, str(error)[:120])})
            continue
        scanned.append(slug)
        cards.extend(one.get("awaiting") or [])

    out = {"boards": scanned, "count": len(cards), "awaiting": cards}
    if skipped:
        out["skipped_boards"] = skipped
    if failed:
        out["failed_boards"] = failed
    return out


def cancel_subgraph(root_id, board=None, db_path=None, limit=1000):
    """整棵子图作废(最深的先归档)。`workitem_cancel` 的执行半边。

    ⚠️ 附录 B.4 把它列成"死代码(0 调用点)" —— **不对**:`app/wiring.py` 的
    `cancel_subgraph` 端口就是它,`workitem_cancel` 靠它把卡收干净。真按死代码删掉,
    作废一件活就只会改 WorkItem 的状态、**把卡全留在板上跑**。

    `truncated` 必须当错处理:图超限意味着**没看全**,而"没看全就作废"会留下活卡。
    """
    graph = F.subgraph(root_id, board=board, limit=limit)
    if graph.get("truncated"):
        return {"error": "WorkItem graph exceeds cancellation limit"}
    if graph.get("error"):
        # 单卡 cancel 可能已先把 root 归档。此时 WorkItem 仍 active，之后再做
        # workitem_cancel 不该永远卡在 “unknown root”。一活一板保证整块 unit
        # 只属于这一件 WorkItem，因此 root 缺席时可安全退化为枚举板上剩余活卡；
        # 若一张都没有就是幂等成功。不能对未知/非法板这么做。
        if not F.board_known(board):
            return {"error": graph.get("error")}
        cards = F.list_cards(board=board, limit=limit).get("cards") or []
        graph = {"cards": [{**card, "depth": 0} for card in cards]}
    project, unit = F._split(board)
    active = [c for c in graph.get("cards") or []
              if c.get("status") not in ("done", "archived")]
    archived, failed = [], []
    # 最深的先归档:先归档父卡会让子卡短暂变成孤儿(父没了、自己还在跑)。
    for card in sorted(active, key=lambda i: (i.get("depth", 0), str(i["id"])), reverse=True):
        if B.archive_card(project, unit, card["id"]).get("ok"):
            archived.append(card["id"])
        else:
            failed.append(card["id"])
        _lease().release(board, card["id"])      # 作废即关 run,别让租约挂到 TTL
    return {"ok": not failed, "root_id": root_id, "archived": archived, "failed": failed}


def find_by_created_by(created_by, board=None, db_path=None, include_archived=True):
    """按建卡者标记找卡 —— `bind_root` 那个 saga 的**崩溃恢复**入口。

    ⚠️ 同样被附录 B.4 误判为死代码;真调用方是 `workitem_service.bind_root`。
    它回答的是「我是不是已经给这件活建过 root 卡了」——**少了它,崩在
    「建完卡」与「写绑定」之间的重试会建出第二张 root 卡**,而且两张都合法,静默分叉。

    Hermes 把标记存在 `tasks.created_by` 列;Backlog 没有那一列,
    所以存在正文里(见 `kanban_backlog_facade._marked_body`)。这里按正文回捞。
    """
    marker = str(created_by or "").strip()
    if not marker:
        return {"error": "created_by is required"}
    project, unit = F._split(board)
    ready = {c["id"] for c in B.ready_cards(project, unit)}
    out = []
    for card in B.list_cards(project, unit, include_archive=bool(include_archived)):
        if F.created_by_of(card) != marker:
            continue
        out.append({"id": card.get("id"), "title": card.get("title"),
                    "assignee": F._assignee(card),
                    "status": F._status_of(card, ready),
                    "created_by": marker, "board": board})
    return {"board": board, "created_by": marker, "count": len(out), "cards": out}


def attachment_get(task_id, filename, board=None, db_path=None, max_bytes=None):
    """⛔ **明确不实现,并且响亮失败。**

    交接单假设「Backlog 有 `assets/`」——**1.50.1 没有**。实测:`backlog task --help`
    的子命令只有 create/list/edit/view/archive/complete/demote,**无附件相关项**;
    `init` 之后的目录是 tasks/drafts/archive/completed/milestones/docs/decisions/
    config.yml/.locks,**没有 `assets/`**。

    为什么抛而不是返回空:附件是**内容**,静默返回"没有附件"会让下游手以为这张卡本来
    就没附件,照常往下跑 —— 那是"不报错但失真"。缺口要可见。

    落点尚未定，但只能由 Storage `work.unit` 契约扩展，不得落入
    Hermes Provider Home；见 handoff 032。
    """
    raise NotImplementedError(
        "attachment_get 在 Backlog 后端下无落点 —— Backlog 1.50.1 没有 assets/,"
        "附件存放位置尚未裁决；必须位于 Storage work.unit 边界"
        "(见 handoff 2026-08-11-kanban-authority-swap/032)")


__all__ = ["BRIDGE_SKILL", "register_run_plane", "emit_event", "events_since",
           "events_after", "signal", "read_signal", "check_run", "active_runs",
           "closed_runs", "complete", "block", "unblock", "cancel", "card_observation",
           "board_digest", "board_activity", "awaiting_hand", "awaiting_hand_multi",
           "cancel_subgraph", "find_by_created_by", "attachment_get"]
