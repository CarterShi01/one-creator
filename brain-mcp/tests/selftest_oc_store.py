"""brain-mcp · pass/fail cases for the oc_store foundation.

Guards four things:
  1. creating the database/tables is idempotent -- reconnecting never
     re-creates them;
  2. PRAGMAs actually take effect (WAL / foreign_keys / busy_timeout) --
     setting one that silently doesn't apply is the quietest possible
     failure;
  3. a `BEGIN IMMEDIATE` transaction **rolls back** on exception, leaving no
     half-written data behind;
  4. the production path must come from Storage; `OC_DB_PATH` exists only as
     an explicit pin for isolated tests.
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
_saved = {k: os.environ.get(k) for k in ("OC_DB_PATH", "OC_STORAGE_ROOT")}

try:
    # -- 1. create database / idempotency --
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

    # reconnect: migrate shouldn't run again (idempotent + cached); calling migrate again must not blow up either
    with S.connect_closing() as conn:
        check("重连仍是同一版本", S.schema_version(conn) == S.SCHEMA_VERSION)
        S.migrate(conn)
        S.migrate(conn)
        check("migrate 幂等(连跑两次不炸、计数不变)", set(S.table_counts(conn).values()) == {0})

    # -- 2. PRAGMAs actually take effect --
    with S.connect_closing() as conn:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        check("journal_mode = wal", str(mode).lower() == "wal", mode)
        fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        check("foreign_keys 开", int(fk) == 1, fk)
        bt = conn.execute("PRAGMA busy_timeout").fetchone()[0]
        check("busy_timeout = 10000", int(bt) == 10000, bt)
        sync = conn.execute("PRAGMA synchronous").fetchone()[0]
        check("synchronous = FULL(=2)", int(sync) == 2, sync)

    # -- 3. transaction semantics --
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

        # the unique constraint still raises normally (not swallowed by the txn)
        raised = False
        try:
            with S.txn(conn):
                conn.execute("INSERT INTO session(id, updated_at, doc) VALUES (?,?,?)",
                             ("s1", "2026-01-01", "{}"))
        except sqlite3.IntegrityError:
            raised = True
        check("唯一约束冲突照常抛", raised)

    # -- 3b. cross-thread: connections aren't shared, each thread opens its own (brain-mcp is a multi-threaded host) --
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

    # -- 4. path resolution --
    check("OC_DB_PATH 钉死路径", S.db_path() == os.path.abspath(db), S.db_path())

    del os.environ["OC_DB_PATH"]
    os.environ.pop("OC_STORAGE_ROOT", None)
    raised = False
    try:
        S.db_path(principal="alice")
    except RuntimeError:
        raised = True
    check("未接 Storage 且无测试 pin → 响亮失败", raised)

    # -- 5. a version rollback must blow up (code rolled back but database wasn't) --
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
