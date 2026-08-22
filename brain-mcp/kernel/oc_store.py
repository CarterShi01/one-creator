"""brain-mcp · native/store/oc_store —— 中央运行态兼容门面。

运行态模块一律 `import oc_store` → `oc_store.connect()`；生产连接委托
`object_store` 打开 Storage `oc.object-db`，不自己拼路径、不形成第二套 migration。
本文件内的旧 schema 只保留给显式隔离测试与历史导出工具。

## 边界(别混)

- 本模块只管**连接 / 事务 / 建表 / 版本**。业务语义(WorkItem 的 revision OCC、records 的
  append-only)在各自的 store 里,不在这里。
- 它不存 Card 正文；Card/DAG 在 Storage `work.unit` 的 Backlog Markdown。
- 已退役的 Hermes `kanban.db` 不是兼容或回滚后端。

## 为什么每次开一个新连接而不是全局连一个

`sqlite3` 的连接默认**不跨线程**(`check_same_thread`),而 brain-mcp 是 starlette +
`asyncio.to_thread` 的多线程宿主 —— 存一个全局连接就要么加锁串行化、要么开
`check_same_thread=False` 然后自己保证互斥,两条都比"用完就关"更容易出错。
实测(见摸排底稿):路径首连之后再连 **0.79 ms**,而首连的 7.02 ms 只付一次
(`_INITIALIZED_PATHS` 缓存,与上游 `kanban_db.connect()` 同款)。

一次构建里要连几百次的热路径,由调用方自己持有连接(W5 的 `BuildContext`),
而不是让本模块猜什么时候该复用。
"""
import contextlib
import os
import sqlite3
import sys
import threading

import storage_port
import object_store

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

DB_FILENAME = "oc.db"
SCHEMA_VERSION = 6

# 路径 → 已建表。与上游 `kanban_db._INITIALIZED_PATHS` 同款:建表是幂等的,
# 但每次连接都跑一遍 `executescript` 要 ~6 ms,而它只在进程首次碰这个库时有意义。
_INITIALIZED = set()
_INIT_LOCK = threading.Lock()

_BUSY_TIMEOUT_MS = 10000


