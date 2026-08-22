"""brain-mcp · pass/fail cases for the export/import round trip.

Guards a single thing: backups must never silently lose fidelity. Its failure mode is especially
insidious -- the export still runs, the file still gets generated, git still commits it, and the only
day you find out the content is broken is the day you actually need to restore from it. So the
assertion here isn't "the file got written," it's export -> import -> content is exactly equal.

Four gates:
  1. Semantic round-trip: a deep comparison of the manifest is exactly equal (including Chinese
     text, nesting, null, and empty lists).
  2. Field order is preserved: `sort_keys=False` is part of the contract -- sorting would blow up
     every diff at once.
  3. Export determinism: exporting the same database twice produces byte-identical output
     (otherwise every backup would introduce a phantom change).
  4. Dirty-row detection and self-healing: if a crash happens right after COMMIT but before export,
     a sweep can still recover it.
"""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

import oc_store as S  # noqa: E402
import oc_export as X  # noqa: E402
import yaml  # noqa: E402
from oc_app.domains.workitem.models import default_workitem_context  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


def manifest(n, project="one-creator", status="active"):
    """Deliberately made hard to export: Chinese text, nesting, null, empty lists, and non-alphabetically-ordered keys."""
    wid = "wi_%032x" % n
    unit = "%s-export" % wid
    return {
        "schema_version": 1,
        "id": wid,
        "project_ref": "project://%s" % project,
        "title": "第 %d 件活 —— 含中文 · 符号 & \"引号\" / 斜杠" % n,
        "status": status,
        "revision": 3,
        "created_by_ref": "principal://carter",
        "created_at": "2026-08-01T10:00:00+08:00",
        "updated_at": "2026-08-0%dT10:00:00+08:00" % ((n % 8) + 1),
        "goal_refs": [],
        "labels": {"kind": "build", "intent": "ship", "tags": ["存储", "migration"]},
        "execution_policy": {
            "coordinator_role_ref": None,
            "required_role_refs": ["agent://dev"],
            "allowed_hand_refs": [],
        },
        "context": default_workitem_context("work://%s/%s" % (project, unit)),
        "runtime": {
            "board_ref": "kanban://%s/%s" % (project, unit),
            "root_card_ref": "kanban://%s/%s/card-1" % (project, unit),
            "binding_state": "bound",
            "last_error": None,
        },
    }


def receipt(n):
    return {
        "schema_version": 1,
        "receipt_id": "r-%04d" % n,
        "type": "answer",
        "timestamp": "2026-08-06T0%d:00:00+08:00" % (n % 10),
        "actor": "brain-mcp",
        "target_refs": ["cockpit://snapshot"],
        "outcome": "answered",
        "evidence_refs": ["snapshot://%d" % n],
        "memory_ref": None,
    }


_TMP = tempfile.mkdtemp(prefix="oc-export-selftest-")
_saved = {k: os.environ.get(k) for k in ("OC_DB_PATH", "OC_DB_HOME", "HERMES_HOME")}

