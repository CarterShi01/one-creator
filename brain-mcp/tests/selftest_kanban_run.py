"""selftest_kanban_run: Stage D -- 9 run-semantics cases plus 9 mixed
two-phase cases.

Tests the class of bugs where "being wrong doesn't produce an error":

  1. **The two-phase order**: the lease is checked before the card is
     written. A late complete must be rejected, **and the card must
     not be written**.
  2. **fail-closed**: writing is never allowed without a holder (there
     is no fallback to an anonymous holder).
  3. **cancel is a takeover**: it does **not** require holding the
     lease -- otherwise a hand that died could never be un-stuck.
  4. **The event stream really lands in oc.db**, and is board-isolated
     (it's one global database, so omitting the board filter would
     leak across boards).
  5. **board_activity's contract** is `last_move_at` (ISO), not
     `last_activity_at` (mtime).
  6. **attachment_get fails loudly** (Backlog 1.50.1 has no assets/)
     instead of silently returning "no attachment."

Requires the `backlog` binary (set `OC_BACKLOG_BIN`); if missing, the
whole file is skipped and says so explicitly.
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import backlog_backend as B  # noqa: E402
import kanban_backlog_facade as F  # noqa: E402
import kanban_backlog_run as R  # noqa: E402
import run_outbox  # noqa: E402
import work_lease as LEASE  # noqa: E402

results = []
P, U = "demo", "wi_run"
BOARD = "%s/%s" % (P, U)
OTHER = "%s/%s" % (P, "wi_other")
H1 = {"user": "u1", "hand": "cc-a"}
H2 = {"user": "u1", "hand": "cc-b"}


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌"), name, (" — " + str(detail)) if detail else "")


def main():
    if not B.binary():
        print("⏭  SKIP selftest_kanban_run — 无 backlog 二进制(设 OC_BACKLOG_BIN 后可跑)")
        return
    tmp = tempfile.mkdtemp(prefix="oc-run-")
    os.environ["OC_MEMORY_ROOT"] = tmp
    os.environ["OC_LEASE_DB"] = os.path.join(tmp, "oc.db")

    # This file doesn't go through `app/wiring.py`; it wires its own
    # copy -- the implementation is identical to production, byte for
    # byte.
    import memory_space  # noqa: PLC0415
    B.register_memory_space(projects=memory_space.projects, units=memory_space.units,
                            unit_dir=memory_space.unit_dir)
    R.register_run_plane(lease=LEASE, outbox=run_outbox,
                         external_executor=lambda role: "cc" if role == "dev" else None)

    B.init_unit(P, U)
    B.init_unit(P, "wi_other")
    g = B.create_graph(P, U, [{"title": "A"}, {"title": "B", "depends_on": [0]}])
    a, b = g["ids"]
    check("[准备] 两卡图建成", g["ok"], g.get("error"))

    # -- 1. concurrent pickup: exclusive --------------------------
    check("[①] 第一只手领到", LEASE.acquire(BOARD, a, H1, "run-1")["ok"])
    check("[①] ★ 第二只手领**不**到(定序在 oc.db,不是 .locks/)",
          LEASE.acquire(BOARD, a, H2, "run-2")["ok"] is False)

    # -- 2. two-phase: a late complete is rejected, and **the card is never written** --------------------------
    late = R.complete(a, "我跑完了", expected_run_id="run-999", board=BOARD, holder=H1)
    check("[②] ★ 迟到的 complete 被拒", late.get("ok") is False, late.get("reason"))
    check("[②] ★★ 被拒之后卡**没有**被写成 done(顺序对了才有这个性质)",
          F.get(a, board=BOARD)["status"] != "done", F.get(a, board=BOARD)["status"])

    other_hand = R.complete(a, "我是别人", expected_run_id="run-1", board=BOARD, holder=H2)
    check("[②] 别的手拿着对的 run 也写不进(租约属于 H1)", other_hand.get("ok") is False)

    # -- 3. fail-closed: no writing without a holder --------------------------
    for name, fn in (("complete", lambda: R.complete(a, "x", expected_run_id="run-1", board=BOARD)),
                     ("block", lambda: R.block(a, "why", expected_run_id="run-1", board=BOARD))):
        out = fn()
        check("[③] ★ %s 无 holder → 拒绝(不兜底成匿名持有者)" % name,
              out.get("ok") is False and out.get("error") == "no-holder", out)

    # -- 4. normal collection: writes the card + emits an event + releases the lease immediately + advances the DAG --------------------------
    ok = R.complete(a, "PR #1", summary="给下游的交接", expected_run_id="run-1",
                    board=BOARD, holder=H1)
    check("[④] complete 成功", ok.get("ok"), ok)
    check("[④] 卡落 done", F.get(a, board=BOARD)["status"] == "done")
    check("[④] ★ 终态即时释放租约(别的手不用干等 45min)",
          LEASE.held_by(BOARD, a) is None)
    check("[④] ★ DAG 推进:A done 之后 B 变 ready",
          [c["id"] for c in F.list_ready(board=BOARD)["ready"]] == [b])

    # -- 5. the event stream lands in oc.db, and is board-isolated --------------------------
    evs = R.events_since(0, board=BOARD)
    check("[⑤] 事件流有 done 事件", [e for e in evs if e["kind"] == "done"], evs)
    check("[⑤] ★ 别的板读不到本板的事件(全局一个库,必须按 board 隔离)",
          R.events_since(0, board=OTHER) == [], R.events_since(0, board=OTHER))

    obs = R.card_observation(a, board=BOARD)
    check("[⑤] card_observation 给出事件游标", obs["cursor"] is not None)
    check("[⑤] card_observation 卡那半来自 Backlog", obs["card"]["status"] == "done")

    dig = R.board_digest(board=BOARD)
    check("[⑤] ★ board_digest 的 recent_events **不是空的**(这正是没有 OUTBOX 时会静默失真的地方)",
          len(dig["recent_events"]) >= 1, dig["recent_events"])
    check("[⑤] board_digest 游标推进", dig["cursor"] > 0)

    # idempotent
    R.emit_event(b, "discovery", payload={"need": "x"}, idempotency_key="k1", board=BOARD)
    again = R.emit_event(b, "discovery", payload={"need": "x"}, idempotency_key="k1", board=BOARD)
    check("[⑤] emit_event 幂等(同 key 不重复投)", again.get("dedup") is True, again)

    # -- 6. board_activity's contract (the cockpit's column relies on this) --------------------------
    act = R.board_activity(board=BOARD)
    check("[⑥] ★ 键是 `last_move_at` 而不是 `last_activity_at`(消费者读的是前者)",
          "last_move_at" in act and act["last_move_at"], act)
    check("[⑥] ★ 是 ISO 串不是 mtime 浮点", isinstance(act["last_move_at"], str))
    check("[⑥] 带 event_count", act.get("event_count", 0) >= 1, act)

    # -- 7. cancel is a takeover: doesn't require holding the lease --------------------------
    LEASE.acquire(BOARD, b, H1, "run-b")
    cancelled = R.cancel(b, board=BOARD)          # note: **no holder passed**
    check("[⑦] ★ cancel 不要求持有租约(否则撤不掉挂死的手)", cancelled.get("ok"), cancelled)
    check("[⑦] cancel 关掉了 run(租约已释放)", LEASE.held_by(BOARD, b) is None)
    stale = R.complete(b, "我还是跑完了", expected_run_id="run-b", board=BOARD, holder=H1)
    check("[⑦] ★ cancel 之后原持有者的 complete 被拒", stale.get("ok") is False, stale.get("reason"))

    # -- 8. check_run: the lease is the authority, not a field on the card --------------------------
    LEASE.acquire(BOARD, b, H1, "run-c")
    F.set_status(b, "running", board=BOARD)
    check("[⑧] check_run 对当前 run 说 alive", R.check_run(b, "run-c", board=BOARD)["alive"])
    check("[⑧] ★ 对被取代的 run 说停手",
          R.check_run(b, "run-old", board=BOARD)["alive"] is False)

    # -- 9. * pickup path: the new execution surface has no dispatcher, so candidates must include ready --------------------------
    # This is the single most likely case for a silent failure: the
    # Hermes version only filters for running (because that surface's
    # dispatcher already claims cards); copying that verbatim onto a
    # surface with no dispatcher would mean **not a single card comes
    # back**, which looks like "no work" instead of raising an error.
    g2 = B.create_graph(P, U, [{"title": "给外部手的活"}])
    ext = g2["ids"][0]
    F.reassign(ext, "dev", board=BOARD)          # dev -> a non-empty external_executor marks an external hand
    LEASE.release(BOARD, ext)
    check("[⑨] ★ ready 卡进候选(没有 dispatcher 会把它置 running)",
          ext in [c["id"] for c in R.awaiting_hand(board=BOARD)["awaiting"]],
          R.awaiting_hand(board=BOARD))
    check("[⑨] 每张候选都带 board(归属解析靠它)",
          all(c.get("board") == BOARD for c in R.awaiting_hand(board=BOARD)["awaiting"]))

    # After picking it up: still shows up among candidates (so you can keep working your own item), but the lease is now mine
    LEASE.acquire(BOARD, ext, H1, "run-ext")
    fresh, leased = LEASE.split_and_acquire(BOARD, R.awaiting_hand(board=BOARD)["awaiting"], holder=H1)
    check("[⑨] ★ 自己领走的卡判成 fresh(断线重连接着做)",
          ext in [c["id"] for c in fresh], (len(fresh), len(leased)))
    f2, l2 = LEASE.split_and_acquire(BOARD, R.awaiting_hand(board=BOARD)["awaiting"], holder=H2)
    check("[⑨] ★ 别的手看到同一张卡是 leased(不会被重复派)",
          ext in [c["id"] for c in l2] and ext not in [c["id"] for c in f2], (f2, l2))

    # In-flight status is judged by the **lease**, not the card's status field -- the card itself is still ready at this point
    ar = [r for r in R.active_runs(board=BOARD)["runs"] if r["card_id"] == ext]
    check("[⑨] ★ active_runs 认它在飞(靠租约,不靠 status==running)",
          ar and ar[0]["holder"] == "external" and ar[0]["run_id"] == "run-ext",
          ar)
    check("[⑨] 而卡上的状态并没有被写成 running(在飞不存进卡)",
          F.get(ext, board=BOARD)["status"] != "running", F.get(ext, board=BOARD)["status"])

    multi = R.awaiting_hand_multi([BOARD, "%s/wi_nope" % P])
    check("[⑨] ★ 不存在的板跳过、不建(别凭空造出空 project)",
          multi.get("skipped_boards") == ["%s/wi_nope" % P], multi)

    # -- 9'. * the hand collects its own card (this half used to be the bridge's job) --------------------------
    # After the bridge's retirement, no second process is left to
    # collect the card, so `work_signal(done)` must land the terminal
    # state itself. This tests the two primitives `report_work.signal`
    # depends on, under the lease.
    g3 = B.create_graph(P, U, [{"title": "手自己收"}])
    own = g3["ids"][0]
    LEASE.acquire(BOARD, own, H1, "run-own")
    check("[⑨'] 手持租约 → block 成功(失败/待人项交回)",
          R.block(own, "external hand failed: 炸了", expected_run_id="run-own",
                  board=BOARD, holder=H1).get("ok"))
    check("[⑨'] ★ block 之后租约被释放(unblock 后立刻可领,不等 45min TTL)",
          LEASE.held_by(BOARD, own) is None)
    check("[⑨'] 卡落 blocked", F.get(own, board=BOARD)["status"] == "blocked")

    # -- 10. attachment_get fails loudly --------------------------
    try:
        R.attachment_get(a, "x.png", board=BOARD)
        check("[⑩] ★ attachment_get 响亮失败(Backlog 无 assets/)", False)
    except NotImplementedError as exc:
        check("[⑩] ★ attachment_get 响亮失败而不是静默返回'没有附件'", True, str(exc)[:60])

    shutil.rmtree(tmp, ignore_errors=True)
    ok_n, n = sum(results), len(results)
    print("\n== %d/%d checks passed ==" % (ok_n, n))
    if ok_n != n:
        sys.exit(1)
    print("✅ 阶段 D:两段式顺序正确(迟到被拒且不写卡)、fail-closed、cancel 可接管、"
          "事件流落 oc.db 且按 board 隔离、board_activity 契约与 Hermes 一致。")


if __name__ == "__main__":
    main()
