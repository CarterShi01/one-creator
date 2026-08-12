"""selftest_kanban_run — 阶段 D:run 语义 9 个 + 混合 9 个的两段式(ADR 0110)。

考的是「错了不会报错」的那几类:

  ① **两段式的顺序**:先判租约再写卡。迟到的 complete 必须被拒,**且卡不许被写**。
  ② **fail-closed**:没 holder 不许写(不兜底成匿名持有者)。
  ③ **cancel 是接管**:它**不**要求你持有租约 —— 否则永远撤不掉一只挂死的手。
  ④ **事件流真的落 oc.db**,且 board 隔离(全局一个库,不带 board 过滤就串板)。
  ⑤ **board_activity 的契约**是 `last_move_at`(ISO),不是 `last_activity_at`(mtime)。
  ⑥ **attachment_get 响亮失败**(Backlog 1.50.1 没有 assets/),不静默返回"没有附件"。

需要 `backlog` 二进制(设 `OC_BACKLOG_BIN`);没有则整体跳过并明说。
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

    # 本文件不经 `app/wiring.py`,自己接一份 —— 实现与线上逐字相同。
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

    # ── ① 并发领取:唯一 ────────────────────────────────────────────────────
    check("[①] 第一只手领到", LEASE.acquire(BOARD, a, H1, "run-1")["ok"])
    check("[①] ★ 第二只手领**不**到(定序在 oc.db,不是 .locks/)",
          LEASE.acquire(BOARD, a, H2, "run-2")["ok"] is False)

    # ── ② 两段式:迟到的 complete 被拒,且**卡没被写** ──────────────────────
    late = R.complete(a, "我跑完了", expected_run_id="run-999", board=BOARD, holder=H1)
    check("[②] ★ 迟到的 complete 被拒", late.get("ok") is False, late.get("reason"))
    check("[②] ★★ 被拒之后卡**没有**被写成 done(顺序对了才有这个性质)",
          F.get(a, board=BOARD)["status"] != "done", F.get(a, board=BOARD)["status"])

    other_hand = R.complete(a, "我是别人", expected_run_id="run-1", board=BOARD, holder=H2)
    check("[②] 别的手拿着对的 run 也写不进(租约属于 H1)", other_hand.get("ok") is False)

    # ── ③ fail-closed:没 holder 不许写 ────────────────────────────────────
    for name, fn in (("complete", lambda: R.complete(a, "x", expected_run_id="run-1", board=BOARD)),
                     ("block", lambda: R.block(a, "why", expected_run_id="run-1", board=BOARD))):
        out = fn()
        check("[③] ★ %s 无 holder → 拒绝(不兜底成匿名持有者)" % name,
              out.get("ok") is False and out.get("error") == "no-holder", out)

    # ── ④ 正常收卡:写卡 + 投事件 + 即时释放租约 + DAG 推进 ─────────────────
    ok = R.complete(a, "PR #1", summary="给下游的交接", expected_run_id="run-1",
                    board=BOARD, holder=H1)
    check("[④] complete 成功", ok.get("ok"), ok)
    check("[④] 卡落 done", F.get(a, board=BOARD)["status"] == "done")
    check("[④] ★ 终态即时释放租约(别的手不用干等 45min)",
          LEASE.held_by(BOARD, a) is None)
    check("[④] ★ DAG 推进:A done 之后 B 变 ready",
          [c["id"] for c in F.list_ready(board=BOARD)["ready"]] == [b])

    # ── ⑤ 事件流落 oc.db,且 board 隔离 ────────────────────────────────────
    evs = R.events_since(0, board=BOARD)
    check("[⑤] 事件流有 done 事件", [e for e in evs if e["kind"] == "done"], evs)
    check("[⑤] ★ 别的板读不到本板的事件(全局一个库,必须按 board 隔离)",
          R.events_since(0, board=OTHER) == [], R.events_since(0, board=OTHER))
    latest_signals = run_outbox.latest_signals(BOARD, [a, "missing"])
    check("[⑤] ★ direct handoff 批量读取只返各依赖最新 signal",
          set(latest_signals) == {a}
          and latest_signals[a]["payload"].get("summary") == "给下游的交接",
          latest_signals)

    obs = R.card_observation(a, board=BOARD)
    check("[⑤] card_observation 给出事件游标", obs["cursor"] is not None)
    check("[⑤] card_observation 卡那半来自 Backlog", obs["card"]["status"] == "done")

    dig = R.board_digest(board=BOARD)
    check("[⑤] ★ board_digest 的 recent_events **不是空的**(这正是没有 OUTBOX 时会静默失真的地方)",
          len(dig["recent_events"]) >= 1, dig["recent_events"])
    check("[⑤] board_digest 游标推进", dig["cursor"] > 0)

    # 幂等
    R.emit_event(b, "discovery", payload={"need": "x"}, idempotency_key="k1", board=BOARD)
    again = R.emit_event(b, "discovery", payload={"need": "x"}, idempotency_key="k1", board=BOARD)
    check("[⑤] emit_event 幂等(同 key 不重复投)", again.get("dedup") is True, again)

    # ── ⑥ board_activity 的契约(座舱那一列靠它)──────────────────────────
    act = R.board_activity(board=BOARD)
    check("[⑥] ★ 键是 `last_move_at` 而不是 `last_activity_at`(消费者读的是前者)",
          "last_move_at" in act and act["last_move_at"], act)
    check("[⑥] ★ 是 ISO 串不是 mtime 浮点", isinstance(act["last_move_at"], str))
    check("[⑥] 带 event_count", act.get("event_count", 0) >= 1, act)

    # ── ⑦ cancel 是接管:不要求持有租约 ────────────────────────────────────
    LEASE.acquire(BOARD, b, H1, "run-b")
    cancelled = R.cancel(b, board=BOARD)          # 注意:**不传 holder**
    check("[⑦] ★ cancel 不要求持有租约(否则撤不掉挂死的手)", cancelled.get("ok"), cancelled)
    check("[⑦] cancel 关掉了 run(租约已释放)", LEASE.held_by(BOARD, b) is None)
    stale = R.complete(b, "我还是跑完了", expected_run_id="run-b", board=BOARD, holder=H1)
    check("[⑦] ★ cancel 之后原持有者的 complete 被拒", stale.get("ok") is False, stale.get("reason"))

    # ── ⑧ check_run:权威是租约,不是卡上的字段 ────────────────────────────
    LEASE.acquire(BOARD, b, H1, "run-c")
    F.set_status(b, "running", board=BOARD)
    check("[⑧] check_run 对当前 run 说 alive", R.check_run(b, "run-c", board=BOARD)["alive"])
    check("[⑧] ★ 对被取代的 run 说停手",
          R.check_run(b, "run-old", board=BOARD)["alive"] is False)

    # ── ⑨ ★ 取活路径:新执行面没有 dispatcher,候选必须含 ready ───────────
    # 这是最容易静默失效的一条:Hermes 版只筛 running(那边 dispatcher 已 claim),
    # 照抄到没有 dispatcher 的新面上 → **一张卡都返回不了**,表现成"没活",不报错。
    g2 = B.create_graph(P, U, [{"title": "给外部手的活"}])
    ext = g2["ids"][0]
    F.reassign(ext, "dev", board=BOARD)          # dev → external_executor 非空 = 外部手
    LEASE.release(BOARD, ext)
    check("[⑨] ★ ready 卡进候选(没有 dispatcher 会把它置 running)",
          ext in [c["id"] for c in R.awaiting_hand(board=BOARD)["awaiting"]],
          R.awaiting_hand(board=BOARD))
    check("[⑨] 每张候选都带 board(归属解析靠它)",
          all(c.get("board") == BOARD for c in R.awaiting_hand(board=BOARD)["awaiting"]))

    # 领走之后:仍在候选里(自己的活能接着做),但租约归我
    LEASE.acquire(BOARD, ext, H1, "run-ext")
    fresh, leased = LEASE.split_and_acquire(BOARD, R.awaiting_hand(board=BOARD)["awaiting"], holder=H1)
    check("[⑨] ★ 自己领走的卡判成 fresh(断线重连接着做)",
          ext in [c["id"] for c in fresh], (len(fresh), len(leased)))
    f2, l2 = LEASE.split_and_acquire(BOARD, R.awaiting_hand(board=BOARD)["awaiting"], holder=H2)
    check("[⑨] ★ 别的手看到同一张卡是 leased(不会被重复派)",
          ext in [c["id"] for c in l2] and ext not in [c["id"] for c in f2], (f2, l2))

    # 在飞由**租约**判,不由卡状态判 —— 卡此刻仍是 ready
    ar = [r for r in R.active_runs(board=BOARD)["runs"] if r["card_id"] == ext]
    check("[⑨] ★ active_runs 认它在飞(靠租约,不靠 status==running)",
          ar and ar[0]["holder"] == "external" and ar[0]["run_id"] == "run-ext",
          ar)
    check("[⑨] 而卡上的状态并没有被写成 running(在飞不存进卡)",
          F.get(ext, board=BOARD)["status"] != "running", F.get(ext, board=BOARD)["status"])

    multi = R.awaiting_hand_multi([BOARD, "%s/wi_nope" % P])
    check("[⑨] ★ 不存在的板跳过、不建(别凭空造出空 project)",
          multi.get("skipped_boards") == ["%s/wi_nope" % P], multi)

    # ── ⑨' ★ 手自己收卡(以前这半是 bridge 做的)────────────────────────────
    # bridge 退役后没有第二个进程会把卡收掉,`work_signal(done)` 必须自己落终态。
    # 这里测的是 `report_work.signal` 依赖的那两个原语在租约下的行为。
    g3 = B.create_graph(P, U, [{"title": "手自己收"}])
    own = g3["ids"][0]
    LEASE.acquire(BOARD, own, H1, "run-own")
    check("[⑨'] 手持租约 → block 成功(失败/待人项交回)",
          R.block(own, "external hand failed: 炸了", expected_run_id="run-own",
                  board=BOARD, holder=H1).get("ok"))
    check("[⑨'] ★ block 之后租约被释放(unblock 后立刻可领,不等 45min TTL)",
          LEASE.held_by(BOARD, own) is None)
    check("[⑨'] 卡落 blocked", F.get(own, board=BOARD)["status"] == "blocked")

    # ── ⑨'' ★ unblock 是接管,不是 _gate(实测修复,2026-08-13)───────────────
    # block() 已经释放了原持有者的租约,所以 work_respond/kanban_unblock 唯二两条真实
    # 调用路径永远没有一个仍然鲜活的 holder 可传 —— 之前误用 _gate 导致两条路径都
    # 100% no-holder 拒绝,答完 HITL 问题、点了座舱"放行"都放不出 blocked。这里钉死:
    # 不传 holder(两条真实调用点都是这样调的)也必须放行成功。
    unblocked = R.unblock(own, reason="hitl.resolved:e2e", board=BOARD)
    check("[⑨''] ★★ 不带 holder 的 unblock 必须成功(此前 100% no-holder 拒绝)",
          unblocked.get("ok") is True, unblocked)
    check("[⑨''] 放行后卡回到 todo/ready(不再是 blocked)",
          F.get(own, board=BOARD)["status"] in ("todo", "ready"),
          F.get(own, board=BOARD)["status"])
    check("[⑨''] ★★★ 放行不留任何租约(第一版曾 acquire 一把 admin 锁忘了放,"
          "45min 内谁都领不走这张卡)", LEASE.held_by(BOARD, own) is None)
    check("[⑨''] 状态闸仍生效:非 blocked 卡再放行一次 → stale",
          R.unblock(own, board=BOARD).get("stale") is True)

    # ── ⑩ attachment_get 响亮失败 ─────────────────────────────────────────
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