try:
    home = os.path.join(_TMP, "home")
    os.environ["OC_DB_PATH"] = os.path.join(home, "oc.db")
    S.reset_init_cache()

    docs = [manifest(i, project="one-creator" if i % 2 else "monge-ai",
                     status="active" if i % 3 else "accepted") for i in range(1, 13)]

    with S.connect_closing() as conn:
        for doc in docs:
            X.upsert_workitem(conn, doc)
        for i in range(1, 6):
            item = receipt(i)
            conn.execute(
                "INSERT INTO record(id,at,kind,actor,target_ref,outcome,owner,doc)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (item["receipt_id"], item["timestamp"], item["type"], item["actor"],
                 item["target_refs"][0], item["outcome"], "carter" if i == 1 else "",
                 json.dumps(item, ensure_ascii=False)))
        conn.commit()
        check("12 件 + 5 条回执入库",
              S.table_counts(conn)["workitem"] == 12 and S.table_counts(conn)["record"] == 5,
              S.table_counts(conn))

        # -- 1. semantic round-trip -----------------------------------------------
        X.export_all(conn, home=home)
        mismatched = []
        for doc in docs:
            project = doc["project_ref"][len("project://"):]
            path = X.workitem_path(project, doc["id"], home=home)
            if not os.path.isfile(path):
                mismatched.append((doc["id"], "文件不存在"))
                continue
            with open(path, encoding="utf-8") as stream:
                back = yaml.safe_load(stream)
            if back != doc:
                mismatched.append((doc["id"], "内容不等"))
        check("12 件语义往返全等", not mismatched, mismatched[:3])

        # -- 2. field order preserved ------------------------------------------------
        sample = docs[0]
        path = X.workitem_path(sample["project_ref"][len("project://"):], sample["id"], home=home)
        with open(path, encoding="utf-8") as stream:
            top_level = [line.split(":")[0] for line in stream
                         if line and not line[0].isspace() and ":" in line]
        check("顶层字段顺序与写入顺序一致(sort_keys=False 是契约)",
              top_level == list(sample.keys()), top_level[:6])

        # -- 3. export determinism ---------------------------------------------------
        with open(path, "rb") as stream:
            first = stream.read()
        X.export_all(conn, home=home)
        with open(path, "rb") as stream:
            second = stream.read()
        check("导两次字节相同(不产生幽灵 diff)", first == second)

        # the path structure matches today's -- this is the physical precondition for "export
        # doubles as the rollback path"
        check("导出路径 = <home>/projects/<proj>/workitems/<id>.yaml",
              path == os.path.join(home, "projects", "one-creator", sample["id"][:0] + "workitems",
                                   sample["id"] + ".yaml"), path)

        # -- records: JSONL, appended incrementally --------------------------------
        rpath = X.records_path(home=home)
        with open(rpath, encoding="utf-8") as stream:
            lines = [ln for ln in stream if ln.strip()]
        check("回执导成 5 行 JSONL", len(lines) == 5, len(lines))
        first_receipt = {**receipt(1), "owner": "carter"}
        check("JSONL 编码紧凑、确定且携带 recovery owner",
              lines[0] == json.dumps(first_receipt, ensure_ascii=False,
                                     separators=(",", ":"), sort_keys=True) + "\n")

        item = receipt(6)
        conn.execute(
            "INSERT INTO record(id,at,kind,actor,target_ref,outcome,doc) VALUES (?,?,?,?,?,?,?)",
            (item["receipt_id"], item["timestamp"], item["type"], item["actor"],
             item["target_refs"][0], item["outcome"], json.dumps(item, ensure_ascii=False)))
        conn.commit()
        appended = X.export_records(conn, home=home)
        check("增量只追加新的 1 条(不重写整个账本)", appended == 1, appended)
        with open(rpath, encoding="utf-8") as stream:
            check("账本共 6 行", len([ln for ln in stream if ln.strip()]) == 6)

        # -- 4. dirty-row detection + self-healing ------------------------------------
        check("刚导完:零脏行",
              not X.dirty_refs(conn)["workitem"] and X.dirty_refs(conn)["record"] == 0,
              X.dirty_refs(conn))

        # simulates a crash right after COMMIT but before export: mutate the DB without exporting
        target_ref = "workitem://one-creator/%s" % docs[0]["id"]
        bumped = dict(docs[0])
        bumped["revision"] = 4
        bumped["title"] = "崩溃后改过的标题"
        conn.execute("UPDATE workitem SET revision=?, doc=? WHERE ref=?",
                     (4, json.dumps(bumped, ensure_ascii=False), target_ref))
        conn.commit()
        dirty = X.dirty_refs(conn)
        check("DB 领先导出 → 识别为脏行", dirty["workitem"] == [target_ref], dirty["workitem"])

        result = X.sweep(conn, home=home)
        check("sweep 补导 1 件", result["workitems"] == 1, result)
        with open(path, encoding="utf-8") as stream:
            check("补导后文件确实是新内容",
                  yaml.safe_load(stream)["title"] == "崩溃后改过的标题")
        check("sweep 后零脏行", not X.dirty_refs(conn)["workitem"])
        check("sweep 幂等(再跑一次不做事)", X.sweep(conn, home=home)["workitems"] == 0)

        # -- 5. verify(): the exporter's own self-check -------------------------------
        verdict = X.verify(conn, home=None)
        check("verify 往返 ok", verdict["ok"], verdict)
        check("verify 回放了全部 12 件", verdict["workitems"] == 12, verdict["workitems"])
        check("verify 回放了全部 6 条回执", verdict["records"] == 6, verdict["records"])

    # -- 6. rebuilding an empty database from files (the disaster-recovery path) --------
    S.reset_init_cache()
    rebuilt = os.path.join(_TMP, "rebuilt.db")
    with S.connect_closing(rebuilt) as conn:
        wi = X.import_workitems(conn, home=home)
        rec = X.import_records(conn, home=home)
        check("空库从导出文本重建 12 件", wi["imported"] == 12 and not wi["errors"], wi)
        check("空库从导出文本重建 6 条回执", rec["imported"] == 6 and not rec["errors"], rec)
        rebuilt_hash = X.state_hash(conn)
    with S.connect_closing() as conn:
        check("重建库与原库状态哈希一致", X.state_hash(conn) == rebuilt_hash)

    # -- 7. a single bad file must never halt the whole import -----------------------
    S.reset_init_cache()
    broken_home = os.path.join(_TMP, "broken")
    shutil.copytree(os.path.join(home, "projects"), os.path.join(broken_home, "projects"))
    bad = os.path.join(broken_home, "projects", "one-creator", "workitems", "wi_bad.yaml")
    with open(bad, "w", encoding="utf-8") as stream:
        stream.write("{{{ 不是合法 YAML\n")
    with S.connect_closing(os.path.join(_TMP, "partial.db")) as conn:
        wi = X.import_workitems(conn, home=broken_home)
        check("坏文件被单独记错,其余照常导入", wi["imported"] >= 6 and len(wi["errors"]) == 1, wi)

finally:
    shutil.rmtree(_TMP, ignore_errors=True)
    for k, v in _saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    S.reset_init_cache()

print("\noc_export selftest: %d 过 · %d 败" % (sum(_ok), len(_ok) - sum(_ok)))
sys.exit(0 if all(_ok) else 1)
