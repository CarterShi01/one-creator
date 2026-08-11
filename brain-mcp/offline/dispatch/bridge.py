"""brain-mcp · bridge worker — external-hand execution AS a native Hermes worker.

⚠️ **退役中(2026-08-11)。本文件现在只剩一层 Hermes shim。**

它的另一件职责(议事卡 skill 分流)已随 ADR 0111 删除 —— 那是它唯一**不是**为了迁就
Hermes worker 生命周期而存在的东西。剩下的每一条约束(见下面 HARD CONSTRAINTS)
都是 `kanban_db` reclaim 逻辑的形状,而 ADR 0110 阶段 D 已经把它们逐条重建在别处:

    claim / run-id      → `work_lease.acquire` / `verify`
    heartbeat / reclaim → 租约 TTL + 过期淘汰
    手的 done/blocked   → `oc.db` 的 OUTBOX(`run_outbox`)
    complete 的守卫     → `work_lease.verify`(迟到的 complete 在那里被拒)

**为什么还没删**:开关 `OC_CARD_BACKEND` 默认仍是 `hermes`,而在那条路径上
**本文件仍是外部手唯一的执行载体**(经 `infra/build/patches/0001-kanban-handoff-worker.patch`
给 `_default_spawn` 加的那一支 + `hermes-home/config.yaml` 的 `kanban.handoff_worker_cmd`)。
先删它 = 打断在跑的系统。删除条件 = **开关翻默认 + 存量 Hermes 卡排空**。

⚠️ 删除时一并处理:`docs/TODO.md` 的「bridge.py 常驻进程堆积」(每张派发卡一个常驻阻塞
进程、`max_wait_seconds` 默认 None = 无超时,实测 1.4 小时堆 36 个)—— 那条 TODO 会随本文件消失。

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

# restructure: 本文件在 bridge/dispatch/(dispatcher spawn 的独立进程)→ 上溯找 brain-mcp 根 + import _paths
_R = os.path.dirname(os.path.abspath(__file__))
while _R != os.path.dirname(_R) and not os.path.isfile(os.path.join(_R, "_paths.py")):
    _R = os.path.dirname(_R)
sys.path.insert(0, _R)
import _paths  # noqa: F401,E402 — kanban_tools(domains/execution)·hermes_native(domains/execution)·lark_notify(bridge/housekeeping) 解析
import kanban_tools as K  # noqa: E402

_SRC = os.environ.get("OC_HERMES_SRC")
if _SRC and _SRC not in sys.path:
    sys.path.insert(0, _SRC)

DONE, BLOCKED, FAILED = "done", "blocked", "failed"
BRIDGE_SKILL = K.BRIDGE_SKILL   # cards carrying this skill spawn a bridge, not an LLM worker
# 注:`DISCUSS_SKILL` 随议事同步化删除(ADR 0111)—— 议事不再建卡,这里没有可分流的东西。

# 外部手报了 done 却没回传任何交接时,写进卡的 result(→ 成为下游子卡的 parent-handoff)的占位符。
# 关键:它必须**自描述**。旧值是 "done (external hand)",下游子卡会把这七个字当成上游的真实产出读
# (Hermes 刻意不传聊天上下文,子卡除了 parent-handoff 没有任何上游信息)——一个静默的信息造假。
# 这里改成明确声明"此处没有交接",让下游 worker 知道该去别处找,而不是据此推断。
MISSING_HANDOFF = (
    "⚠️ 上游外部手未回传交接(work_signal 只报了 done,未带 result/summary)。"
    "本段**不是**上游产出,不要据此推断上游做了什么;"
    "需要上游信息请查本卡的 run 日志/附件/评论,或问创始人。"
)


def _flag_missing_handoff(card, run_id, *, board=None, db_path=None):
    """把"外部手完成但没写交接"记成一条可审计的 OUTBOX 事件(ADR 0008)。

    为什么记事件而不是拒绝完成:活**确实**干完了,拒绝只会让卡挂到 7 天 max-wait 兜底再 auto-block
    ——惩罚错了对象,还把一次"交接质量问题"升级成"卡死"。所以照常完成,但让降级**可见**:
    events_since / board_digest / 座舱都能捞到,不再是静默失真。best-effort,绝不拖垮完成。"""
    try:
        K.emit_event(card, "status",
                     payload={"handoff": "missing",
                              "detail": "work_signal(done) 未带 result/summary — "
                                        "下游 parent-handoff 已降级为占位符"},
                     by="bridge", run_id=run_id, board=board, db_path=db_path)
    except Exception as e:  # noqa: BLE001 — 告警与完成解耦
        print(f"bridge {card}: 记录缺交接告警失败(已忽略): {e}")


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
        # ★ 卡间信息传递:`result` 与 `summary` 都透传给原生 complete —— 原生按
        # `handoff_summary = summary if summary is not None else result` 落 task_runs,子卡的
        # build_worker_context 自动注入每个 done parent 的这一段。此前这里只传 result(位置参数)、
        # summary 永远是 None,外部执行的卡因此**永远**走 else 回退,交接被压成一行字符串。
        result = (sig.get("result") or "").strip()
        summary = (sig.get("summary") or "").strip() or None
        if not result and not summary:
            result = MISSING_HANDOFF            # 自描述占位符,别让下游误读(见常量注释)
            _flag_missing_handoff(card, run_id, board=board, db_path=db_path)
        res = K.complete(card, result or summary, summary=summary,
                         expected_run_id=run_id, board=board, db_path=db_path)
        if res.get("ok"):
            return ("completed", result or summary)
        return ("cancelled", "run superseded during completion")   # lost the race; card moved on

    if kind in (BLOCKED, FAILED):
        reason = (sig.get("reason") or kind)
        if kind == FAILED:
            reason = f"external hand failed: {reason}"
        # run-id-guarded like complete(): a block that lost a reclaim race returns ok=False,
        # so we never sever a run we no longer own — we report 'cancelled' instead.
        ok = K.block(card, reason, expected_run_id=run_id, board=board, db_path=db_path).get("ok")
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

    # F11 修复(2026-07-14 实测:bridge 子进程 stdout 不进任何容器 docker logs,claim/通知全程无迹)——
    # 自持日志:print 同时 tee 到 $HERMES_HOME/logs/bridge/<日>.log,不再依赖 spawn 方的 stdout 去向。
    # best-effort:日志失败绝不影响代持主流程。
    try:
        import datetime
        _logdir = os.path.join(os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes"),
                               "logs", "bridge")
        os.makedirs(_logdir, exist_ok=True)
        _logf = open(os.path.join(_logdir, datetime.date.today().isoformat() + ".log"),
                     "a", encoding="utf-8", buffering=1)

        class _Tee:
            def __init__(self, *streams):
                self._streams = streams

            def write(self, s):
                for st in self._streams:
                    try:
                        st.write(s)
                    except Exception:
                        pass

            def flush(self):
                for st in self._streams:
                    try:
                        st.flush()
                    except Exception:
                        pass

        sys.stdout = _Tee(sys.stdout, _logf)
        sys.stderr = _Tee(sys.stderr, _logf)
        print(f"bridge {card} run {run_id} board={board} start "
              f"({datetime.datetime.now().isoformat(timespec='seconds')})")
    except Exception:
        pass

    # ★ 2026-08-11(ADR 0111):**议事卡分流已删除。**
    #   此前这里按 `discuss` skill 二次分发到 `oc-discuss.py --card-worker`。
    #   议事已改为同步执行(`/ask` 视角维的召集档),**不再建议事卡** —— 这条分支没有生产者了。
    #   删前实测:全部 139 个 kanban 库共 61 张 discuss 卡,**未终态 0 张**,不会遗留孤儿。
    #   这曾是 bridge 唯一一件**非 Hermes-shim** 的职责;它没了之后,
    #   本文件只剩那层代持 shim(见模块 docstring 的退役说明)。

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