SCHEMA_SQL = """
-- ⚠️ `id` 刻意**不加 UNIQUE**。契约说 WorkItem id 全局唯一,而 `workitem_store` 今天
--    允许同一 id 建在两个 project 下、到 `get_by_id()` 才 fail-closed 成 WorkItemCorrupt。
--    加约束会把错误提前到 create() —— 那更安全,但它是**语义变更**,而 W2 的安全论证
--    押在"契约没变"上。同时改存储引擎和不变式,出了问题归因不了。见 docs/TODO.md。
CREATE TABLE IF NOT EXISTS workitem (
  ref            TEXT PRIMARY KEY,
  id             TEXT NOT NULL,
  project        TEXT NOT NULL,
  status         TEXT NOT NULL,
  owner          TEXT NOT NULL DEFAULT '',
  board_ref      TEXT,
  root_card_ref  TEXT,
  binding_state  TEXT,
  revision       INTEGER NOT NULL,
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL,
  doc            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_wi_id          ON workitem(id);
CREATE INDEX IF NOT EXISTS ix_wi_status      ON workitem(status);
CREATE INDEX IF NOT EXISTS ix_wi_proj_status ON workitem(project, status);
CREATE INDEX IF NOT EXISTS ix_wi_owner       ON workitem(owner);
CREATE INDEX IF NOT EXISTS ix_wi_board       ON workitem(board_ref);
CREATE INDEX IF NOT EXISTS ix_wi_updated     ON workitem(updated_at DESC);

-- ★ `owner` 列是 storage-convergence M4 补的。此前 `record` 是**唯一没有 owner 列**的
--   运行期表(`workitem` 有、`session` 有),而 `records_api` 又零归属闸、快照也不裁 ——
--   四层都没有,于是任何已认证用户 `record_list` 能拿到全部用户的回执,
--   含 `actor: principal://<别人>` 与 `target_refs: workitem://<别人的项目>/<id>`
--   (= 别人 WorkItem 的存在性与 id)。这直接违反 ADR 0091 §2「运行期恒有唯一 owner」。
--
-- ⚠️ 默认 `''` = **未归属**,不是"属于创始人"(同 `ownership.owner_of` 纪律)。
--   存量行升级后都是 `''`;`list_(principal=…)` 对它们的处置见 `records_tools`。
CREATE TABLE IF NOT EXISTS record (
  seq        INTEGER PRIMARY KEY AUTOINCREMENT,
  id         TEXT NOT NULL UNIQUE,
  at         TEXT NOT NULL,
  kind       TEXT,
  actor      TEXT,
  target_ref TEXT,
  outcome    TEXT,
  owner      TEXT NOT NULL DEFAULT '',
  owner_ref  TEXT NOT NULL DEFAULT 'principal://founder',
  doc        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_rec_at    ON record(at DESC);
CREATE INDEX IF NOT EXISTS ix_rec_owner ON record(owner, seq DESC);
CREATE INDEX IF NOT EXISTS ix_rec_owner_ref ON record(owner_ref, seq DESC);

-- Approval facts are separate from Records' intentionally metadata-only
-- receipt document.  The digest is enough to bind a confirmation to an exact
-- canonical command without persisting its body; consumption is an atomic
-- state transition guarded by the same database transaction as verification.
CREATE TABLE IF NOT EXISTS approval_binding (
  binding_id     TEXT PRIMARY KEY,
  owner_ref      TEXT NOT NULL,
  mutation       TEXT NOT NULL,
  command_digest TEXT NOT NULL,
  target_digest  TEXT NOT NULL,
  source         TEXT NOT NULL,
  receipt_id     TEXT NOT NULL UNIQUE,
  created_at     TEXT NOT NULL,
  expires_at     TEXT NOT NULL,
  consumed_at    TEXT
);
CREATE INDEX IF NOT EXISTS ix_approval_binding_owner
  ON approval_binding(owner_ref, binding_id);

-- ⚠️ acquired_at/expires_at 是 **REAL**(epoch 秒),不是 TEXT —— 与旧 JSON 实现的
--    `{"ts": time.time(), ...}` 同一个类型。曾经错声明成 TEXT,SQLite 的列类型亲和性
--    会把插入的浮点数**静默转成字符串**,读回来再做算术直接抛 TypeError
--    (被 `split_and_acquire` 的 fail-closed 兜底吞掉,表现成"莫名其妙一张都不派")。
CREATE TABLE IF NOT EXISTS work_lease (
  owner_ref   TEXT NOT NULL DEFAULT 'principal://founder',
  board       TEXT NOT NULL,
  card_id     TEXT NOT NULL,
  holder      TEXT,
  run_id      TEXT,
  acquired_at REAL,
  expires_at  REAL,
  PRIMARY KEY (owner_ref, board, card_id)
);
CREATE INDEX IF NOT EXISTS ix_lease_expiry ON work_lease(expires_at);

-- owner/created_at 拆成列(而不是只塞进 doc):`create()` 的按 owner 收上限
-- (MAX_SESSIONS_PER_OWNER)要按创建顺序淘汰最旧的,拆出来才能一条索引查询做完,
-- 不必反序列化整表逐条 json_extract。
CREATE TABLE IF NOT EXISTS session (
  id         TEXT PRIMARY KEY,
  owner      TEXT NOT NULL DEFAULT '',
  owner_ref  TEXT NOT NULL DEFAULT 'principal://founder',
  created_at TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL,
  doc        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_session_owner   ON session(owner, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_session_updated ON session(updated_at DESC);

-- ── OUTBOX(ADR 0008 表 A · ADR 0110 阶段 D)────────────────────────────────
-- 内环自陈事件流。**这张表接替 Hermes 的 `task_events`** —— 换看板之前那句
-- 「task_events 本就是 append-only 事件日志,直接当 outbox」(`kanban_tools.py`)
-- 成立的前提是 Hermes 还在当真相源;卡搬到 Backlog 之后,Backlog **没有事件概念**,
-- 事件流必须自己有落点,否则新卡的事件游标恒空(静默失真,不报错)。
--
-- ⚠️ **`board` 列是必需的,这是与 Hermes 版最要紧的一处结构差别。**
--    Hermes 是**一块板一个 SQLite 文件**,所以那边的「board-wide 读」= 整个文件,
--    SQL 里根本没有 board 谓词。`oc.db` 是**全局一个库**,同一张表里躺着所有板的事件 ——
--    读的时候不带 board 过滤,就会把别的板(乃至别的项目)的事件串给调用方。
--    所有读写一律带 board。
--
-- `id` 用 AUTOINCREMENT:`events_since` 的语义是「id > 游标,oldest-first」,
-- 需要**单调不复用**的序号。普通 rowid 在删行后会重用,会让游标倒退、漏读事件。
-- (本表 append-only、不删行,但游标契约不该押在"我们永远不删"这条纪律上。)
CREATE TABLE IF NOT EXISTS run_event (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_ref  TEXT NOT NULL DEFAULT 'principal://founder',
  board      TEXT NOT NULL,
  card_id    TEXT NOT NULL,
  kind       TEXT NOT NULL,
  payload    TEXT,
  run_id     TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_outbox_cursor  ON run_event(board, id);
CREATE INDEX IF NOT EXISTS ix_outbox_card    ON run_event(board, card_id, id DESC);
CREATE INDEX IF NOT EXISTS ix_outbox_clock   ON run_event(board, created_at, id);

-- Durable external Agent attempt/checkpoint.  This is run-plane recovery data,
-- never a second Card state machine: Card ready/blocked/done remains in Backlog
-- and write authority remains in work_lease.
CREATE TABLE IF NOT EXISTS runner_execution (
  execution_id      TEXT PRIMARY KEY,
  board             TEXT NOT NULL,
  card_id           TEXT NOT NULL,
  owner             TEXT NOT NULL DEFAULT '',
  owner_ref         TEXT NOT NULL DEFAULT 'principal://founder',
  runner_id         TEXT NOT NULL,
  driver            TEXT NOT NULL,
  executor          TEXT NOT NULL,
  claim_run_id      TEXT,
  state             TEXT NOT NULL,
  external_handle   TEXT,
  cursor            TEXT,
  pending_request_id TEXT,
  pending_answer    TEXT,
  attempt_no        INTEGER NOT NULL DEFAULT 1,
  started_at        TEXT NOT NULL,
  doc               TEXT NOT NULL DEFAULT '{}',
  updated_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_runner_exec_card
  ON runner_execution(board, card_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS ix_runner_exec_node
  ON runner_execution(owner, runner_id, state, updated_at DESC);

-- Runner Node is a lease-like presence projection, not task truth.  Missing or
-- stale heartbeat means "unknown/offline"; Card/DAG and work_lease remain the
-- only execution authority.  The kick table is merely an invalidation sequence
-- used to shorten idle polling and is intentionally safe to lose.
CREATE TABLE IF NOT EXISTS runner_node (
  owner          TEXT NOT NULL DEFAULT '',
  owner_ref      TEXT NOT NULL DEFAULT 'principal://founder',
  runner_id      TEXT NOT NULL,
  driver         TEXT NOT NULL DEFAULT '',
  executor       TEXT NOT NULL DEFAULT '',
  hand_ref       TEXT NOT NULL DEFAULT '',
  projects       TEXT NOT NULL DEFAULT '[]',
  capacity       INTEGER NOT NULL DEFAULT 0,
  active         INTEGER NOT NULL DEFAULT 0,
  health         TEXT NOT NULL DEFAULT 'unknown',
  renew_errors   INTEGER NOT NULL DEFAULT 0,
  last_error     TEXT NOT NULL DEFAULT '',
  doc            TEXT NOT NULL DEFAULT '{}',
  last_seen      REAL NOT NULL,
  updated_at     TEXT NOT NULL,
  PRIMARY KEY (owner_ref, runner_id)
);
CREATE INDEX IF NOT EXISTS ix_runner_node_seen
  ON runner_node(owner, last_seen DESC);

CREATE TABLE IF NOT EXISTS runner_kick (
  owner       TEXT NOT NULL DEFAULT '',
  owner_ref   TEXT NOT NULL DEFAULT 'principal://founder',
  project     TEXT NOT NULL,
  seq         INTEGER NOT NULL DEFAULT 0,
  updated_at  TEXT NOT NULL,
  PRIMARY KEY (owner_ref, project)
);

-- 导出簿记:脏行识别的唯一依据(设计 §7.2)。
-- exported_rev 的含义按实体不同:workitem = revision;record = seq。
CREATE TABLE IF NOT EXISTS export_state (
  entity       TEXT NOT NULL,
  ref          TEXT NOT NULL,
  exported_rev INTEGER NOT NULL,
  exported_at  TEXT NOT NULL,
  path         TEXT NOT NULL,
  PRIMARY KEY (entity, ref)
);
"""


