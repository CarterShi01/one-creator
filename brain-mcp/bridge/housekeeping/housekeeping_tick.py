#!/usr/bin/env python3
"""Cron entry for idle housekeeping (ADR 0009 — the deterministic remnant of the retired
reconcile loop). One sweep: reclaim crashed/stale running cards + promote dependency-ready
todos. **Zero spawn, zero orchestration** (discovery routing / re-plan belongs to Hermes chat).

Only needed for the IDLE case (no Hermes/CC activity): normal completion already promotes via
complete_task; this catches crashed-worker reclaim + non-completion-path promotes.

No argument sweeps every known board; an explicit board limits the pass to one.

Usage (Hermes no-agent cron,例:每 5 分钟):
    */5 * * * *  OC_HERMES_SRC=/opt/hermes /opt/hermes/.venv/bin/python \\
                 /one-creator/brain-mcp/bridge/housekeeping/housekeeping_tick.py [board]
"""
import json
import os
import sys

# restructure: 上溯找 brain-mcp 根 + import _paths(housekeeping 同目录;其依赖跨 native/ 域)
_R = os.path.dirname(os.path.abspath(__file__))
while _R != os.path.dirname(_R) and not os.path.isfile(os.path.join(_R, "_paths.py")):
    _R = os.path.dirname(_R)
sys.path.insert(0, _R)
import _paths  # noqa: F401,E402
import housekeeping as HK  # noqa: E402
import kanban_tools as K  # noqa: E402


def _reconcile_tasks():
    try:
        import task_reconcile
        return task_reconcile.reconcile()
    except Exception as error:  # noqa: BLE001 -- legacy board maintenance remains available
        return {"ok": False, "error": "%s: %s" % (type(error).__name__, str(error)[:180])}


def run_all(board=None, known_boards=None, sweep=None, task_reconcile=None):
    """Sweep one explicit board, or every known board when omitted."""
    sweeper = sweep or HK.sweep
    if board:
        targets = [board]
    else:
        targets = list(dict.fromkeys((known_boards or K.known_boards)() or []))
        if not targets:
            targets = [None]  # legacy/default board fallback
    results = [sweeper(board=target) for target in targets]
    tasks = (task_reconcile or _reconcile_tasks)()
    return {"count": len(results), "ok": all(
        (item.get("records") or {}).get("ok") is not False for item in results)
        and tasks.get("ok") is not False,
        "boards": results, "tasks": tasks}


def main():
    board = sys.argv[1] if len(sys.argv) > 1 else None
    print(json.dumps(run_all(board=board), ensure_ascii=False))


if __name__ == "__main__":
    main()
