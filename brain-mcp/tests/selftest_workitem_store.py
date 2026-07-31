#!/usr/bin/env python3
"""Offline atomicity, CAS, corruption isolation, and restart tests for WorkItemStore."""

import copy
import os
import runpy
import shutil
import sys
import tempfile
import threading


HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
REPO = os.path.dirname(BRAIN)
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402
from workitem_errors import WorkItemConflict, WorkItemCorrupt  # noqa: E402
from workitem_store import WorkItemStore  # noqa: E402


def fixture():
    module = runpy.run_path(os.path.join(
        REPO, "workitem", "workitem-ops", "validate_workitems.py"))
    return module["fixture"]()


def main():
    root = tempfile.mkdtemp(prefix="oc-workitem-store-")
    try:
        store = WorkItemStore(root=root)
        item = fixture()
        ref = "workitem://one-creator/%s" % item["id"]
        created = store.create(item)
        assert created == item and store.get(ref) == item
        assert store.get_by_id(item["id"]) == item
        try:
            store.create(item)
            raise AssertionError("duplicate create must conflict")
        except WorkItemConflict:
            pass

        replacement = copy.deepcopy(item)
        replacement["title"] = "Updated"
        replacement["revision"] = 2
        replacement["updated_at"] = "2026-07-30T00:01:00Z"
        saved = store.replace(ref, replacement, expected_revision=1)
        assert saved["title"] == "Updated" and store.get(ref)["revision"] == 2
        try:
            store.replace(ref, replacement, expected_revision=1)
            raise AssertionError("stale replace must conflict")
        except WorkItemConflict:
            pass

        changed_identity = copy.deepcopy(replacement)
        changed_identity["created_by_ref"] = "principal://other"
        changed_identity["revision"] = 3
        try:
            store.replace(ref, changed_identity, expected_revision=2)
            raise AssertionError("identity mutation must conflict")
        except WorkItemConflict:
            pass

        outcomes = []

        def update(title):
            candidate = copy.deepcopy(saved)
            candidate["title"] = title
            candidate["revision"] = 3
            candidate["updated_at"] = "2026-07-30T00:02:00Z"
            try:
                store.replace(ref, candidate, expected_revision=2)
                outcomes.append("saved")
            except WorkItemConflict:
                outcomes.append("conflict")

        threads = [threading.Thread(target=update, args=("A",)),
                   threading.Thread(target=update, args=("B",))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert sorted(outcomes) == ["conflict", "saved"], outcomes

        corrupt_path = os.path.join(root, "one-creator", "workitems", "wi_broken.yaml")
        with open(corrupt_path, "w", encoding="utf-8") as stream:
            stream.write("schema_version: [not-an-object\n")
        listed = WorkItemStore(root=root).list("project://one-creator")
        assert len(listed["items"]) == 1 and len(listed["errors"]) == 1
        assert WorkItemStore(root=root).get(ref)["revision"] == 3

        duplicate = copy.deepcopy(item)
        duplicate["project_ref"] = "project://other"
        duplicate["context"]["root_ref"] = "repo://other/docs/work/%s-test" % item["id"]
        duplicate["runtime"]["board_ref"] = "kanban://other"
        store.create(duplicate)
        try:
            store.get_by_id(item["id"])
            raise AssertionError("global WorkItem id collision must fail closed")
        except WorkItemCorrupt:
            pass
        assert not [name for name in os.listdir(os.path.dirname(corrupt_path))
                    if name.startswith(".workitem-")]
        print("PASS WorkItemStore atomic create/CAS/restart/corruption isolation")
        return 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())