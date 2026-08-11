#!/usr/bin/env python3
"""Offline selftest for ADR 0010 — grafting Hermes's run-id consistency onto external hands.

Proves the SEAM (claim→run_id→complete/check) + the CANCEL channel on a temp board:
  · claim returns run_id (the hand's run handle).
  · complete with the CORRECT expected_run_id → done.
  · complete with a STALE expected_run_id → atomically REJECTED (Hermes run-id guard), no write.
  · cancel(=archive) a running card → run closed; check_run → alive=False;
    the in-flight hand's late complete(expected_run_id=old) → bounces (no stale write).
  · check_run with the live run_id on a running card → alive=True.
  · report carries run_id (event is run-scoped).
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
os.environ["OC_CARD_BACKEND"] = "hermes"  # noqa: E402 — ★ 本文件测的是 **Hermes 后端本身**
# (夹具是 `db_path=` / `kb.*`),所以显式钉后端,不跟随全局默认。ADR 0110 把默认翻成 backlog
# 之后这条是它继续有效的原因 —— Hermes 仍是回滚路径,它的闸不该随默认漂而失效。
# ⚠️ 必须在 `import kanban_tools` **之前**:那个开关在 import 期求值(模块末尾的条件 import *)。
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)
os.environ.setdefault("OC_HERMES_SRC", os.path.join(HERE, "..", "..", "vendor", "hermes-agent"))
import kanban_tools as K  # noqa: E402
from hermes_cli import kanban_db as kb  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _status(db, tid):
    with K._open(None, db) as conn:
        t = kb.get_task(conn, tid)
        return t.status if t else None


def main():
    d = tempfile.mkdtemp()
    db = os.path.join(d, "kanban.db")
    kb.connect(kb.Path(db)).close()

    # ---- 1) claim returns run_id ----
    c = K.create("做迁移", assignee="dba", db_path=db)["id"]   # no parents → ready
    cl = K.claim(c, db_path=db)
    rid = cl.get("run_id")
    check("claim 回传 run_id", cl["ok"] and isinstance(rid, int) and rid > 0, str(cl))
    check("claim 后卡 = running", _status(db, c) == "running")

    # ---- 2) check_run with live run_id → alive ----
    chk = K.check_run(c, rid, db_path=db)
    check("check_run(正确 run_id) → alive", chk["alive"] is True, str(chk)[:70])
    check("check_run(过期 run_id) → 停手", K.check_run(c, rid + 999, db_path=db)["alive"] is False)

    # ---- 3) report is run-scoped ----
    rep = K.emit_event(c, "status", payload={"note": "干到一半"}, run_id=rid, db_path=db)
    check("report 带 run_id(run-scoped)", rep.get("ok") and rep.get("run_id") == rid)

    # ---- 4) STALE complete bounces (the consistency crux) ----
    bad = K.complete(c, result="假装我完成了", expected_run_id=rid + 999, db_path=db)
    check("过期 expected_run_id 的完成被拒(stale)", bad.get("stale") is True and not bad.get("ok"),
          str(bad)[:70])
    check("被拒后卡仍 running(无过期写入)", _status(db, c) == "running")

    # ---- 5) correct complete → done ----
    good = K.complete(c, result="迁移 PR #9", expected_run_id=rid, db_path=db)
    check("正确 expected_run_id 的完成 → done", good.get("ok") is True and _status(db, c) == "done")

    # ---- 6) CANCEL channel: archive a running card → run closed → late complete bounces ----
    c2 = K.create("做报表", assignee="dev", db_path=db)["id"]
    rid2 = K.claim(c2, db_path=db)["run_id"]
    canc = K.cancel(c2, db_path=db)
    check("cancel(=archive) running 卡 → ok", canc["ok"] and _status(db, c2) == "archived", str(canc)[:60])
    check("cancel 后 check_run → alive=False(手该自停)", K.check_run(c2, rid2, db_path=db)["alive"] is False)
    late = K.complete(c2, result="我还是跑完了", expected_run_id=rid2, db_path=db)
    check("被 cancel 的手晚到完成 → 弹回(stale)", late.get("stale") is True and not late.get("ok"))
    check("板保持一致:卡仍 archived,无过期 done 写入", _status(db, c2) == "archived")

    shutil.rmtree(d, ignore_errors=True)
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp run-id 一致性接缝(ADR 0010):claim→run_id→complete/check + cancel 通道 sound.")


if __name__ == "__main__":
    main()
