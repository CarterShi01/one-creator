"""brain-mcp · native/store/oc_export —— 存储格式 ⟷ 备份格式(ADR 0097 §7)。

## 它为什么存在

`oc.db` 是 SQLite = 二进制。把它直接提交进 git 会同时踩三个坑:不可 diff、每次全量重写、
难以审查。所以 **DB 跑、文本备**：写入时同步导出到 Storage Catalog 声明的
`recovery.workitem-export` / `recovery.record-export`，再由 durable Git 备份链携带。

导出形状不是运行期兼容后端，只用于恢复验证。正常读取永远回到 authoritative DB；
导入器负责证明导出确实可恢复，不允许生产逻辑回读 recovery store。

## 两种形状,两条理由(别统一)

- **可变实体(WorkItem)** → 一件一 YAML。改一件只提交一个文件,逐条 git 历史完整保留。
- **append-only 账本(records)** → JSONL 追加。追加本身就产生干净 diff;
  拆成 520 个文件既无收益又制造噪音。

## 最终一致 + 自愈(刻意不用两阶段提交)

写路径是 `COMMIT → 导出文件 → 记 export_state`。崩在中间 → DB 领先导出。
`dirty_refs()` 用一条索引查询识别脏行,`sweep()` 补导;`backup.sh` 在 commit 前调它。
故导出**允许暂时落后,但不允许静默落后** —— 落后是可查询的状态,不是猜测。

## 导入器不是只为迁移存在

它是**导出器的验收装置**:`export → import → 状态哈希比对`。没有它,导出器的 bug 会
静默地让备份失真,而备份失真只在你真的需要恢复的那天才发现 —— 那是最坏的一种失败。
"""
import datetime
import hashlib
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import atomic_file  # noqa: E402
import oc_store  # noqa: E402
import storage_port  # noqa: E402

RECORDS_RELPATH = os.path.join("memories", "records", "index.jsonl")
_LEDGER_REF = "index.jsonl"          # record 账本在 export_state 里的固定 ref


def _now():
    return datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()


def _yaml():
    import yaml
    return yaml


def _has_column(conn, table, column):
    return any(row[1] == column for row in conn.execute("PRAGMA table_info(%s)" % table))


# ── 路径 ─────────────────────────────────────────────────────────────────────

def export_home(home=None):
    """导出根 = 家。默认与 DB 同一个家(它们必须同源,否则导出的是别人的数据)。"""
    if home:
        return os.path.abspath(os.path.expanduser(home))
    return os.path.dirname(oc_store.db_path())


def workitem_path(project, workitem_id, home=None, projects_root=None):
    """**与今天逐字段同构** —— `workitem_store.default_root()` 就是 `<home>/projects`。

    `projects_root` 直接钉死 projects 目录(store 自己持有它,测试也靠它隔离);
    没给就从 `home` 推。两者都没有 → DB 所在的家。
    """
    if projects_root:
        base = os.path.abspath(os.path.expanduser(projects_root))
        return os.path.join(base, project, "workitems", workitem_id + ".yaml")
    if home:
        return os.path.join(export_home(home), "projects", project,
                            "workitems", workitem_id + ".yaml")
    if storage_port.configured():
        base = storage_port.container(
            "recovery.workitem-export", principal=storage_port.principal(), purpose="recovery")
        return os.path.join(base, project, workitem_id + ".yaml")
    return os.path.join(export_home(), "projects", project,
                        "workitems", workitem_id + ".yaml")


def records_path(home=None):
    if home is None and storage_port.configured():
        return os.path.join(storage_port.container(
            "recovery.record-export", principal=storage_port.principal(),
            purpose="recovery"), "index.jsonl")
    return os.path.join(export_home(home), RECORDS_RELPATH)


# ── 导出 ─────────────────────────────────────────────────────────────────────

def _mark_exported(conn, entity, ref, rev, path):
    conn.execute(
        "INSERT INTO export_state(entity, ref, exported_rev, exported_at, path)"
        " VALUES (?,?,?,?,?)"
        " ON CONFLICT(entity, ref) DO UPDATE SET"
        "   exported_rev=excluded.exported_rev,"
        "   exported_at=excluded.exported_at,"
        "   path=excluded.path",
        (entity, ref, int(rev), _now(), path))


