"""WorkItem 业务清单的真相源 —— `oc.db` 事务 + 写时导出(ADR 0081 存契约 · ADR 0097 换存储)。

## 这个文件换了什么、没换什么

**换了**:存储从"一件一 YAML + flock"变成 `oc.db` 的一张表 + `BEGIN IMMEDIATE` 事务。
**没换**:公开面(`create/get/get_by_id/replace/list`)与错误类型
(`WorkItemConflict/NotFound/Corrupt/ValidationError`)**一个字不改** ——
六个调用方(`workitem_service` · `workitem_dispatch` · `workitem_boards` ·
`adapters/workitems` · `context_reader` · `recall_api`)零改动。
**若这些文件因本次改动而需要修改,说明契约被破坏了** —— 那是 review 红线,不是可接受的连带。

## 为什么读路径不再逐条校验

校验是**写时**义务:`create()` / `replace()` 各跑一次完整 `validation_errors()`。
为了渲染一个列表把 500 条 manifest 重新校验一遍,是把写时保证按 N 付了 N 遍 ——
实测每条 3.93 ms,其中 3.38 ms 是**每条都重新 yaml 解析一次 `labels.yaml`**。
`get()` 保留的身份一致性检查(ref ↔ doc 的 id/project)极便宜,且它防的是串档,不是格式。

⚠️ 由此,原先"磁盘上的旧 manifest 一改 schema 就整体读不出来"的脆性消失了。
`selftest_workitem_store` 里关于 `planner_ref` 不进 `required` 的那段推理仍然成立,
但它的**理由变了**:不再是"读时会 Corrupt",而是"缺席 = 从没被拆过,与显式 null 可区分"。

## 一处**刻意保留**的旧行为(别顺手"修好")

`id` 上是**非唯一**索引。契约说 WorkItem id 全局唯一,而本 store 今天允许把同一个 id
建在两个 project 下、到 `get_by_id()` 才 fail-closed 成 `WorkItemCorrupt`。
加 UNIQUE 约束会把这个错误**提前到 create()**,那更安全 —— 但那是**语义变更**,
而 W2 的全部安全论证押在"契约没变"上:同时改存储引擎和不变式,出了问题就归因不了。
留作独立的后续改动,见 `docs/TODO.md`。
"""

import json
import os
import sys

import _repo
from workitem_errors import (
    WorkItemConflict,
    WorkItemCorrupt,
    WorkItemNotFound,
    WorkItemValidationError,
)

_STORE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "store")
if _STORE_DIR not in sys.path:
    sys.path.insert(0, _STORE_DIR)

import oc_export  # noqa: E402
import oc_store  # noqa: E402
import storage_port  # noqa: E402


IDENTITY_FIELDS = frozenset(("schema_version", "id", "project_ref", "created_by_ref", "created_at"))

_COLUMNS = ("ref", "id", "project", "status", "owner", "board_ref", "root_card_ref",
            "binding_state", "revision", "created_at", "updated_at", "doc")


def default_root():
    """Recovery export collection; explicit legacy overrides remain test-only pins."""
    override = os.environ.get("OC_WORKITEM_ROOT")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if storage_port.configured():
        return storage_port.container("recovery.workitem-export",
                                      principal=storage_port.principal(), purpose="recovery")
    home = _home_for_caller() or os.environ.get("HERMES_HOME")
    if not home:
        home = os.path.join(_repo.REPO, "hermes-home")
    return os.path.join(os.path.abspath(os.path.expanduser(home)), "projects")


def _home_for_caller():
    """当前调用者的家。多家模式关 → 基础 home;拿不到 → None(调用方退回旧逻辑)。"""
    try:
        import principal_ctx
        import home as _home
        return _home.home_for(principal_ctx.current_or(None))
    except Exception:  # noqa: BLE001
        return None


