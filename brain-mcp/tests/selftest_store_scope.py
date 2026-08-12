#!/usr/bin/env python3
"""Storage Catalog scope isolation: principal DBs split, project Memory does not."""

import os
import shutil
import sys
import tempfile

BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BRAIN)
sys.path.insert(0, BRAIN)
sys.path.append(REPO)
import _paths  # noqa: F401,E402
import memory_space as MEM  # noqa: E402
import oc_store as DB  # noqa: E402
import storage  # noqa: E402
import storage_port  # noqa: E402

TMP = tempfile.mkdtemp(prefix="oc-storage-scope-")
CATALOG = storage.api.StorageCatalog(storage_root=TMP)
storage_port.configure(CATALOG)
MEM.register_storage_locations(
    projects_root=lambda: CATALOG.collection_path("project.memory"),
    project_memory=lambda project: CATALOG.location("project.memory", project=project).path,
    global_memory=lambda: CATALOG.location("memory.global").path,
    work_units=lambda project: CATALOG.collection_path("work.unit", project=project),
    work_unit=lambda project, unit: CATALOG.location(
        "work.unit", project=project, unit=unit).path,
)

OK = []


def check(label, condition, got=None):
    OK.append(bool(condition))
    print(("PASS " if condition else "FAIL ") + label
          + ("" if condition or got is None else " — %r" % (got,)))


try:
    alice_db = DB.db_path("alice")
    bob_db = DB.db_path("bob")
    check("principal runtime DBs are structurally distinct", alice_db != bob_db,
          (alice_db, bob_db))
    check("alice DB is under state/tenants/alice", os.path.join("state", "tenants", "alice") in alice_db,
          alice_db)
    check("bob DB is under state/tenants/bob", os.path.join("state", "tenants", "bob") in bob_db,
          bob_db)
    check("principal DB roots do not contain one another",
          not alice_db.startswith(bob_db + os.sep) and not bob_db.startswith(alice_db + os.sep))

    project_a = MEM.project_dir("one-creator")
    project_b = MEM.project_dir("one-creator")
    check("project Memory has one project-scoped authority", project_a == project_b, project_a)
    check("project Memory path contains no principal segment",
          "alice" not in project_a and "bob" not in project_a, project_a)

    os.environ["OC_DB_PATH"] = os.path.join(TMP, "explicit-test.db")
    check("explicit DB pin remains available only when deliberately set",
          DB.db_path("alice") == os.path.join(TMP, "explicit-test.db"), DB.db_path("alice"))
finally:
    os.environ.pop("OC_DB_PATH", None)
    shutil.rmtree(TMP, ignore_errors=True)

print("\nstorage scope selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
sys.exit(0 if all(OK) else 1)
