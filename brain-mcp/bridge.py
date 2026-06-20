"""brain-mcp · bridge worker — external-hand execution AS a native Hermes worker.

The dispatcher spawns THIS (instead of `hermes -p chat`) for cards routed to an EXTERNAL
interactive hand (CC/Codex, human-driven). It is NOT an LLM agent — it's a cheap, non-LLM
process that holds the card's NATIVE run open while a human does the work in interactive ②,
then completes it natively. So external execution reuses Hermes's ENTIRE worker lifecycle
(claim / run-id / heartbeat / crash-detect / timeout / SIGKILL-cancel / complete / notifier)
— no parallel data-layer path; MCP never mutates card control state.

HARD CONSTRAINTS — 100% derived from kanban_db reclaim logic (the fact-map):
  · pid must stay alive   — detect_crashed_workers(kanban_db.py:5296) reclaims a dead pid AND
                            trips the failure breaker on clean-exit-while-running (protocol viol).
  · heartbeat < 1h        — detect_stale_running(:5166) reclaims no-heartbeat-in-1h after 4h.
  · non-LLM               — no tokens (it just waits).
  · card.max_runtime=None — else enforce_max_runtime(:5046) SIGKILLs it.
  · NEVER exit while running except via complete/block — else protocol-violation breaker.

Per tick (heartbeat_worker does heartbeat AND atomic run-ownership check in ONE call):
  1. heartbeat_worker(card, expected_run_id=R): True → alive+heartbeated; False → my run was
     superseded (archived / reclaimed / re-planned) → EXIT.
  2. read the hand's terminal signal for (card,R): done → native complete(R); blocked → block.

Cancel = native archive → SIGKILL this live host-local pid + close run R; a surviving tick's
heartbeat_worker then returns False → exit. The complete/cancel race is resolved atomically by
complete_task's run-id guard (no "fake completion" corruption).
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # sibling imports
import kanban_tools as K  # noqa: E402

_SRC = os.environ.get("OC_HERMES_SRC")
if _SRC and _SRC not in sys.path:
    sys.path.insert(0, _SRC)

DONE, BLOCKED, FAILED = "done", "blocked", "failed"
BRIDGE_SKILL = K.BRIDGE_SKILL   # cards carrying this skill spawn a bridge, not an LLM worker
DISCUSS_SKILL = K.DISCUSS_SKILL  # cards with this skill → run the discuss driver, not the wait-loop (v1, ADR 0032)

# Max-wait backstop: a human-driven external hand never "crashes" — it finishes, or is abandoned by
# decision — so the bridge heartbeats the run open indefinitely while it waits. To stop a FORGOTTEN
# card from sitting 'running' forever (the remote hand went silent and never signalled done/cancel),
# after this long the bridge BLOCKS the card for founder review. Env-overridable; default 7 days.
BRIDGE_MAX_WAIT_SECONDS = int(os.environ.get("OC_BRIDGE_MAX_WAIT_SECONDS", str(7 * 24 * 3600)))


def _kb():
    import hermes_native  # ADR 0033:经反腐层取 kanban_db(唯一 import 站点)
    return hermes_native.kb()


def tick(card, run_id, *, board=None, db_path=None, heartbeat=True):
    """ONE bridge step. Wall-clock-pure (no sleep) so it's unit-testable. Returns (action, detail):
      ('cancelled', reason) — run superseded → exit
      ('completed', result) — hand signalled done AND native completion committed
      ('blocked', reason)   — hand signalled blocked (or failed → blocked for review)
      ('continue', None)    — still waiting

    heartbeat=False skips the heartbeat/liveness WRITE (used by run()'s fast signal-poll between
    heartbeats — see run()). Safe because complete()/block() below are run-id-guarded: acting on a
    signal for a superseded run returns ok=False → we report 'cancelled', never sever a live run.
    """
    kb = _kb()
    # 1. Heartbeat + atomic liveness/ownership (status='running' AND current_run_id=R).
    #    False ⇒ archived/reclaimed/re-planned ⇒ my run is dead. Don't act on stale signals.
    #    This is the rate-limited WRITE — only on heartbeat ticks (every `interval`), not every poll.
    if heartbeat:
        with K._open(board, db_path) as conn:
            alive = kb.heartbeat_worker(conn, card, expected_run_id=run_id)
        if not alive:
            return ("cancelled", "run superseded (archived / reclaimed / re-planned)")

    # 2. Did the hand signal a terminal outcome for THIS run?
    sig = K.read_signal(card, run_id, board=board, db_path=db_path)
    if not sig:
        return ("continue", None)
    kind = sig.get("sig")

    if kind == DONE:
        # Sprint 2.F+S2:透传 summary + 指针化 metadata(confidence/evidence_refs)给原生 complete →
        # 进 task_runs.metadata,build_worker_context 自动注入下游子卡。bridge 之前丢了 summary
        # 和 metadata,handoff 只有 result 字符串(命题 1 stale/thin 痛点的根因之一,现已修)。
        md = {}
        for k in ("confidence", "evidence_refs"):
            if sig.get(k) is not None:
                md[k] = sig[k]
        res = K.complete(card, sig.get("result") or "done (external hand)",
                         summary=sig.get("summary"),
                         metadata=md or None,
                         expected_run_id=run_id, board=board, db_path=db_path)
        if res.get("ok"):
            return ("completed", sig.get("result"))
        return ("cancelled", "run superseded during completion")   # lost the race; card moved on

    if kind in (BLOCKED, FAILED):
        reason = (sig.get("reason") or kind)
        if kind == FAILED:
            reason = f"external hand failed: {reason}"
        # run-id-guarded like complete(): a block that lost a reclaim race returns ok=False,
        # so we never sever a run we no longer own — we report 'cancelled' instead.
        ok = K.block(card, reason, expected_run_id=run_id, board=board, db_path=db_path).get("ok")
        # Sprint 3.C(Tier A 免手自觉):block/fail 自动 reflux deposit → weekly reflect 沉成
        # 该角色私有 skill(ADR 0021)。手不必主动 `learn_deposit`(以前是 advisory hook,不强制)。
        # 失败绝不阻塞 bridge 关 run:任意异常静默吞(reflux 不是关键路径)。
        if ok:
            try:
                with K._open(board, db_path) as _conn:
                    _t = K.kb.get_task(_conn, card)
                _assignee = (_t.assignee if _t else None) or "general"
                from reflux import deposit as _reflux_deposit  # noqa: PLC0415 — deferred
                _reflux_deposit(content=f"[{kind}] {reason}",
                                role=_assignee,
                                title=f"自动 deposit · {card}")
            except Exception:  # noqa: BLE001 — reflux 绝不影响 bridge 关 run
                pass
        return ("blocked", reason) if ok else ("cancelled", "run superseded during block")

    return ("continue", None)   # unknown sig kind → keep waiting


def run(card, run_id, *, board=None, db_path=None, interval=120, signal_poll=None,
        max_wait_seconds=None, _clock=time.time, _sleep=time.sleep):
    """Bridge main loop: poll → sleep → repeat until terminal. BLOCKS — this is the live process
    that keeps the native run open.

    Two cadences, DECOUPLED (this is the fix for "signal done → card done took up to 120s"):
      • interval=120s — HEARTBEAT cadence: the rate-limited liveness WRITE, far under the 1h
        heartbeat-stale window (detect_stale_running) so jitter/suspend can't starve it. Keeping
        it slow also keeps heartbeat-write contention with the hand's signal low.
        Override via OC_BRIDGE_INTERVAL_SECONDS.
      • signal_poll (default min(5, interval)) — how often we READ for the hand's done/blocked
        signal. read_signal is a cheap READ (no write lock), so polling it often is free and makes
        completion latency ~signal_poll instead of ~interval. Override via OC_BRIDGE_SIGNAL_POLL_SECONDS.

    After ``max_wait_seconds`` (default BRIDGE_MAX_WAIT_SECONDS = 7d) of waiting with no terminal
    signal, the bridge BLOCKS the card for founder review — the backstop against a REMOTE hand that
    went silent without signalling done/cancel (a human task isn't crash-detected, so the run can't
    otherwise be reclaimed). Returns the terminal (action, detail).

    NOTE: completion notification is Hermes's NATIVE auto-subscribe (the gateway subscribes the
    originating chat at card creation) — the bridge does NOT subscribe."""
    if max_wait_seconds is None:
        max_wait_seconds = BRIDGE_MAX_WAIT_SECONDS
    if signal_poll is None:
        signal_poll = min(5, interval)
    start = _clock()
    last_hb = None   # None ⇒ heartbeat on the very first tick
    while True:
        now = _clock()
        do_hb = last_hb is None or (now - last_hb) >= interval
        action, detail = tick(card, run_id, board=board, db_path=db_path, heartbeat=do_hb)
        if do_hb:
            last_hb = now
        if action != "continue":
            return (action, detail)
        if max_wait_seconds and (now - start) >= max_wait_seconds:   # reuse `now` — one _clock()/loop
            days = max(1, int(max_wait_seconds // 86400))
            ok = K.block(card, f"external hand silent ~{days}d — bridge max-wait backstop; review",
                         expected_run_id=run_id, board=board, db_path=db_path).get("ok")
            return ("blocked", "max-wait backstop") if ok else ("cancelled", "run superseded at max-wait")
        _sleep(signal_poll)


# ── dispatcher integration (spawn_fn injection) ──────────────────────────────────────────
# The dispatcher calls spawn_fn(task, workspace, *, board) AFTER claim. Inject ours so EXTERNAL
# cards get a bridge and everything else stays native:
#     dispatch_once(conn, spawn_fn=bridge.make_spawn_fn(kb._default_spawn), ...)
# (Whoever owns the dispatcher loop passes it — the gateway, or an OC-run dispatcher.)

def should_bridge(task):
    """Is this card routed to an external interactive hand (→ bridge) vs a native LLM worker?
    Convention: the card carries the `external-bridge` skill (set by the projector for roles whose
    hand is an interactive external tool; ties into ADR 0011/0012 team schema)."""
    return BRIDGE_SKILL in (getattr(task, "skills", None) or [])


def spawn_bridge(task, board=None):
    """Spawn THIS module (non-LLM) as the worker for an external card. Returns the child pid so
    the dispatcher's crash-detection tracks it exactly like a native worker."""
    import subprocess
    kb = _kb()
    env = dict(os.environ)
    env["HERMES_KANBAN_TASK"] = task.id
    rid = getattr(task, "current_run_id", None)
    if rid is not None:
        env["HERMES_KANBAN_RUN_ID"] = str(rid)
    # Pin the board the card was CLAIMED from — mirror _default_spawn (kanban_db.py:6510) so a
    # multi-board dispatcher's inherited env can't make the bridge open the wrong board's DB.
    env["HERMES_KANBAN_DB"] = str(kb.kanban_db_path(board=board))
    try:
        env["HERMES_KANBAN_BOARD"] = board or kb.get_current_board()
    except Exception:  # noqa: BLE001 — board slug is best-effort; HERMES_KANBAN_DB is load-bearing
        pass
    proc = subprocess.Popen([sys.executable, os.path.abspath(__file__)], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return proc.pid


def make_spawn_fn(default_spawn):
    """Wrap native _default_spawn: external-bridge cards → bridge process; all else → unchanged."""
    def _spawn(task, workspace, *, board=None):
        if should_bridge(task):
            return spawn_bridge(task, board=board)
        return default_spawn(task, workspace, board=board)
    return _spawn


def main():
    card = os.environ.get("HERMES_KANBAN_TASK")
    run_id = os.environ.get("HERMES_KANBAN_RUN_ID")
    board = os.environ.get("HERMES_KANBAN_BOARD")
    if not card or not run_id:
        sys.exit("bridge: missing HERMES_KANBAN_TASK / HERMES_KANBAN_RUN_ID")

    # 议事卡分流(v1, ADR 0032):带 discuss skill 的卡不是"占位等人驱动",而是跑议事 driver
    # (oc-discuss --card-worker)。本进程 = 配置的 handoff_worker_cmd(单一入口),按 skill 二次分发
    # → 零改补丁、零改部署配置。driver 完成卡后本进程随之干净退出(卡已 done,不触发 crash 断路器)。
    info0 = K.get(card, board=board) or {}
    if DISCUSS_SKILL in (info0.get("skills") or []):
        import subprocess
        script = os.environ.get(
            "OC_DISCUSS_SCRIPT",
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "team", "scripts", "oc-discuss.py"))
        print(f"bridge {card}: discuss skill → 起议事 driver {os.path.basename(script)}")
        r = subprocess.run([sys.executable, os.path.abspath(script), "--card-worker"], env=dict(os.environ))
        sys.exit(r.returncode)

    interval = int(os.environ.get("OC_BRIDGE_INTERVAL_SECONDS", "120"))
    signal_poll = int(os.environ.get("OC_BRIDGE_SIGNAL_POLL_SECONDS", "5"))

    # 🔔 有卡派到 CC 侧 → 飞书提醒创始人"去 CC 处理"(ADR 0018:零 token 通知)。
    # 此处只跑一次/卡(一卡一 bridge 进程)= 天然去重;best-effort,失败绝不拖垮代持。
    try:
        import lark_notify
        info = K.get(card, board=board) or {}
        ok, ndetail = lark_notify.notify_card(card, info.get("title") or card, info.get("assignee"), board=board)
        print(f"bridge {card} feishu-notify: {'sent' if ok else 'skip'} ({ndetail})")
    except Exception as e:  # noqa: BLE001 — 通知与代持解耦
        print(f"bridge {card} feishu-notify error (ignored): {e}")

    action, detail = run(card, int(run_id), board=board, interval=interval, signal_poll=signal_poll)
    print(f"bridge {card} run {run_id} → {action}: {detail}")


if __name__ == "__main__":
    main()
