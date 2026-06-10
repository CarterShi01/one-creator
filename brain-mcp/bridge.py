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


def _kb():
    from hermes_cli import kanban_db as kb
    return kb


def tick(card, run_id, *, board=None, db_path=None):
    """ONE bridge step. Wall-clock-pure (no sleep) so it's unit-testable. Returns (action, detail):
      ('cancelled', reason) — run superseded → exit
      ('completed', result) — hand signalled done AND native completion committed
      ('blocked', reason)   — hand signalled blocked (or failed → blocked for review)
      ('continue', None)    — still waiting (heartbeat sent this tick)
    """
    kb = _kb()
    # 1. Heartbeat + atomic liveness/ownership (status='running' AND current_run_id=R).
    #    False ⇒ archived/reclaimed/re-planned ⇒ my run is dead. Don't act on stale signals.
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
        res = K.complete(card, sig.get("result") or "done (external hand)",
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
        return ("blocked", reason) if ok else ("cancelled", "run superseded during block")

    return ("continue", None)   # unknown sig kind → keep waiting


def _subscribe_founder(card, *, board=None, db_path=None):
    """On startup, subscribe the founder's notify chat (env OC_NOTIFY_PLATFORM / OC_NOTIFY_CHAT) so
    the NATIVE notifier pings them when this card reaches a terminal state. Best-effort: skipped if
    unconfigured; never blocks the bridge."""
    plat, chat = os.environ.get("OC_NOTIFY_PLATFORM"), os.environ.get("OC_NOTIFY_CHAT")
    if plat and chat:
        try:
            K.subscribe(card, plat, chat, board=board, db_path=db_path)
        except Exception:  # noqa: BLE001 — notification is best-effort, must not crash the bridge
            pass


def run(card, run_id, *, board=None, db_path=None, interval=900):
    """Bridge main loop: tick → sleep → repeat until terminal. BLOCKS — this is the live process
    that keeps the native run open. interval=15min gives a 4x margin under the 1h heartbeat-stale
    window (detect_stale_running), so host suspend / DB-lock jitter can't starve a heartbeat.
    Returns the terminal (action, detail)."""
    _subscribe_founder(card, board=board, db_path=db_path)   # 派活建订阅 (handoff notification)
    while True:
        action, detail = tick(card, run_id, board=board, db_path=db_path)
        if action != "continue":
            return (action, detail)
        time.sleep(interval)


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
    action, detail = run(card, int(run_id), board=board)
    print(f"bridge {card} run {run_id} → {action}: {detail}")


if __name__ == "__main__":
    main()
