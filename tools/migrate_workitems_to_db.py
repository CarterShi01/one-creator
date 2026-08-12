#!/usr/bin/env python3
"""One-off migration: WorkItem YAML → `oc.db`.

Usage:

    python3 tools/migrate_workitems_to_db.py --dry-run     # read-only rehearsal
    python3 tools/migrate_workitems_to_db.py               # migrate
    python3 tools/migrate_workitems_to_db.py --home DIR    # explicit home

It is its own acceptance. Immediately after migrating, in the same run, it does
three things and exits non-zero if any fails:
  1. count conservation: YAML files on disk == rows in the table
  2. semantic round-trip: export from the table to a temp directory and deep-compare
     each file against the original for exact equality
  3. state hash: export → replay into an empty database → the hash matches

It does not delete the original files. After migration the YAML in place *is* the
export artifact, and it is also the rollback path — deleting it cuts the safety net.

Re-running is safe (`upsert_workitem` overwrites by `ref`), but it overwrites the
database from disk: once the switch to the database is complete, later changes
would be reverted to the disk version. Do not run it again after the cutover; it
belongs to that moment only.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "brain-mcp"))
import _paths  # noqa: F401,E402

import oc_export as X  # noqa: E402
import oc_store as S  # noqa: E402
import yaml  # noqa: E402


def read_disk(projects_root):
    """Every manifest on disk as `{path: document}`. Bad files are recorded separately
    without interrupting."""
    found, broken = {}, []
    if not os.path.isdir(projects_root):
        return found, broken
    for project in sorted(os.listdir(projects_root)):
        directory = os.path.join(projects_root, project, "workitems")
        if not os.path.isdir(directory):
            continue
        for filename in sorted(os.listdir(directory)):
            if not filename.startswith("wi_") or not filename.endswith(".yaml"):
                continue
            path = os.path.join(directory, filename)
            try:
                with open(path, encoding="utf-8") as stream:
                    document = yaml.safe_load(stream)
                if not isinstance(document, dict):
                    raise ValueError("manifest must be an object")
                found[path] = document
            except Exception as error:  # noqa: BLE001
                broken.append({"path": path, "error": "%s: %s" % (type(error).__name__, error)})
    return found, broken


def main(argv=None):
    parser = argparse.ArgumentParser(description="WorkItem YAML → oc.db 一次性迁移")
    parser.add_argument("--home", default=None, help="家目录(默认按 tenancy 解析)")
    parser.add_argument("--db", default=None, help="库路径(默认 <home>/oc.db)")
    parser.add_argument("--dry-run", action="store_true", help="只读演练,不写任何东西")
    args = parser.parse_args(argv)

    home = os.path.abspath(os.path.expanduser(args.home)) if args.home else None
    if home:
        os.environ["OC_DB_HOME"] = home
    db = args.db or S.db_path()
    projects_root = os.path.join(home or os.path.dirname(db), "projects")
    records_src = os.path.join(home or os.path.dirname(db), X.RECORDS_RELPATH)

    print("家       : %s" % (home or os.path.dirname(db)))
    print("库       : %s" % db)
    print("projects : %s" % projects_root)

    disk, broken = read_disk(projects_root)
    print("\n磁盘 manifest: %d 件%s" % (len(disk), "" if not broken else "(%d 件坏)" % len(broken)))
    for item in broken[:5]:
        print("  ⚠️  %s — %s" % (item["path"], item["error"]))

    if args.dry_run:
        print("\n--dry-run:到此为止,什么都没写。")
        return 0

    if os.path.exists(db):
        print("\n⚠️  库已存在:%s" % db)
        print("    重跑会用磁盘覆盖库。若已经切到 DB 并产生了新改动,先备份再继续。")

    # ── Migrate ─────────────────────────────────────────────────────────────
    S.reset_init_cache()
    with S.connect_closing(db) as conn:
        before = S.table_counts(conn)
        wi = X.import_workitems(conn, root=projects_root)
        rec = X.import_records(conn, path=records_src)
        counts = S.table_counts(conn)
        print("\n入库: workitem %d(错 %d)· record %d(错 %d)"
              % (wi["imported"], len(wi["errors"]), rec["imported"], len(rec["errors"])))
        for item in (wi["errors"] + rec["errors"])[:5]:
            print("  ⚠️  %s" % item)
        print("表行数: %s(迁移前 %s)" % (counts, before))

        failures = []

        # 1. count conservation
        if counts["workitem"] != len(disk):
            failures.append("计数不守恒:磁盘 %d 件 vs 表 %d 行" % (len(disk), counts["workitem"]))

        # 2. semantic round-trip: export to a temp directory and deep-compare
        staging = tempfile.mkdtemp(prefix="oc-migrate-verify-")
        try:
            # The whole `home` must point at staging, not just `projects_root`:
            #    the records export path derives from `home`, so pinning only
            #    projects sends the ledger to the real home while the copy reads an
            #    empty ledger from staging. The hash then mismatches for the wrong
            #    reason — exported to the wrong place, not corrupt data.
            X.export_all(conn, home=staging)
            mismatched = []
            for path, document in disk.items():
                project = os.path.basename(os.path.dirname(os.path.dirname(path)))
                mirror = os.path.join(staging, "projects", project, "workitems",
                                      os.path.basename(path))
                if not os.path.isfile(mirror):
                    mismatched.append((os.path.basename(path), "导出缺失"))
                    continue
                with open(mirror, encoding="utf-8") as stream:
                    if yaml.safe_load(stream) != document:
                        mismatched.append((os.path.basename(path), "内容不等"))
            if mismatched:
                failures.append("语义往返不等 %d 件:%s" % (len(mismatched), mismatched[:3]))
            else:
                print("① 语义往返: %d/%d 全等 ✅" % (len(disk), len(disk)))

            # 3. state hash: export → replay into an empty database → compare
            after = X.state_hash(conn)
            S.reset_init_cache()
            replica = os.path.join(staging, "replica.db")
            with S.connect_closing(replica) as mirror_conn:
                X.import_workitems(mirror_conn, root=os.path.join(staging, "projects"))
                X.import_records(mirror_conn, path=os.path.join(staging, X.RECORDS_RELPATH))
                replayed = X.state_hash(mirror_conn)
            if after != replayed:
                failures.append("状态哈希不一致:%s vs %s" % (after[:16], replayed[:16]))
            else:
                print("② 状态哈希: ✅ 一致 %s" % after[:16])
        finally:
            shutil.rmtree(staging, ignore_errors=True)
            S.reset_init_cache()

        # 4. export the authority back in place; the YAML there is now the export
        # artifact and the rollback path
        with S.connect_closing(db) as conn2:
            result = X.export_all(conn2, projects_root=projects_root)
            print("③ 回写导出到原地: workitem %d · record %d ✅"
                  % (result["workitems"], result["records"]))
            dirty = X.dirty_refs(conn2)
            if dirty["workitem"] or dirty["record"]:
                failures.append("迁移后仍有脏行:%s" % dirty)
            else:
                print("④ 零脏行 ✅")

    if failures:
        print("\n❌ 迁移验收未通过:")
        for item in failures:
            print("   · %s" % item)
        return 1
    print("\n✅ 迁移完成并通过全部验收。原 YAML 保留在原地 —— 它现在是导出产物兼回滚路径。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
