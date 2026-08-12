#!/usr/bin/env python3
"""座舱 Runs **只读投影**的红绿例 —— `active_runs` / `closed_runs` 的形状与筛法。

守的六件(与 Hermes 时代逐字相同的业务判据):
  · 只投**活跃三态**(running/ready/blocked),done 的卡不该出现在"在飞"面板上;
  · `depends_on` / `unlocks` 两个方向都对(座舱靠它画依赖,画反了比不画更坏);
  · `last_event` 是**每张卡各自最新的一条**,不是全板最新那条;
  · `holder` 三分类只按**结构事实**判(blocked→human · 外部手→external · 其余→system),
    不解释正文;
  · `closed_runs` 取**最新窗口**并按旧到新返回;
  · `closed_runs` **只出 metadata** —— summary/error 一律不出境(它们可能含正文)。

## 2026-08-11:夹具从假 Hermes 库迁到真的新执行面(ADR 0112)

改造前这个文件手搓一个 SQLite(`tasks`/`task_links`/`task_events`/`task_runs` 四张表)
+ 一个 `FakeKB`,再 monkeypatch `K._open`。新执行面上这四张表都不存在:卡在 Backlog
markdown、run 与事件在 `oc.db`。**继续喂假 Hermes 库等于测一个已经不在的实现。**

★ 与 `selftest_kanban_run` ⑨ 不重复:那边测的是「在飞判据是租约不是 status」这一条;
  上面六件里除 holder 的 external 那一档外,其余在别处**都没有覆盖**。

⚠️ 一处**必然的语义差别**,不是 bug:Hermes 卡上有 `skills` 列,所以 `external` 判据
   是「带 `external-bridge` skill **或** assignee 是外部手角色」。**Backlog 卡没有
   skills 这个概念**(`backlog_backend.parse_card` 不产出它),所以新面上只有后半条
   在起作用。这里按新面的事实断言,不假装前半条还活着。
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
    # `dev` 是外部手角色,`cto` / `architect` 不是 —— holder 三分类靠它。
    R.register_run_plane(lease=LEASE, outbox=run_outbox,
                         external_executor=lambda role: "claude-code" if role == "dev" else None)
    B.init_unit(P, U)

    # 图:t7 → t10 → t11(t10 依赖 t7,t11 依赖 t10),外加两张独立卡。
    #
    # ⚠️ t11 **不能**只靠依赖 t10 就出现在投影里:t10 没进终态 ⇒ t11 是 `todo` 而不是
    #    `ready` ⇒ 被活跃三态筛掉。这正是 DAG 在起作用,不是投影漏了它。
    #    而 `unlocks` 那条边照样测得到 —— 它是从**全部**卡算出来的,不只从活的那几张,
    #    两件事别混。所以 `system` 那一档另用一张独立的 ready 卡(`t_sys`)来验。
    graph = B.create_graph(P, U, [
        {"title": "上游", "assignee": "dev"},                        # 0 → t7
        {"title": "外部运行", "assignee": "dev", "depends_on": [0]},   # 1 → t10
        {"title": "下游", "assignee": "dev", "depends_on": [1]},      # 2 → t11
    ])
    check("[准备] 三卡链建成", graph.get("ok"), graph.get("error"))
    t7, t10, t11 = graph["ids"]
    t_sys = F.create("系统待调度", assignee="cto", board=BOARD)["id"]
    t12 = F.create("等待人输入", assignee="architect", board=BOARD)["id"]
    t13 = F.create("已完成不应出现", assignee="dev", board=BOARD)["id"]

    # 状态:t7 done(于是 t10 变 ready)· t12 blocked · t13 done
    F.set_status(t7, "done", board=BOARD)
    F.set_status(t12, "blocked", board=BOARD)
    F.set_status(t13, "done", board=BOARD)
    # t10 在飞 = **有一条租约**(不是把卡写成 running)。
    LEASE.acquire(BOARD, t10, HOLDER, 101)
    run_outbox.emit(BOARD, t10, "status", payload={"secret": "private"}, run_id=101)
    run_outbox.emit(BOARD, t12, "blocked", payload={"reason": "等人"})

    runs = R.active_runs(board=BOARD)["runs"]
    indexed = {item["card_id"]: item for item in runs}

    check("只投活跃三态(done 的两张不出现,依赖未满足的 t11 也不出现)",
          set(indexed) == {t10, t_sys, t12}, str(sorted(indexed)))
    # run_id 对租约是**不透明句柄**(`verify` 按 `str()` 比),不保证类型往返 —— 按串比。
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

    # ── closed_runs:从 OUTBOX 的终态事件派生 ────────────────────────────────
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