def db_path(principal=None):
    """Resolve the central object DB; ``OC_DB_PATH`` remains a test pin."""
    pinned = os.environ.get("OC_DB_PATH")
    if pinned:
        return os.path.abspath(os.path.expanduser(pinned))
    return object_store.db_path()


def owner_ref(value=None):
    """Canonical owner key shared by every row in the central authority."""
    raw = storage_port.principal() if value is None else value
    text = str(raw or "anonymous").strip().lower()
    return text if text.startswith("principal://") else "principal://%s" % text


def _apply_pragmas(conn):
    conn.execute("PRAGMA busy_timeout=%d" % _BUSY_TIMEOUT_MS)
    conn.execute("PRAGMA journal_mode=WAL")
    # FULL 而非 NORMAL:与上游 kanban 同档。真相源不为性能降耐久 ——
    # 崩溃窗口里丢一次写,表现成"我明明改了"而没有任何报错。
    conn.execute("PRAGMA synchronous=FULL")
    conn.execute("PRAGMA foreign_keys=ON")


def connect(path=None, principal=None):
    """打开(必要时建表)`oc.db`。调用方负责 close —— 一般用 `connect_closing()`。"""
    pinned = os.environ.get("OC_DB_PATH")
    # Production always shares object_store's one migration/connection path.
    # An explicit path is a compatibility fixture for legacy store selftests
    # and offline export tooling; it must never influence normal resolution.
    if path is None and not pinned:
        return object_store.connect()
    target = path or os.path.abspath(os.path.expanduser(pinned))
    directory = os.path.dirname(target)
    if directory:
        os.makedirs(directory, exist_ok=True)
    conn = sqlite3.connect(target, timeout=_BUSY_TIMEOUT_MS / 1000.0)
    try:
        conn.row_factory = sqlite3.Row
        # 自动提交模式:BEGIN / COMMIT 完全由 `txn()` 显式控制。
        # 留着 Python 默认的隐式事务,`BEGIN IMMEDIATE` 会与它抢方向盘 ——
        # 表现成"有时拿不到写锁"这种偶发,而 OCC 的正确性恰恰押在写锁上。
        conn.isolation_level = None
        _apply_pragmas(conn)
        resolved = os.path.realpath(target)
        if resolved not in _INITIALIZED:
            with _INIT_LOCK:
                if resolved not in _INITIALIZED:
                    migrate(conn)
                    _INITIALIZED.add(resolved)
    except Exception:
        conn.close()
        raise
    return conn


