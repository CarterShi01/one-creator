#!/usr/bin/env python3
"""run-id 一致性接缝(ADR 0010)—— 领→run_id→collect/check + cancel 通道,隔离临时板。

守的接缝:
  · 领卡拿到 run 句柄(`run_id`);
  · 带**正确** run_id 收卡 → done;
  · 带**过期** run_id 收卡 → 原子拒绝,**且不写卡**;
  · cancel(=archive)一张在飞的卡 → run 关闭;`check_run` → alive=False;
    在飞的手带旧 run 晚到完成 → 弹回,板保持一致;
  · `check_run` 带活的 run_id → alive=True;
  · `emit_event` 带 run_id(事件是 run 作用域的)。

## 2026-08-11:判据换了源,守的东西一字没换(ADR 0112)

Hermes 版把 run 存在卡上的 `current_run_id` 列,守卫是 `complete_task WHERE
current_run_id=?` 这条 SQL。新执行面上**卡上没有也不该有 run 字段** ——
运行期事实写进 markdown 会与 `oc.db` 打架。权威换成 `work_lease` 的租约:

| 问题 | Hermes 版怎么答 | 现在怎么答 |
|---|---|---|
| 谁在飞 | 卡 `status == "running"` | 板上有一条**未过期的租约** |
| run 句柄从哪来 | `claim()` 的返回 | `LEASE.acquire()` 的返回 |
| 迟到的写怎么拒 | run-id 列比对(SQL 原子) | `LEASE.verify()`(事务内)|

⚠️ 有一处**语义差别**要看清,不是 bug:Hermes 的 `run_id` 是自增整数,所以
`rid + 999` 天然是个"过期的 run"。租约的 `run_id` 是**不透明句柄**
(`verify` 按 `str()` 比),没有"下一个"可言 —— 这里改用一个显式的异串。
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)

import backlog_backend as B  # noqa: E402
import kanban_backlog_run as R  # noqa: E402
import kanban_tools as K  # noqa: E402
import run_outbox  # noqa: E402
import work_lease as LEASE  # noqa: E402

results = []
P, U = "runid", "wi_guard"
BOARD = "%s/%s" % (P, U)
HOLDER = "u1/cc-a"


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _status(tid):
    """卡的当前状态,`archived` 单列一档。

    ⚠️ **`archived` 不是状态,是位置**(ADR 0110 §4-3:它是"在归档目录里"),OC 的状态
    闭集里根本没有它 —— 所以不能问 `get()["status"]`:`B.get_card` 是 `include_archive=True`
    的,归档卡照样查得到,而它 frontmatter 里存的仍是归档前那个状态(`To Do`)。
    正确的问法是"它还在不在活目录里"。
    """
    live = {str(c.get("id")) for c in B.list_cards(P, U)}
    if str(tid) not in live:
        return "archived"
    return K.get(tid, board=BOARD).get("status")


def main():
    if not B.binary():
        print("⏭  SKIP selftest_runid — 无 backlog 二进制(设 OC_BACKLOG_BIN 后可跑)")
        return 0
    d = tempfile.mkdtemp(prefix="oc-runid-")
    os.environ["OC_MEMORY_ROOT"] = d
    os.environ["OC_LEASE_DB"] = os.path.join(d, "oc.db")

    import memory_space  # noqa: PLC0415
    B.register_memory_space(projects=memory_space.projects, units=memory_space.units,
                            unit_dir=memory_space.unit_dir)
    R.register_run_plane(lease=LEASE, outbox=run_outbox)
    B.init_unit(P, U)

    # ---- 1) 领卡拿到 run 句柄 ----
    c = K.create("做迁移", assignee="dba", board=BOARD)["id"]      # 无依赖 → ready
    cl = LEASE.acquire(BOARD, c, HOLDER, "run-1")
    rid = cl.get("run_id")
    check("领卡回传 run_id", cl["ok"] and rid == "run-1", str(cl))
    check("★ 领卡**不把卡写成 running** —— 在飞是租约的事(ADR 0110 §⑨)",
          _status(c) == "ready", _status(c))

    # ---- 2) check_run ----
    chk = K.check_run(c, rid, board=BOARD)
    check("check_run(正确 run_id) → alive", chk["alive"] is True, str(chk)[:80])
    check("check_run(过期 run_id) → 停手",
          K.check_run(c, "run-superseded", board=BOARD)["alive"] is False)

    # ---- 3) 事件是 run 作用域的 ----
    rep = K.emit_event(c, "status", payload={"note": "干到一半"}, run_id=rid, board=BOARD)
    check("emit_event 带 run_id(run-scoped)", rep.get("ok") and rep.get("run_id") == rid, str(rep))

    # ---- 4) 过期 run 的完成被拒(一致性关键)----
    bad = K.complete(c, result="假装我完成了", expected_run_id="run-superseded",
                     board=BOARD, holder=HOLDER)
    check("过期 expected_run_id 的完成被拒(stale)",
          bad.get("stale") is True and not bad.get("ok"), str(bad)[:90])
    check("被拒后卡**没有**被写(无过期写入)", _status(c) == "ready", _status(c))
    # ★ 这一条 Hermes 版没有,新执行面必须有:`holder` 是租约的另一半判据。
    no_holder = K.complete(c, result="我没说我是谁", expected_run_id=rid, board=BOARD)
    check("★ 不带 holder 的完成被拒(fail-closed,不兜底成匿名持有者)",
          no_holder.get("ok") is False, str(no_holder)[:90])

    # ---- 5) 正确 run 的完成 → done ----
    good = K.complete(c, result="迁移 PR #9", expected_run_id=rid, board=BOARD, holder=HOLDER)
    check("正确 expected_run_id 的完成 → done", good.get("ok") is True and _status(c) == "done",
          str(good))

    # ---- 6) cancel 通道:作废在飞的卡 → run 关闭 → 晚到完成弹回 ----
    c2 = K.create("做报表", assignee="dev", board=BOARD)["id"]
    rid2 = LEASE.acquire(BOARD, c2, HOLDER, "run-2")["run_id"]
    canc = K.cancel(c2, board=BOARD)
    check("cancel(=archive)在飞的卡 → ok", canc["ok"] and _status(c2) == "archived", str(canc)[:70])
    check("★ cancel 不要求持有租约 —— 它是**接管**动作,否则永远撤不掉一只挂死的手",
          canc["ok"])
    check("cancel 后 check_run → alive=False(手该自停)",
          K.check_run(c2, rid2, board=BOARD)["alive"] is False)
    late = K.complete(c2, result="我还是跑完了", expected_run_id=rid2, board=BOARD, holder=HOLDER)
    check("被 cancel 的手晚到完成 → 弹回(stale)",
          late.get("stale") is True and not late.get("ok"), str(late)[:90])
    check("板保持一致:卡仍 archived,无过期 done 写入", _status(c2) == "archived")

    shutil.rmtree(d, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        return 1
    print("✅ run-id 一致性接缝(ADR 0010,判据换成租约):领→run_id→collect/check + cancel 通道 sound.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
