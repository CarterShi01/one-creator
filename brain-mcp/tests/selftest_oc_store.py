"""brain-mcp · oc_store 底座的红绿例(ADR 0097 · W0)。

守四件事:
  ① 建库/建表幂等,重连不重复建;
  ② PRAGMA 真的生效(WAL / foreign_keys / busy_timeout)—— 设了没生效是最静默的一种失败;
  ③ `BEGIN IMMEDIATE` 事务出异常时**回滚**,不留半截数据;
  ④ 路径解析跟着家走(与全仓其余 store 同一条规则),`OC_DB_PATH` 能钉死。
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

import oc_store as S  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


_TMP = tempfile.mkdtemp(prefix="oc-store-selftest-")
_saved = {k: os.environ.get(k) for k in ("OC_DB_PATH", "OC_DB_HOME", "HERMES_HOME", "OC_MULTI_HOME")}

try:
    # ── ① 建库 / 幂等 ────────────────────────────────────────────────────
    db = os.path.join(_TMP, "a", "oc.db")
    os.environ["OC_DB_PATH"] = db
    S.reset_init_cache()

    with S.connect_closing() as conn:
        check("首连建库(父目录自动创建)", os.path.isfile(db))
        check("schema_version = %d" % S.SCHEMA_VERSION,
              S.schema_version(conn) == S.SCHEMA_VERSION, S.schema_version(conn))
        names = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        check("五张表都在", set(S.TABLES) <= names, sorted(names))
        check("空库计数全 0", set(S.table_counts(conn).values()) == {0}, S.table_counts(conn))

    # 重连:migrate 不该再跑一遍(幂等 + 缓存);再次 migrate 也不能炸
    with S.connect_closing() as conn:
        check("重连仍是同一版本", S.schema_version(conn) == S.SCHEMA_VERSION)
        S.migrate(conn)
        S.migrate(conn)
        check("migrate 幂等(连跑两次不炸、计数不变)", set(S.table_counts(conn).values()) == {0})

    # ── ② PRAGMA 真的生效 ───────────────────────────────────────────────
    with S.connect_closing() as conn:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        check("journal_mode = wal", str(mode).lower() == "wal", mode)
        fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        check("foreign_keys 开", int(fk) == 1, fk)
        bt = conn.execute("PRAGMA busy_timeout").fetchone()[0]
        check("busy_timeout = 10000", int(bt) == 10000, bt)
        sync = conn.execute("PRAGMA synchronous").fetchone()[0]
        check("synchronous = FULL(=2)", int(sync) == 2, sync)

    # ── ③ 事务语义 ──────────────────────────────────────────────────────
    with S.connect_closing() as conn:
        with S.txn(conn):
            conn.execute("INSERT INTO session(id, updated_at, doc) VALUES (?,?,?)",
                         ("s1", "2026-01-01", "{}"))
        check("提交后可见", conn.execute("SELECT count(*) FROM session").fetchone()[0] == 1)

        class Boom(RuntimeError):
            pass

        try:
            with S.txn(conn):
                conn.execute("INSERT INTO session(id, updated_at, doc) VALUES (?,?,?)",
                             ("s2", "2026-01-01", "{}"))
                raise Boom()
        except Boom:
            pass
        check("异常回滚,不留半截数据",
              conn.execute("SELECT count(*) FROM session").fetchone()[0] == 1,
              conn.execute("SELECT count(*) FROM session").fetchone()[0])

        # 唯一约束照常抛(不是被 txn 吞掉)
        raised = False
        try:
            with S.txn(conn):
                conn.execute("INSERT INTO session(id, updated_at, doc) VALUES (?,?,?)",
                             ("s1", "2026-01-01", "{}"))
        except sqlite3.IntegrityError:
            raised = True
        check("唯一约束冲突照常抛", raised)

    # ── ③b 跨线程:连接不共享,各开各的(brain-mcp 是多线程宿主)────────────
    errors = []

    def worker(n):
        try:
            with S.connect_closing() as c:
                with S.txn(c):
                    c.execute("INSERT INTO session(id, updated_at, doc) VALUES (?,?,?)",
                              ("t%d" % n, "2026-01-01", "{}"))
        except Exception as e:  # noqa: BLE001
            errors.append("%s: %s" % (type(e).__name__, e))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    check("8 线程并发写不报错", not errors, errors[:3])
    with S.connect_closing() as conn:
        check("并发 8 条全部落库",
              conn.execute("SELECT count(*) FROM session WHERE id LIKE 't%'").fetchone()[0] == 8)

    # ── ④ 路径解析 ──────────────────────────────────────────────────────
    check("OC_DB_PATH 钉死路径", S.db_path() == os.path.abspath(db), S.db_path())

    del os.environ["OC_DB_PATH"]
    os.environ["OC_DB_HOME"] = os.path.join(_TMP, "home-b")
    check("OC_DB_HOME → <home>/oc.db",
          S.db_path() == os.path.join(_TMP, "home-b", "oc.db"), S.db_path())

    del os.environ["OC_DB_HOME"]
    os.environ["HERMES_HOME"] = os.path.join(_TMP, "home-c")
    os.environ.pop("OC_MULTI_HOME", None)
    check("多家模式关 → 基础 home 下的 oc.db",
          S.db_path().endswith(os.path.join("home-c", "oc.db")), S.db_path())

    # 多家模式开 + principal → 落到那个人的家(与其余 store 同一条规则)
    os.environ["OC_MULTI_HOME"] = "1"
    try:
        import home as HOME
        expect = os.path.join(HOME.home_for("alice"), "oc.db")
        check("多家模式开 → <home>/users/alice/oc.db",
              S.db_path(principal="alice") == expect, S.db_path(principal="alice"))
        check("路径里确实带用户段", "alice" in S.db_path(principal="alice"))
    except Exception as e:  # noqa: BLE001
        check("多家解析可用", False, e)

    # ── ⑤ 版本倒挂必须炸(回滚代码但没回滚库)────────────────────────────
    os.environ.pop("OC_MULTI_HOME", None)
    future = os.path.join(_TMP, "future.db")
    conn = sqlite3.connect(future)
    conn.execute("PRAGMA user_version=%d" % (S.SCHEMA_VERSION + 5))
    conn.commit()
    conn.close()
    raised = False
    try:
        with sqlite3.connect(future) as c:
            S.migrate(c)
    except RuntimeError:
        raised = True
    check("库版本高于代码 → 抛(不静默降级)", raised)

finally:
    shutil.rmtree(_TMP, ignore_errors=True)
    for k, v in _saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    S.reset_init_cache()

print("\noc_store selftest: %d 过 · %d 败" % (sum(_ok), len(_ok) - sum(_ok)))
sys.exit(0 if all(_ok) else 1)
