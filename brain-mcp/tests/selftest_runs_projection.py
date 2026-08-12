#!/usr/bin/env python3
"""Pass/fail cases for the cockpit's **read-only Runs projection** -- the shape and
filtering of `active_runs` / `closed_runs`.

Guards six things (the same business criteria, unchanged from the earlier Hermes era):
  - Only the three active statuses (running/ready/blocked) get projected; a done card
    should never appear on the "in flight" panel.
  - Both `depends_on` and `unlocks` point the right direction (the cockpit draws
    dependencies from these; drawing them backwards is worse than not drawing them at
    all).
  - `last_event` is each card's own most recent event, not the whole board's most recent
    event.
  - The three-way `holder` classification (blocked -> human, external hand -> external,
    everything else -> system) is decided purely from structural facts, never by
    interpreting body text.
  - `closed_runs` takes the most recent window and returns it oldest-to-newest.
  - `closed_runs` emits **metadata only** -- summary/error never leave, since they may
    contain body content.

## Fixtures moved from a fake Hermes library to the real current execution surface

Before this change, the file hand-rolled a SQLite database (four tables:
`tasks`/`task_links`/`task_events`/`task_runs`) plus a `FakeKB`, then monkeypatched
`K._open`. None of those four tables exist on the current execution surface: cards live
in Backlog markdown, and runs/events live in `oc.db`. **Continuing to feed it a fake
Hermes library would mean testing an implementation that no longer exists.**

Does not duplicate `selftest_kanban_run` case 9: that test covers "in-flight is decided
by lease, not status" specifically; of the six things guarded here, only the external
branch of the holder classification overlaps with it -- everything else has no coverage
anywhere else.

One deliberate semantic difference, not a bug: Hermes cards had a `skills` column, so the
`external` classification used to mean "carries the `external-bridge` skill, OR the
assignee is an external-hand role." **Backlog cards have no concept of skills at all**
(`backlog_backend.parse_card` never produces one), so on the current surface only the
second half of that condition is actually active. This test asserts against the current
surface's real behavior rather than pretending the first half is still alive.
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

P, U = "runsproj", "wi_runs"
BOARD = "%s/%s" % (P, U)
HOLDER = "u1/cc-a"

_ok = []


def check(name, cond, detail=""):
    _ok.append(bool(cond))
    print(("  ✓ " if cond else "  ✗ ") + name + (f"  — {detail}" if detail else ""))


def main():
    if not B.binary():
        print("⏭  SKIP selftest_runs_projection — 无 backlog 二进制(设 OC_BACKLOG_BIN 后可跑)")
        return 0
    d = tempfile.mkdtemp(prefix="oc-runs-")
    os.environ["OC_MEMORY_ROOT"] = d
    os.environ["OC_LEASE_DB"] = os.path.join(d, "oc.db")

    import memory_space  # noqa: PLC0415
    B.register_memory_space(projects=memory_space.projects, units=memory_space.units,
                            unit_dir=memory_space.unit_dir)
    # `dev` is an external-hand role; `cto` / `architect` are not -- the three-way holder classification depends on this.
    R.register_run_plane(lease=LEASE, outbox=run_outbox,
                         external_executor=lambda role: "claude-code" if role == "dev" else None)
    B.init_unit(P, U)

    # Graph: t7 -> t10 -> t11 (t10 depends on t7, t11 depends on t10), plus two
    # independent cards.
    #
    # t11 must NOT show up in the projection just by depending on t10: since t10
    #    hasn't reached a terminal status, t11 stays `todo` rather than `ready` and
    #    gets filtered out of the active three statuses. That's the DAG doing its
    #    job correctly, not the projection missing it. The `unlocks` edge is still
    #    testable regardless, since it's computed from ALL cards, not just the
    #    active ones -- don't conflate the two. So the `system` branch is verified
    #    separately, using its own independent ready card (`t_sys`).
    graph = B.create_graph(P, U, [
        {"title": "上游", "assignee": "dev"},                        # 0 -> t7
        {"title": "外部运行", "assignee": "dev", "depends_on": [0]},   # 1 -> t10
        {"title": "下游", "assignee": "dev", "depends_on": [1]},      # 2 -> t11
    ])
    check("[准备] 三卡链建成", graph.get("ok"), graph.get("error"))
    t7, t10, t11 = graph["ids"]
    t_sys = F.create("系统待调度", assignee="cto", board=BOARD)["id"]
    t12 = F.create("等待人输入", assignee="architect", board=BOARD)["id"]
    t13 = F.create("已完成不应出现", assignee="dev", board=BOARD)["id"]

    # statuses: t7 done (so t10 becomes ready), t12 blocked, t13 done
    F.set_status(t7, "done", board=BOARD)
    F.set_status(t12, "blocked", board=BOARD)
    F.set_status(t13, "done", board=BOARD)
    # t10 counts as in-flight because it has a lease -- not because the card's status is written as running.
    LEASE.acquire(BOARD, t10, HOLDER, 101)
    run_outbox.emit(BOARD, t10, "status", payload={"secret": "private"}, run_id=101)
    run_outbox.emit(BOARD, t12, "blocked", payload={"reason": "等人"})

    runs = R.active_runs(board=BOARD)["runs"]
    indexed = {item["card_id"]: item for item in runs}

    check("只投活跃三态(done 的两张不出现,依赖未满足的 t11 也不出现)",
          set(indexed) == {t10, t_sys, t12}, str(sorted(indexed)))
    # run_id is an opaque handle as far as leases are concerned (`verify` compares
    # via `str()`); it has no guaranteed type round-trip, so compare as strings.
    check("run_id 来自租约", str(indexed[t10]["run_id"]) == "101", str(indexed[t10]["run_id"]))
    check("依赖方向:t10 依赖 t7", indexed[t10]["depends_on"] == [t7], str(indexed[t10]["depends_on"]))
    check("下游方向:t10 解锁 t11(从全部卡算,不只从活的那几张)",
          indexed[t10]["unlocks"] == [t11], str(indexed[t10]["unlocks"]))
    last = indexed[t10]["last_event"] or {}
    check("last_event 是**这张卡**自己最新的那条",
          last.get("card") == t10 and last.get("kind") == "status", str(last)[:90])
    check("★ holder 三分类只按结构事实判(external/system/human)",
          [indexed[i]["holder"] for i in (t10, t_sys, t12)] == ["external", "system", "human"],
          str([indexed[i]["holder"] for i in (t10, t_sys, t12)]))
    check("★ 在飞不写进卡(t10 状态仍是 ready,不是 running)",
          indexed[t10]["status"] == "ready", indexed[t10]["status"])

    # -- closed_runs: derived from OUTBOX's terminal-status events -----------------
    run_outbox.emit(BOARD, t7, "done", payload={"by": "oc-workitem:wi_10"}, run_id=1)
    run_outbox.emit(BOARD, t13, "fail", payload={"error": "PRIVATE"}, run_id=2)
    run_outbox.emit(BOARD, t12, "done", payload={"summary": "PRIVATE"}, run_id=3)
    closed = R.closed_runs(board=BOARD, limit=2)["runs"]
    check("closed_runs 取最新窗口并按旧到新返回",
          [str(item["run_id"]) for item in closed] == ["2", "3"],
          str([i["run_id"] for i in closed]))
    check("★ closed_runs 只出 metadata(summary/error 不出境)",
          set(closed[0]) == {"board", "run_id", "card_id", "profile", "outcome",
                             "ended_at", "created_by"},
          str(sorted(closed[0])))
    check("closed_runs 的 outcome 是 done/fail 闭集",
          {i["outcome"] for i in R.closed_runs(board=BOARD)["runs"]} <= {"done", "fail"})

    shutil.rmtree(d, ignore_errors=True)
    failed = len(_ok) - sum(_ok)
    print(f"runs projection selftest: {sum(_ok)} 过 · {failed} 败")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