def export_workitem(conn, ref, home=None, projects_root=None):
    """把一件 WorkItem 写成 YAML。返回写出的路径。

    ⚠️ `sort_keys=False` 是**契约**不是偏好:今天的 `_atomic_write` 就是这么写的,
    改成排序会让 106 件的 diff 一次性全炸,把"改了什么"淹掉。
    """
    row = conn.execute(
        "SELECT ref, project, id, revision, doc FROM workitem WHERE ref=?", (ref,)).fetchone()
    if row is None:
        raise KeyError("unknown WorkItem: %s" % ref)
    document = json.loads(row["doc"])
    path = workitem_path(row["project"], row["id"], home, projects_root)
    text = _yaml().safe_dump(document, allow_unicode=True, sort_keys=False)
    atomic_file.write_text(path, text)
    _mark_exported(conn, "workitem", row["ref"], row["revision"], path)
    conn.commit()
    return path


def export_records(conn, home=None):
    """把尚未导出的回执**追加**进 JSONL。返回追加条数。

    编码与 `records_tools.append()` 逐字节一致(`separators` + `sort_keys=True`),
    否则同一条记录经两条路径写出来会不一样,diff 里就会出现幽灵改动。
    """
    row = conn.execute(
        "SELECT exported_rev FROM export_state WHERE entity='record' AND ref=?",
        (_LEDGER_REF,)).fetchone()
    since = int(row["exported_rev"]) if row else 0
    owner_expr = "owner" if _has_column(conn, "record", "owner") else "'' AS owner"
    pending = conn.execute(
        "SELECT seq, %s, doc FROM record WHERE seq > ? ORDER BY seq" % owner_expr,
        (since,)).fetchall()
    if not pending:
        return 0
    path = records_path(home)
    envelopes = []
    for item in pending:
        document = json.loads(item["doc"])
        # Recovery metadata is intentionally outside the Records business
        # document.  Old exports omit it and therefore replay as unowned.
        if item["owner"]:
            document["owner"] = item["owner"]
        envelopes.append(document)
    chunk = "".join(json.dumps(document, ensure_ascii=False,
                               separators=(",", ":"), sort_keys=True) + "\n"
                    for document in envelopes)
    atomic_file.append_text(path, chunk)
    _mark_exported(conn, "record", _LEDGER_REF, pending[-1]["seq"], path)
    conn.commit()
    return len(pending)


def dirty_refs(conn):
    """尚未导出 / 导出落后的实体。**这就是对账** —— 不需要第二个脚本。"""
    workitems = [r["ref"] for r in conn.execute(
        "SELECT w.ref FROM workitem w"
        " LEFT JOIN export_state e ON e.entity='workitem' AND e.ref=w.ref"
        " WHERE e.exported_rev IS NULL OR e.exported_rev <> w.revision"
        " ORDER BY w.ref").fetchall()]
    row = conn.execute(
        "SELECT exported_rev FROM export_state WHERE entity='record' AND ref=?",
        (_LEDGER_REF,)).fetchone()
    since = int(row["exported_rev"]) if row else 0
    pending = int(conn.execute(
        "SELECT count(*) FROM record WHERE seq > ?", (since,)).fetchone()[0])
    return {"workitem": workitems, "record": pending}


def sweep(conn, home=None, projects_root=None):
    """补导全部脏行。幂等 —— 重复跑只是重写同样的内容。"""
    dirty = dirty_refs(conn)
    for ref in dirty["workitem"]:
        export_workitem(conn, ref, home, projects_root)
    appended = export_records(conn, home)
    return {"workitems": len(dirty["workitem"]), "records": appended}


def export_all(conn, home=None, projects_root=None):
    """全量导出(忽略 export_state)。灾备/校验用,不在热路径。"""
    refs = [r["ref"] for r in conn.execute("SELECT ref FROM workitem ORDER BY ref").fetchall()]
    for ref in refs:
        export_workitem(conn, ref, home, projects_root)
    conn.execute("DELETE FROM export_state WHERE entity='record'")
    conn.commit()
    path = records_path(home)
    if os.path.exists(path):
        os.unlink(path)
    appended = export_records(conn, home)
    return {"workitems": len(refs), "records": appended}


