"""brain-mcp · housekeeping — the deterministic remnant of the RETIRED reconcile outer loop.

ADR 0009 退役了 headless 自动 reconcile 编排环(它其实是偷偷造的第二个编排器)。**编排**(路由
discovery、re-plan)归 **Hermes chat**(它是 ① 编排环、board 的唯一控制写者)。这里只留**确定性、
可幂等重复、零编排、零 spawn** 的杂活,供 Hermes 调用或 housekeeping_tick.py(cron)在 idle 时跑:

  - release_stale_claims : 崩溃/超时的 running → 退回 ready(关掉自动派发后无人 reclaim 的那块)。
  - recompute_ready      : 父卡 done → promote todo→ready 的周期兜底(普通完成链 complete_task 已 promote,
                           这里兜崩溃 reclaim 与非完成路径)。
    - run outcome records : 已关闭的原生 task_runs → metadata-only Records(幂等,不复制正文)。

手→board 的反馈仍走 outbox(kanban_tools.report/emit_event/events_since);它被 **Hermes 读**(对话中
原生读 board/events)或外层 poller 推送,**不再被 headless tick 消费**。
"""
import os
import sys

# restructure: 本文件在 bridge/housekeeping/ → 上溯找 brain-mcp 根 + import _paths(kanban_tools/hermes_native 跨域)
_R = os.path.dirname(os.path.abspath(__file__))
while _R != os.path.dirname(_R) and not os.path.isfile(os.path.join(_R, "_paths.py")):
    _R = os.path.dirname(_R)
sys.path.insert(0, _R)
import _paths  # noqa: F401,E402
import kanban_tools as K  # noqa: E402
import run_outcomes as RUNS  # noqa: E402

def _kb():
    import hermes_native  # ADR 0033:经反腐层取 kanban_db(唯一 import 站点;path 设置归它)
    return hermes_native.kb()


def sweep(*, board=None, db_path=None):
    """One deterministic pass: board maintenance + run receipt materialization.

    Records failure is isolated: reclaim/promote still succeed and the returned
    ``records.ok`` exposes the failed side effect for doctor/cron diagnostics.
    """
    kb = _kb()
    with K._open(board, db_path) as conn:
        reclaimed = kb.release_stale_claims(conn)
        promoted = kb.recompute_ready(conn)
    try:
        records = {"ok": True, **RUNS.sync(board=board, db_path=db_path)}
    except Exception as exc:  # noqa: BLE001 — maintenance must not become all-or-nothing
        records = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:200]}
    return {"board": K._label(board, db_path), "reclaimed": reclaimed, "promoted": promoted,
            "records": records,
            "note": "housekeeping(ADR 0009):reclaim 崩溃/超时卡 + promote 依赖就绪;零 spawn、无编排。"
                    "终态回执只投 task_runs metadata;discovery 路由 / re-plan 归 Hermes chat。"}