class WorkItemStore:
    def __init__(self, root=None, contract=None, db=None):
        explicit_root = root is not None
        self._storage_exports = not explicit_root and storage_port.configured()
        self.root = os.path.abspath(root or default_root())
        self.contract = contract or _repo.workitem_api()
        if db:
            self._db = os.path.abspath(os.path.expanduser(db))
        elif explicit_root and not os.environ.get("OC_DB_PATH"):
            # 显式给了 root(测试 / 隔离场景)→ 库跟着它走,自成一体。
            # 生产不走这条:`root` 来自 `default_root()`,库归 `oc_store.db_path()`,
            # 于是多家模式下它会跟着 principal 换家(逐请求解析,不能在这里定死)。
            self._db = os.path.join(self.root, ".oc.db")
        else:
            self._db = None

    # ── 内部 ────────────────────────────────────────────────────────────────

    def _conn(self):
        return oc_store.connect_closing(self._db)

    def _parts(self, workitem_ref):
        try:
            project_ref, workitem_id = self.contract.parse_workitem_ref(workitem_ref)
        except ValueError as error:
            raise WorkItemValidationError(str(error)) from error
        return project_ref[len("project://"):], workitem_id

    def _validate(self, document):
        errors = self.contract.validation_errors(document)
        if errors:
            raise WorkItemValidationError("; ".join(errors))

    def _decode(self, row):
        """行 → manifest。坏 JSON / 身份不符 一律 `WorkItemCorrupt`(与旧实现同语义)。"""
        try:
            document = json.loads(row["doc"])
        except ValueError as error:
            raise WorkItemCorrupt("invalid stored document: %s" % error) from error
        if not isinstance(document, dict):
            raise WorkItemCorrupt("WorkItem manifest must be an object")
        try:
            expected = self.contract.workitem_ref(document["project_ref"], document["id"])
        except (KeyError, ValueError) as error:
            raise WorkItemCorrupt("manifest identity is unreadable: %s" % error) from error
        if expected != row["ref"]:
            raise WorkItemCorrupt("manifest identity does not match its key")
        return document

    def _export(self, ref):
        """写后导出。**导出失败不回滚业务写** —— 权威已经 COMMIT 了。

        失败只意味着"这一行现在是脏的",由 `oc_export.dirty_refs()` 查得出、
        `sweep()` 补得回(设计 §7.2)。为了备份的问题把已经成功的业务写打回去,
        才是真正的数据丢失。
        """
        try:
            with self._conn() as conn:
                oc_export.export_workitem(
                    conn, ref, projects_root=None if self._storage_exports else self.root)
        except Exception:  # noqa: BLE001
            pass

    # ── 公开面 ──────────────────────────────────────────────────────────────

    def create(self, document):
        self._validate(document)
        ref = self.contract.workitem_ref(document["project_ref"], document["id"])
        self._parts(ref)                      # ref 形状闸(与旧实现同顺序)
        columns = oc_export.columns_from(document)
        with self._conn() as conn:
            with oc_store.txn(conn):
                exists = conn.execute(
                    "SELECT 1 FROM workitem WHERE ref=?", (ref,)).fetchone()
                if exists:
                    raise WorkItemConflict("WorkItem already exists")
                conn.execute(
                    "INSERT INTO workitem(%s) VALUES (%s)"
                    % (",".join(_COLUMNS), ",".join(":" + name for name in _COLUMNS)),
                    columns)
        self._export(ref)
        return dict(document)

    def get(self, workitem_ref):
        self._parts(workitem_ref)
        with self._conn() as conn:
            row = conn.execute(
                "SELECT ref, doc FROM workitem WHERE ref=?", (workitem_ref,)).fetchone()
        if row is None:
            raise WorkItemNotFound(workitem_ref)
        return self._decode(row)

    def get_by_id(self, workitem_id):
        """按全局唯一 id 解析,不猜 Project。多于一条 → fail-closed(见模块 docstring)。"""
        try:
            self.contract.parse_workitem_ref("workitem://lookup/%s" % workitem_id)
        except ValueError as error:
            raise WorkItemValidationError("invalid WorkItem id") from error
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT ref, doc FROM workitem WHERE id=? ORDER BY ref", (workitem_id,)).fetchall()
        if not rows:
            raise WorkItemNotFound(workitem_id)
        if len(rows) > 1:
            raise WorkItemCorrupt("WorkItem id is not globally unique")
        return self._decode(rows[0])

    def replace(self, workitem_ref, document, expected_revision):
        self._parts(workitem_ref)
        with self._conn() as conn:
            with oc_store.txn(conn):
                # BEGIN IMMEDIATE 已经拿到写锁 → 这段"读-判断-写"是原子的,
                # 旧实现靠项目级 flock 达到同一效果,粒度粗一整个项目。
                row = conn.execute(
                    "SELECT ref, revision, doc FROM workitem WHERE ref=?",
                    (workitem_ref,)).fetchone()
                if row is None:
                    raise WorkItemNotFound(workitem_ref)
                current = self._decode(row)
                if current.get("revision") != expected_revision:
                    raise WorkItemConflict("WorkItem revision changed")
                for field in IDENTITY_FIELDS:
                    if document.get(field) != current.get(field):
                        raise WorkItemConflict("immutable WorkItem field changed: %s" % field)
                if document.get("revision") != expected_revision + 1:
                    raise WorkItemConflict("replacement revision must increment by one")
                self._validate(document)
                expected_ref = self.contract.workitem_ref(
                    document["project_ref"], document["id"])
                if expected_ref != workitem_ref:
                    raise WorkItemConflict("replacement identity does not match WorkItem ref")
                columns = oc_export.columns_from(document)
                updated = conn.execute(
                    "UPDATE workitem SET %s WHERE ref=:ref AND revision=:expected_revision"
                    % ",".join("%s=:%s" % (name, name) for name in _COLUMNS if name != "ref"),
                    dict(columns, expected_revision=expected_revision)).rowcount
                if updated != 1:
                    # 拿着写锁还能撞上 = 有人绕过本 store 直改了库。宁可报冲突也不静默覆盖。
                    raise WorkItemConflict("WorkItem revision changed")
        self._export(workitem_ref)
        return dict(document)

    def list(self, project_ref=None, status=None, owner=None, limit=None):
        """列清单。`status`/`owner`/`limit` 是**新增的可选**收窄(不破坏既有调用)。

        ★ `status="active"` 这一条正是 `live_boards()` 要的:改造前它只能"列全量再过滤",
          于是成本跟**历史总量**走而不是跟活的数量走。
        """
        where, params = [], {}
        if project_ref is not None:
            if not isinstance(project_ref, str) or not project_ref.startswith("project://"):
                raise WorkItemValidationError("invalid project_ref")
            try:
                candidate = self.contract.workitem_ref(project_ref, "wi_placeholder")
                project_slug, _unused = self._parts(candidate)
            except (ValueError, WorkItemValidationError) as error:
                raise WorkItemValidationError("invalid project_ref") from error
            where.append("project = :project")
            params["project"] = project_slug
        if status is not None:
            where.append("status = :status")
            params["status"] = str(status)
        if owner is not None:
            where.append("owner = :owner")
            params["owner"] = str(owner)
        sql = "SELECT ref, doc FROM workitem"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY updated_at DESC, id DESC"
        if limit is not None:
            sql += " LIMIT :limit"
            params["limit"] = max(1, int(limit))

        items, errors = [], []
        with self._conn() as conn:
            for row in conn.execute(sql, params).fetchall():
                try:
                    items.append(self._decode(row))
                except (WorkItemCorrupt, WorkItemValidationError) as error:
                    errors.append({"ref": row["ref"], "error": str(error)})
        return {"items": items, "errors": errors}