# ── 导入(迁移 + 导出器的验收装置)────────────────────────────────────────────

def _owner_of(ref):
    text = str(ref or "")
    for scheme in ("principal://", "agent://"):
        if text.startswith(scheme):
            return text[len(scheme):]
    return ""


def columns_from(document):
    runtime = document.get("runtime") or {}
    project_ref = str(document.get("project_ref") or "")
    project = project_ref[len("project://"):] if project_ref.startswith("project://") else ""
    return {
        "ref": "workitem://%s/%s" % (project, document.get("id")),
        "id": str(document.get("id") or ""),
        "project": project,
        "status": str(document.get("status") or ""),
        "owner": _owner_of(document.get("created_by_ref")),
        "board_ref": runtime.get("board_ref"),
        "root_card_ref": runtime.get("root_card_ref"),
        "binding_state": runtime.get("binding_state"),
        "revision": int(document.get("revision") or 0),
        "created_at": str(document.get("created_at") or ""),
        "updated_at": str(document.get("updated_at") or ""),
        "doc": json.dumps(document, ensure_ascii=False),
    }


def upsert_workitem(conn, document):
    """把一份 manifest 写进表。**纯投影,不校验** —— 校验归调用方(写时义务)。"""
    cols = columns_from(document)
    conn.execute(
        "INSERT INTO workitem(ref,id,project,status,owner,board_ref,root_card_ref,"
        " binding_state,revision,created_at,updated_at,doc)"
        " VALUES (:ref,:id,:project,:status,:owner,:board_ref,:root_card_ref,"
        " :binding_state,:revision,:created_at,:updated_at,:doc)"
        " ON CONFLICT(ref) DO UPDATE SET"
        "  id=excluded.id, project=excluded.project, status=excluded.status,"
        "  owner=excluded.owner, board_ref=excluded.board_ref,"
        "  root_card_ref=excluded.root_card_ref, binding_state=excluded.binding_state,"
        "  revision=excluded.revision, created_at=excluded.created_at,"
        "  updated_at=excluded.updated_at, doc=excluded.doc",
        cols)
    return cols["ref"]


def import_workitems(conn, root=None, home=None):
    """从 `<home>/projects/*/workitems/*.yaml` 读进 DB。返回 `{imported, errors}`。"""
    yaml = _yaml()
    storage_shape = root is None and home is None and storage_port.configured()
    base = (storage_port.container(
        "recovery.workitem-export", principal=storage_port.principal(), purpose="recovery")
            if storage_shape else root or os.path.join(export_home(home), "projects"))
    imported, errors = 0, []
    if not os.path.isdir(base):
        return {"imported": 0, "errors": []}
    for project in sorted(os.listdir(base)):
        directory = os.path.join(base, project) if storage_shape else os.path.join(
            base, project, "workitems")
        if not os.path.isdir(directory):
            continue
        for filename in sorted(os.listdir(directory)):
            if not filename.startswith("wi_") or not filename.endswith(".yaml"):
                continue
            path = os.path.join(directory, filename)
            try:
                with open(path, encoding="utf-8") as stream:
                    document = yaml.safe_load(stream) or {}
                if not isinstance(document, dict):
                    raise ValueError("manifest must be an object")
                upsert_workitem(conn, document)
                imported += 1
            except Exception as error:  # noqa: BLE001 — 一件坏不该让整次迁移停
                errors.append({"path": path, "error": "%s: %s" % (type(error).__name__, error)})
    conn.commit()
    return {"imported": imported, "errors": errors}


