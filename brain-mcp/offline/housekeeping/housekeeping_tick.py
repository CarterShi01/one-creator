#!/usr/bin/env python3
"""Cron entry for idle housekeeping (ADR 0009 — the deterministic remnant of the retired
reconcile loop). One sweep: reclaim crashed/stale running cards + promote dependency-ready
todos. **Zero spawn, zero orchestration** (discovery routing / re-plan belongs to Hermes chat).

Only needed for the IDLE case (no Hermes/CC activity): normal completion already promotes via
complete_task; this catches crashed-worker reclaim + non-completion-path promotes.

No argument sweeps every known board; an explicit board limits the pass to one.

Usage (Hermes no-agent cron,例:每 5 分钟):
    */5 * * * *  OC_HERMES_SRC=/opt/hermes /opt/hermes/.venv/bin/python \\
                 /one-creator/brain-mcp/offline/housekeeping/housekeeping_tick.py [board]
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


def _live_boards():
    """活板;算不出就退回全量 —— 漏扫会让真在跑的活没人打扫,宁可多扫。"""
    try:
        from workitem_boards import live_boards
        live = live_boards()
    except Exception:  # noqa: BLE001
        live = None
    return live if live is not None else (K.known_boards() or [])


def run_all(board=None, known_boards=None, sweep=None):
    """Sweep one explicit board, or every **live** board when omitted.

    ★ ADR 0087 修订:板粒度改成一个 WorkItem 一块之后,`known_boards()` 会随历史
      线性增长且**永不回落**(Hermes 没有删板原语)。而本函数是 **5 分钟一跳的 cron** ——
      再吃全量就等于每 5 分钟去 sweep 所有**已经结束**的活的板,成本只涨不落。
      所以缺省改成活板;`known_boards` 参数保留(测试注入 + 显式全量兜底)。
    """
    sweeper = sweep or HK.sweep
    if board:
        targets = [board]
    else:
        targets = list(dict.fromkeys((known_boards or _live_boards)() or []))
        if not targets:
            targets = [None]  # legacy/default board fallback
    results = [sweeper(board=target) for target in targets]
    return {"count": len(results), "ok": all(
        (item.get("records") or {}).get("ok") is not False for item in results),
        "boards": results}


def main():
    board = sys.argv[1] if len(sys.argv) > 1 else None
    print(json.dumps(run_all(board=board), ensure_ascii=False))


if __name__ == "__main__":
    main()