@contextlib.contextmanager
def connect_closing(path=None, principal=None):
    """`with oc_store.connect_closing() as conn:` —— 保证关闭。

    刻意不用 `with sqlite3.connect(...)`:那个上下文管理器只管**事务**,不关连接
    (与上游 `kanban_db.connect_closing` 踩的是同一个坑)。
    """
    conn = connect(path, principal)
    try:
        yield conn
    finally:
        conn.close()


@contextlib.contextmanager
def txn(conn):
    """`BEGIN IMMEDIATE` 事务:成功 commit,异常 rollback。

    用 IMMEDIATE 而非默认的 DEFERRED:DEFERRED 到第一次写才拿写锁,于是
    "读-判断-写"这个序列里另一个进程可以插进来 —— 那正是 OCC 要防的窗口。
    IMMEDIATE 一开始就拿写锁,配合 `busy_timeout` 排队。
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    conn.commit()


def schema_version(conn):
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def migrate(conn):
    """幂等建表 + 版本推进。**只加不改**:新版本追加 ALTER,永不 DROP。"""
    current = schema_version(conn)
    if current > SCHEMA_VERSION:
        raise RuntimeError(
            "oc.db schema 版本 %d 高于本代码支持的 %d —— 是不是回滚了代码但没回滚库?"
            % (current, SCHEMA_VERSION))
    conn.executescript(SCHEMA_SQL)
    # v1 → v2:给存量 `record` 表补 `owner` 列(建表语句只对新库生效)。
    # `ALTER TABLE ADD COLUMN` 在 SQLite 里是 O(1) 元数据操作,不重写表。
    if current < 2:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(record)")}
        if "owner" not in columns:
            conn.execute("ALTER TABLE record ADD COLUMN owner TEXT NOT NULL DEFAULT ''")
        conn.execute("CREATE INDEX IF NOT EXISTS ix_rec_owner ON record(owner, seq DESC)")
    if current < 5:
        additions = {
            "record": (("owner_ref", "TEXT NOT NULL DEFAULT 'principal://founder'"),),
            "work_lease": (("owner_ref", "TEXT NOT NULL DEFAULT 'principal://founder'"),),
            "session": (("owner_ref", "TEXT NOT NULL DEFAULT 'principal://founder'"),),
            "run_event": (("owner_ref", "TEXT NOT NULL DEFAULT 'principal://founder'"),),
            "runner_execution": (
                ("owner_ref", "TEXT NOT NULL DEFAULT 'principal://founder'"),
                ("doc", "TEXT NOT NULL DEFAULT '{}'"),
            ),
            "runner_node": (
                ("owner_ref", "TEXT NOT NULL DEFAULT 'principal://founder'"),
                ("doc", "TEXT NOT NULL DEFAULT '{}'"),
            ),
            "runner_kick": (("owner_ref", "TEXT NOT NULL DEFAULT 'principal://founder'"),),
        }
        for table, columns in additions.items():
            present = {row[1] for row in conn.execute("PRAGMA table_info(%s)" % table)}
            for name, declaration in columns:
                if name not in present:
                    conn.execute("ALTER TABLE %s ADD COLUMN %s %s" %
                                 (table, name, declaration))
        conn.execute("CREATE INDEX IF NOT EXISTS ix_rec_owner_ref "
                     "ON record(owner_ref, seq DESC)")
    # v3/v4 are additive; SCHEMA_SQL creates runner_execution/runner_node/kick
    # for both fresh and existing databases before user_version advances.
    if current < SCHEMA_VERSION:
        conn.execute("PRAGMA user_version=%d" % SCHEMA_VERSION)
    conn.commit()
    return SCHEMA_VERSION


def reset_init_cache():
    """清掉"已建表"缓存 —— 只给测试用(测试会反复建临时库)。"""
    with _INIT_LOCK:
        _INITIALIZED.clear()


TABLES = ("workitem", "record", "work_lease", "session", "run_event",
          "runner_execution", "runner_node", "runner_kick", "export_state")


def table_counts(conn):
    """各表行数 —— 迁移/导出的对账用。"""
    return {name: int(conn.execute("SELECT count(*) FROM %s" % name).fetchone()[0])
            for name in TABLES}