def import_records(conn, path=None, home=None):
    """从 JSONL 读进 `record` 表。按文件顺序赋 seq(顺序即账本顺序)。"""
    target = path or records_path(home)
    imported, errors = 0, []
    if not os.path.isfile(target):
        return {"imported": 0, "errors": []}
    with open(target, encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                document = json.loads(line)
                owner = str(document.pop("owner", "") or "")
                if owner:
                    import principal_ctx
                    if principal_ctx.normalize(owner) != owner:
                        raise ValueError("invalid recovery owner")
                targets = document.get("target_refs") or []
                conn.execute(
                    "INSERT INTO record(id,at,kind,actor,target_ref,outcome,owner,doc)"
                    " VALUES (?,?,?,?,?,?,?,?)"
                    " ON CONFLICT(id) DO NOTHING",
                    (document.get("receipt_id"), document.get("timestamp"),
                     document.get("type"), document.get("actor"),
                     targets[0] if targets else None, document.get("outcome"), owner,
                     json.dumps(document, ensure_ascii=False)))
                imported += 1
            except Exception as error:  # noqa: BLE001
                errors.append({"line": number, "error": "%s: %s" % (type(error).__name__, error)})
    conn.commit()
    return {"imported": imported, "errors": errors}


# ── 校验 ─────────────────────────────────────────────────────────────────────

def state_hash(conn):
    """DB 内容的确定性哈希 —— 导出/导入往返的判据。

    只哈希**业务内容**,不含 `export_state`(那是簿记,两边本来就该不同)
    与 `record.seq`(自增,重放时可能不同 —— 顺序由 ORDER BY 保证)。
    `doc` 走规范化 JSON(`sort_keys=True`),避免字段顺序造成的假阳性。
    """
    digest = hashlib.sha256()
    for row in conn.execute(
            "SELECT ref,id,project,status,owner,board_ref,root_card_ref,binding_state,"
            " revision,created_at,updated_at,doc FROM workitem ORDER BY ref"):
        fields = list(row)
        fields[-1] = json.dumps(json.loads(row["doc"]), sort_keys=True, ensure_ascii=False)
        digest.update(repr(fields).encode("utf-8"))
    owner_expr = "owner" if _has_column(conn, "record", "owner") else "'' AS owner"
    for row in conn.execute(
            "SELECT id,at,kind,actor,target_ref,outcome,%s,doc "
            "FROM record ORDER BY id" % owner_expr):
        fields = list(row)
        fields[-1] = json.dumps(json.loads(row["doc"]), sort_keys=True, ensure_ascii=False)
        digest.update(repr(fields).encode("utf-8"))
    return digest.hexdigest()


def verify(conn, home=None):
    """往返验收:`export → 新库 import → 状态哈希比对`。返回 `{ok, before, after, ...}`。

    这是导出器唯一可信的自检 —— 只看"文件写出来了"证明不了它写对了。
    """
    import shutil
    import tempfile
    staging = tempfile.mkdtemp(prefix="oc-export-verify-")
    try:
        export_all(conn, home=staging)
        before = state_hash(conn)
        replica_path = os.path.join(staging, "replica.db")
        oc_store.reset_init_cache()
        with oc_store.connect_closing(replica_path) as replica:
            wi = import_workitems(replica, home=staging)
            rec = import_records(replica, home=staging)
            after = state_hash(replica)
        return {"ok": before == after, "before": before, "after": after,
                "workitems": wi["imported"], "records": rec["imported"],
                "errors": (wi["errors"] + rec["errors"])[:10]}
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        oc_store.reset_init_cache()


# ── CLI ──────────────────────────────────────────────────────────────────────

def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip().splitlines()[0])
        print("用法: oc_export.py {export|import|verify|sweep|status} [--home DIR]")
        return 2
    command = argv[0]
    home = None
    if "--home" in argv:
        home = argv[argv.index("--home") + 1]
    with oc_store.connect_closing() as conn:
        if command == "export":
            print(json.dumps(export_all(conn, home), ensure_ascii=False))
        elif command == "sweep":
            print(json.dumps(sweep(conn, home), ensure_ascii=False))
        elif command == "import":
            wi = import_workitems(conn, home=home)
            rec = import_records(conn, home=home)
            print(json.dumps({"workitems": wi, "records": rec}, ensure_ascii=False))
        elif command == "verify":
            result = verify(conn, home)
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result["ok"] else 1
        elif command == "status":
            dirty = dirty_refs(conn)
            print(json.dumps({"counts": oc_store.table_counts(conn),
                              "dirty_workitems": len(dirty["workitem"]),
                              "pending_records": dirty["record"]}, ensure_ascii=False))
        else:
            print("未知命令: %s" % command, file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
