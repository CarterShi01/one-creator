"""Exact target versions persist in the existing SQL plan, not a new graph."""

import json
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path

from oc_app.modules.reconciliation.application.versions import (
    VERSION_FIELD,
    GraphPin,
    ReconciliationTargetVersion,
)
from oc_app.tests.check_reconciliation_contract import application, conversation
from oc_app.tests.test_reconciliation_applying_recovery import LostProcessAfterWrite


class Versions:
    """Explicit independent fixture authority, never caller target-policy JSON."""
    def __init__(self):
        self.version = ReconciliationTargetVersion(
            source_digest="sha256:" + "a" * 64, identity_digest="sha256:" + "b" * 64,
            graph_pins=(GraphPin(graph_id="oc.runtime.fixture", revision="1",
                                 definition_digest="sha256:" + "c" * 64),),
        )
        self.held = False

    def capture(self, target):
        return self.version

    @asynccontextmanager
    async def hold(self, target, expected):
        if self.version != expected:
            raise ValueError("reconciliation_target_version_stale")
        self.held = True
        try:
            yield
        finally:
            self.held = False


class ReconciliationTargetVersionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory(prefix="oc-reconcile-version-", dir="/tmp"))
        self.path = Path(directory) / "oc.db"
        _runtime, self.projects, self.service = application(self.path)
        self.versions = Versions()
        self.service.target_versions = self.versions

    def request(self, key="versioned-plan", **policy):
        return self.service.request(
            selector={"kind": "upload"},
            upload={"name": "versioned.json", "content": conversation()},
            target_policy={"project_ref": "project://one-creator", **policy},
            idempotency_key=key,
        )

    async def test_persisted_exact_version_is_held_through_owner_write_and_terminal_run(self):
        preview = self.request()
        operation = preview["plan"]["operations"][0]
        self.assertEqual(operation["payload"][VERSION_FIELD], self.versions.version.model_dump(mode="json"))
        _runtime, projects, reopened = application(self.path)
        reopened.target_versions = self.versions
        original_write = projects.write_resource
        original_put_run = reopened.repository.put_run

        def write(*args, **command):
            self.assertTrue(self.versions.held)
            self.assertNotIn(VERSION_FIELD, command)
            return original_write(*args, **command)

        def put_run(run, **command):
            if run.state == "finalized":
                self.assertTrue(self.versions.held)
            return original_put_run(run, **command)

        projects.write_resource = write
        reopened.repository.put_run = put_run
        final = await reopened.decide(run_ref=preview["run_ref"], plan_digest=preview["plan_digest"],
                                     decision="approve_exact")
        self.assertEqual(final["state"], "finalized")
        self.assertFalse(self.versions.held)

    async def test_changed_version_or_missing_source_refuses_before_owner_write(self):
        preview = self.request()
        self.versions.version = self.versions.version.model_copy(update={"source_digest": "sha256:" + "d" * 64})
        with self.assertRaisesRegex(ValueError, "version_stale"):
            await self.service.decide(run_ref=preview["run_ref"], plan_digest=preview["plan_digest"],
                                      decision="approve_exact")
        self.assertEqual(self.projects.resources, {})
        self.assertEqual(self.service.get(preview["run_ref"])["state"], "awaiting_review")
        self.service.target_versions = None
        with self.assertRaisesRegex(RuntimeError, "versions_unavailable"):
            await self.service.decide(run_ref=preview["run_ref"], plan_digest=preview["plan_digest"],
                                      decision="approve_exact")
        self.assertEqual(self.projects.resources, {})

    async def test_applying_recovery_keeps_exact_original_version_and_owner_receipt(self):
        owner = LostProcessAfterWrite()
        self.service.project_api = owner
        preview = self.request()
        with self.assertRaises(SystemExit):
            await self.service.decide(run_ref=preview["run_ref"], plan_digest=preview["plan_digest"],
                                      decision="approve_exact")
        _runtime, _projects, reopened = application(self.path)
        reopened.project_api, reopened.target_versions = owner, self.versions
        final = await reopened.resume(preview["run_ref"], preview["plan_digest"])
        self.assertEqual(final["state"], "finalized")
        self.assertEqual(owner.writes, 1)
        self.assertEqual(final["plan"]["operations"][0]["payload"][VERSION_FIELD],
                         self.versions.version.model_dump(mode="json"))

    async def test_no_action_and_other_owner_payloads_preserve_their_public_contracts(self):
        preview = self.request(team_candidate={"body": "Reviewed candidate", "project": "one-creator"})
        await self.service.decide(run_ref=preview["run_ref"], plan_digest=preview["plan_digest"],
                                  decision="approve_exact")
        self.assertNotIn(VERSION_FIELD, self.service.team_api.drafts[0])
        empty = self.service.request(
            selector={"kind": "upload"},
            upload={"name": "hidden.json", "content": json.dumps({"mapping": {"sys": {"message": {
                "id": "sys", "author": {"role": "system"}, "content": {"parts": ["hidden"]}}}}})},
            target_policy={"project_ref": "project://one-creator"},
            idempotency_key="no-new-evidence",
        )
        self.assertEqual(empty["state"], "finalized")
        self.assertNotIn(VERSION_FIELD, empty["plan"]["operations"][0]["payload"])

    async def test_managed_host_without_source_cannot_silently_use_static_owner_operations(self):
        self.service.target_versions = None
        self.service.managed_targets = True
        with self.assertRaisesRegex(RuntimeError, "versions_unavailable"):
            self.request("missing-managed-source")
        self.assertEqual(self.projects.resources, {})
        self.service.managed_targets = False
        old_static = self.request("old-static-plan")
        self.service.managed_targets = True
        with self.assertRaisesRegex(RuntimeError, "versions_unavailable"):
            await self.service.decide(run_ref=old_static["run_ref"], plan_digest=old_static["plan_digest"],
                                      decision="approve_exact")
        self.assertEqual(self.projects.resources, {})
