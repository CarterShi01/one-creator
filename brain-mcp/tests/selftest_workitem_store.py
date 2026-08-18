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
from workitem_store import IDENTITY_FIELDS, WorkItemStore  # noqa: E402


def fixture():
    module = runpy.run_path(os.path.join(
        REPO, "project", "workitem", "workitem-ops", "validate_workitems.py"))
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

        # Corruption isolation (rewritten after the source of truth moved from one-YAML-per-item to
        # a row in oc.db): the physical shape of "corruption" changed along with it -- it used to mean
        # an extra bad YAML file sitting in the directory, now it means a single row whose doc column
        # won't parse. What's being guarded stays exactly the same: one bad row must never take down
        # the whole list() call, it should only ever show up in errors.
        # (Dropping a bad YAML file into projects/ today isn't corruption anymore, it's just an
        #  unclaimed file -- it was never the source of truth to begin with, so list() not seeing it
        #  is correct behavior, not a regression.)
        import oc_store as _oc_store
        broken_store = WorkItemStore(root=root)
        with _oc_store.connect_closing(broken_store._db) as _conn:
            with _oc_store.txn(_conn):
                _conn.execute(
                    "INSERT INTO workitem(ref,id,project,status,owner,board_ref,root_card_ref,"
                    " binding_state,revision,created_at,updated_at,doc)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    ("workitem://one-creator/wi_broken", "wi_broken", "one-creator",
                     "active", "founder", None, None, None, 1,
                     "2026-07-30T00:00:00Z", "2026-07-30T00:00:00Z", "{not json"))
        listed = WorkItemStore(root=root).list("project://one-creator")
        assert len(listed["items"]) == 1 and len(listed["errors"]) == 1, listed
        assert listed["errors"][0]["ref"] == "workitem://one-creator/wi_broken"
        assert WorkItemStore(root=root).get(ref)["revision"] == 3
        # Clean up the bad row so later cases (same id across projects) aren't affected by it.
        with _oc_store.connect_closing(broken_store._db) as _conn:
            with _oc_store.txn(_conn):
                _conn.execute("DELETE FROM workitem WHERE id='wi_broken'")

        # -- planner_ref (the provenance field) -- pinning down its four boundaries one at a time --
        # The fixture itself has no planner_ref, so every get/replace above has already incidentally
        # proven that items written before this field existed still read back fine. That's exactly why
        # it isn't in the schema's `required` list: `store.get()` re-validates the manifest on every
        # read, so making it required would turn every old item on disk into a WorkItemCorrupt on its
        # next read and freeze the whole store. Absence means "never re-planned," which is
        # distinguishable from an explicit null -- don't backfill it.
        assert "planner_ref" not in item

        # 1. Not identity: the planner can change (re-planning swaps who did it). Anything in the
        #    frozen identity set can never change again, and "pluggable planner" would only hold true
        #    once. This assertion is the negative guard for that frozen set.
        assert "planner_ref" not in IDENTITY_FIELDS, sorted(IDENTITY_FIELDS)
        planned = copy.deepcopy(WorkItemStore(root=root).get(ref))
        planned["planner_ref"] = "agent://cc-opus"
        planned["revision"] = 4
        planned["updated_at"] = "2026-08-04T00:00:00Z"
        stamped = store.replace(ref, planned, expected_revision=3)
        assert stamped["planner_ref"] == "agent://cc-opus"

        # 2. Swapping the planner must actually work: re-planning the same item counts as a different planner.
        replanned = copy.deepcopy(stamped)
        replanned["planner_ref"] = "agent://hermes-aux"
        replanned["revision"] = 5
        replanned["updated_at"] = "2026-08-04T00:01:00Z"
        assert store.replace(ref, replanned, 4)["planner_ref"] == "agent://hermes-aux"

        # 3. Doesn't reuse created_by_ref: owner is a tenancy invariant (exactly one, never shared),
        #    while planner is a capability binding. Owner doesn't move across two rounds of
        #    re-planning -- that's exactly the "A re-plans B's item on B's behalf" scenario, which
        #    merging the two fields could never express.
        assert store.get(ref)["created_by_ref"] == "principal://founder"

        # 4. owner still can't be changed (this change didn't reopen the identity freeze set).
        steal = copy.deepcopy(store.get(ref))
        steal["created_by_ref"] = "principal://thief"
        steal["revision"] = 6
        try:
            store.replace(ref, steal, expected_revision=5)
            raise AssertionError("planner_ref 放开后 created_by_ref 必须仍是冻结的")
        except WorkItemConflict:
            pass

        duplicate = copy.deepcopy(item)
        duplicate["project_ref"] = "project://other"
        from project.workitem.model import workitem_context_config
        duplicate["context"] = workitem_context_config(
            "work://other/%s-test" % item["id"])
        duplicate["runtime"]["board_ref"] = "kanban://other/%s-test" % item["id"]
        store.create(duplicate)
        try:
            store.get_by_id(item["id"])
            raise AssertionError("global WorkItem id collision must fail closed")
        except WorkItemCorrupt:
            pass
        # Export still goes through temp+rename (`atomic_file`), so the "no leftover temp files"
        # guard still matters -- only the prefix changed, from the old implementation's `.workitem-`
        # to `.atomic-`.
        export_dir = os.path.join(root, "one-creator", "workitems")
        assert not [name for name in os.listdir(export_dir) if name.startswith(".atomic-")]
        # Export-on-write: there must always be an up-to-date, readable copy on disk -- it's both a
        # backup and a rollback path. Without this assertion, a broken export would fail silently.
        exported = os.path.join(export_dir, item["id"] + ".yaml")
        assert os.path.isfile(exported), exported
        import yaml as _yaml
        with open(exported, encoding="utf-8") as _stream:
            assert _yaml.safe_load(_stream) == store.get(ref)
        _check_record_planner()
        print("PASS WorkItemStore atomic create/CAS/restart/corruption isolation + planner_ref"
              " + 写时导出")
        return 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _check_record_planner():
    """`WorkItemService.record_planner`: write-once, idempotent, and not patchable."""
    import workitem_citizen_store
    import workitem_service

    from project.workitem.manager import WorkItemManager, configure_ports
    from project.workitem.model import WorkItem

    root = tempfile.mkdtemp(prefix="oc-workitem-planner-")
    try:
        store = WorkItemStore(root=root)
        item = fixture()
        store.create(item)
        ref = "workitem://one-creator/%s" % item["id"]
        # Empty authority -> only runs schema/registry validation, no real project/roster registry needed.
        service = workitem_service.WorkItemService(store=store, authority_provider=dict)
        # `workitem_service.record_planner` has been removed; its successor is the citizen model.
        #   Wire only the two ports this write needs (clock + store) -- provenance never touches the
        #   board or receipts.
        WorkItem.__store__.bind(workitem_citizen_store.WorkItemRows(store=store))
        configure_ports(clock=service.clock)
        manager = WorkItemManager()

        def stamp(planner):
            return manager.invoke("record_planner", ref, planner_ref=planner)["entry"]

        stamped = stamp("agent://cc-opus")
        assert stamped["planner_ref"] == "agent://cc-opus"
        assert stamped["revision"] == 2, stamped["revision"]

        # Idempotent: writing the same planner again (retries / duplicate card drops are routine)
        # must not bump revision -- otherwise every retry would collide with someone else's
        # expected_revision for nothing.
        again = stamp("agent://cc-opus")
        assert again["revision"] == 2, again["revision"]

        # Re-planning to a different planner is what actually bumps revision.
        assert stamp("agent://hermes-aux")["revision"] == 3

        # This is provenance, not a business field: `workitem_update`'s patch surface doesn't
        # accept it. Without this, anyone could rewrite "who re-planned this" to anyone, and
        # provenance would stop being provenance.
        # `workitem_service.update` has been removed; the source of truth for the field whitelist is
        # now `@write(fields=)`. The assertion changed from "run it and check it gets rejected" to
        # watching the declaration itself -- in the citizen model, a field that isn't in `fields=`
        # can't even appear in the method signature, so "try passing it" isn't something you can even
        # attempt. That's stronger than before: the old check verified runtime enforcement, the new
        # one verifies the write is inexpressible in the first place.
        from project.workitem.manager import WorkItemManager                  # noqa: PLC0415
        editable = dict(WorkItemManager.methods())["workitem_update"].__operation__.patch_fields
        assert "planner_ref" not in editable, sorted(editable)
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
