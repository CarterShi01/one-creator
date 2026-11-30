"""Operation vertical slice using real local files, owner calls and MCP/HTTP."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlencode
from uuid import uuid4

from contexture import Principal, Role, current_principal
from contexture.core.model.system_api import SystemAPI
from contexture.core.principal import bound
from contexture.server.application import compile_parts

from oc_app.capabilities.account.change_operations import operation_tools
from oc_app.http_api.change_history import ChangeHistoryHttpApplication
from oc_app.modules.project.adapters.content_storage import ContentProjectContextStorage
from oc_app.modules.project.adapters.project_files import ProjectFilesFactory, ProjectResourceAuditError
from oc_app.modules.project.application import ProjectApplication
from oc_app.modules.project.context_storage import ProjectContextStorage
from oc_app.modules.project.domain import Project
from oc_app.platform.change_operations import ChangeOperations, OperationConflict, OperationEvidenceError, OperationLimit
from oc_app.platform.file_history import FileHistory, digest_of
from oc_app.platform.operation_context import bind_operation
from oc_app.platform.operation_diff import MAX_DIFF_BYTES, compare_versions
from oc_app.platform.resource_changes import ChangePublisher, StreamResyncRequired
from oc_app.tests.content_fixture import content_fixture


class Projects:
    def __init__(self):
        self.rows = {slug: Project(slug=slug, title=slug, types=[], revision=1,
                                   owner_ref="principal://alice", created_at="2026-11-26T10:00:00Z",
                                   updated_at="2026-11-26T10:00:00Z")
                     for slug in ("demo", "other")}

    def project(self, slug):
        if slug not in self.rows:
            raise FileNotFoundError(slug)
        return self.rows[slug]

    def projects(self):
        return list(self.rows.values())


class ChangeOperationTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path.cwd().resolve() / ".gen" / "change-operation-tests" / uuid4().hex
        self.directory.mkdir(parents=True)
        self.fixture = content_fixture(self.directory)
        content = self.fixture.__enter__()
        self.store = content.store
        self.clock_value = datetime(2026, 11, 26, 10, tzinfo=timezone.utc)
        self.clock = lambda: self.clock_value.isoformat().replace("+00:00", "Z")
        self.readable = {"demo", "other"}
        self.writable = {"demo", "other"}
        self.version_denied: set[str] = set()
        self.agent = Principal(subject="alice", client_id="agent-a", claims={"credential_kind": "hand"})
        self.other_agent = Principal(subject="alice", client_id="agent-b", claims={"credential_kind": "hand"})
        self.person = Principal(subject="alice", claims={"credential_kind": "account_session"})
        self.publisher = ChangePublisher()
        self.events = []
        self.publisher.observe(self.events.append)
        self.history = FileHistory(self.store, clock=self.clock)
        repository = ContentProjectContextStorage(self.store, history=self.history)
        self.project_api = ProjectApplication(
            Projects(), clock=self.clock, changes=self.publisher,
            context_storage=ProjectContextStorage(
                authorize=lambda slug, write: self.owner_access(slug, "write" if write else "read"),
                context_factory=repository.project_context,
                require_content_ready=self.store.require_ready,
            ),
            context_authorize=lambda slug, write: self.owner_access(slug, "write" if write else "read"),
            access_authorize=lambda slug, action: self.owner_access(slug, "write" if action == "update" else "read"),
        )
        self.raw = self.store.scope("content/projects/demo")
        self.raw.write("resources/a.md", b"A\n")
        self.operations = self.new_service(self.history)

    def tearDown(self):
        self.publisher.close()
        self.fixture.__exit__(None, None, None)
        shutil.rmtree(self.directory)

    def owner_access(self, slug, action):
        if slug not in (self.writable if action == "write" else self.readable):
            raise PermissionError("project access revoked")
        return current_principal().subject if current_principal() is not None else "alice"

    def authorize(self, path, action):
        if action == "version" and path in self.version_denied:
            raise PermissionError("historical version access revoked")
        if path.startswith("projects/"):
            self.owner_access(path.split("/")[1], action)

    def new_service(self, history):
        return ChangeOperations(history=history, tenant_id="test", project_api=self.project_api,
                                authorize=self.authorize, clock=self.clock, changes=self.publisher)

    def begin(self, intent="整理资料", scope=None):
        return self.operations.begin(intent, scope or ["projects/demo"])["id"]

    def apply(self, operation, key, *, body="B\n", path="resources/a.md", expected=None,
              action="write", **kwargs):
        return self.operations.apply(operation, key, action, "demo", path, body=body,
                                     expected_etag=expected, **kwargs)

    def etag(self, path="resources/a.md"):
        return self.raw.stat(path)["etag"].removeprefix("sha256:")

    def test_real_mcp_explicit_cross_call_association_and_two_goals(self):
        class ChangesRole(Role):
            def __init__(self):
                super().__init__(name="changes", description="Change Operation tests",
                                 instructions="Use explicit ids across calls.", tools=operation_tools())

        api = SystemAPI(compile_parts(name="change-test", roots=(ChangesRole,),
                                     channels=SimpleNamespace(operations_api=self.operations)).disclosure)

        async def invoke(ref, arguments, *, read_only=False):
            method = api.invoke_read_only if read_only else api.invoke
            return await method(ref, arguments, principal=self.agent)

        async def execute():
            first = (await invoke("changes/begin-change-operation",
                                      {"intent": "完成目标一", "scope": ["projects/demo"]}))["operation"]
            etag = self.etag()
            for index in range(5):
                result = await invoke("changes/apply-change-operation", {
                    "operation_id": first["id"], "mutation_key": f"write-{index}", "action": "write",
                    "project": "demo", "path": "resources/a.md", "body": f"version {index}\n",
                    "expected_etag": etag,
                })
                etag = result["result"]["etag"]
            finished = (await invoke("changes/finish-change-operation",
                                         {"operation_id": first["id"]}))["operation"]
            self.assertEqual(finished["status"], "completed")
            self.assertEqual(finished["mutation_count"], 5)
            self.assertEqual(finished["resource_count"], 1)
            self.assertEqual(len(finished["deltas"][0]["segments"]), 1)
            diff = await invoke("changes/diff-change-operation", {
                "operation_id": first["id"], "delta_id": finished["deltas"][0]["id"],
            }, read_only=True)
            self.assertIn("-A\n", diff["segments"][0]["unified"])
            self.assertIn("+version 4\n", diff["segments"][0]["unified"])
            second = (await invoke("changes/begin-change-operation",
                                       {"intent": "目标二", "scope": ["projects/demo"]}))["operation"]
            await invoke("changes/finish-change-operation", {"operation_id": second["id"]})
            listing = await invoke("changes/list-change-operations", {"path": "projects/demo"}, read_only=True)
            self.assertEqual(len(listing["operations"]), 2)

        with bound(self.agent):
            asyncio.run(execute())
        raw_events = [event for event in self.events if event.resource == "project"]
        self.assertEqual(len(raw_events), 5, "raw publication is not debounced")
        self.assertEqual(len({event.ordinal for event in raw_events}), 5)
        self.assertEqual(len({event.operation_id for event in raw_events}), 1)
        self.assertIsNotNone(raw_events[0].operation_id)
        entries, _ = self.history.entries()
        self.assertEqual(len(entries), 5)
        self.assertEqual(len({entry["mutation_id"] for entry in entries}), 5)

    def test_call_key_replay_is_persistent_and_different_request_is_rejected(self):
        with bound(self.agent):
            operation = self.begin()
            expected = self.etag()
            first = self.apply(operation, "same", expected=expected)
            self.operations.finish(operation)
            reopened = self.new_service(FileHistory(self.store, clock=self.clock))
            replay = reopened.apply(operation, "same", "write", "demo", "resources/a.md",
                                    body="B\n", expected_etag=expected)
            self.assertTrue(replay["replayed"])
            self.assertEqual(first["result"], replay["result"])
            with self.assertRaises(OperationConflict):
                reopened.apply(operation, "same", "write", "demo", "resources/a.md",
                               body="different", expected_etag=expected)
            self.assertEqual(len(self.history.entries()[0]), 1)

    def test_editing_a_file_and_putting_it_back_is_no_net_change(self):
        """C02: only a facet that really differs may turn the report into a change."""
        with bound(self.agent):
            operation = self.begin()
            first = self.apply(operation, "to-b", expected=self.etag())
            self.apply(operation, "to-a", expected=first["result"]["etag"], body="A\n")
            detail = self.operations.finish(operation)
            self.assertTrue(detail["no_net_change"])
            self.assertEqual([(delta["kind"], delta["net_change"]) for delta in detail["deltas"]],
                             [("file", "none")])

    def test_a_b_a_and_create_delete_keep_body_and_metadata_evidence(self):
        with bound(self.agent):
            operation = self.begin()
            first = self.apply(operation, "to-b", expected=self.etag())
            self.apply(operation, "back-to-a", expected=first["result"]["etag"], body="A\n")
            created = self.apply(operation, "create", path="resources/new.md", body="new")
            self.apply(operation, "delete", path="resources/new.md", action="trash",
                       expected=created["result"]["etag"])
            detail = self.operations.finish(operation)
            self.assertFalse(detail["no_net_change"])
            self.assertEqual(
                [(delta["kind"], delta["net_change"]) for delta in detail["deltas"]],
                [("file", "none"), ("file", "none"), ("metadata", "changed")],
            )
            self.assertEqual(detail["mutation_count"], 5)
            self.assertEqual(len(self.history.entries()[0]), 5)

    def test_interleaving_is_segmented_even_when_other_writer_returns_same_digest(self):
        with bound(self.agent):
            first = self.begin("目标 A")
            write_a = self.apply(first, "a1", expected=self.etag(), body="A\nA1\n")
        with bound(self.other_agent):
            second = self.begin("目标 B")
            write_b = self.apply(second, "b1", expected=write_a["result"]["etag"], body="A\nA1\nB\n")
            self.apply(second, "b2", expected=write_b["result"]["etag"], body="A\nA1\n")
            self.operations.finish(second)
        with bound(self.agent):
            self.apply(first, "a2", expected=self.etag(), body="A\nA1\nA2\n")
            detail = self.operations.finish(first)
            delta = detail["deltas"][0]
            self.assertTrue(delta["interleaved"])
            self.assertEqual(delta["net_change"], "unknown")
            diff = self.operations.diff(first, delta["id"])
            self.assertEqual(len(diff["segments"]), 2)
            self.assertIn("+A1\n", diff["segments"][0]["unified"])
            self.assertIn("+A2\n", diff["segments"][1]["unified"])
            self.assertNotIn("+B\n", "".join(segment["unified"] for segment in diff["segments"]))

    def test_real_concurrent_cas_has_one_winner_without_lost_history(self):
        with bound(self.agent):
            first = self.begin("Agent A")
        with bound(self.other_agent):
            second = self.begin("Agent B")
        expected = self.etag()

        def write(principal, operation, body):
            with bound(principal):
                try:
                    self.apply(operation, "concurrent", expected=expected, body=body)
                    return "committed"
                except Exception as error:
                    return type(error).__name__

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(write, principal, operation, body)
                       for principal, operation, body in (
                           (self.agent, first, "A winner\n"), (self.other_agent, second, "B winner\n"))]
            results = [future.result() for future in futures]
        self.assertEqual(results.count("committed"), 1, results)
        self.assertIn("ContextConflict", results)
        self.assertEqual(len(self.history.entries()[0]), 1)

    def test_explicit_move_and_edit_preserve_lineage_and_content(self):
        with bound(self.agent):
            operation = self.begin()
            moved = self.apply(operation, "move", action="move", expected=self.etag(),
                               target="resources/renamed.md")
            self.apply(operation, "edit", path="resources/renamed.md",
                       expected=moved["result"]["etag"], body="renamed and edited\n")
            detail = self.operations.finish(operation)
            self.assertEqual(len(detail["deltas"]), 2)
            delta = next(row for row in detail["deltas"] if row["kind"] == "file")
            metadata = next(row for row in detail["deltas"] if row["kind"] == "metadata")
            self.assertEqual(metadata["resource_ref"], "project://demo/context/resources/renamed.md")
            self.assertEqual(delta["path"], "projects/demo/resources/a.md")
            self.assertEqual(delta["target"], "projects/demo/resources/renamed.md")
            self.assertEqual(len(delta["segments"]), 1)
            self.assertEqual(self.history.content(delta["segments"][0]["before"]), b"A\n")
            self.assertEqual(self.history.content(delta["segments"][0]["after"]), b"renamed and edited\n")

    def test_directory_move_and_trash_preserve_every_file(self):
        self.raw.write("resources/folder/one.txt", b"one")
        self.raw.write("resources/folder/two.txt", b"two")
        files = ProjectFilesFactory(self.store, history=self.history).for_project("alice", "demo")
        with bound(self.agent):
            moved = files.move("resources/folder", "resources/other",
                               expected_etag=files.stat("resources/folder")["etag"])
            report = self.operations.operations("projects/demo")["operations"][0]
            detail = self.operations.operation(report["id"])
            self.assertEqual(len(detail["deltas"]), 4)
            self.assertEqual(sum(delta["kind"] == "file" for delta in detail["deltas"]), 2)
            self.assertEqual(sum(delta["kind"] == "directory" for delta in detail["deltas"]), 1)
            self.assertEqual(sum(delta["kind"] == "metadata" for delta in detail["deltas"]), 1)
            deleted = files.trash("resources/other", expected_etag=moved["etag"])
            self.assertEqual(len(deleted["history"]), 2)
            self.assertEqual({self.history.content(self.history.entry(entry)["before"])
                              for entry in deleted["history"]}, {b"one", b"two"})

    def test_partial_and_failed_calls_are_visible_and_cannot_finish_as_success(self):
        with bound(self.agent):
            operation = self.begin()
            self.apply(operation, "one", path="resources/one.md", body="one")
            self.apply(operation, "two", path="resources/two.md", body="two")
            with self.assertRaises(Exception):
                self.apply(operation, "three", expected="stale")
            detail = self.operations.finish(operation)
            self.assertEqual(detail["status"], "partial")
            self.assertEqual(detail["mutation_count"], 2)
            self.assertTrue(detail["errors"])
            failed = self.begin("失败目标")
            with self.assertRaises(Exception):
                self.apply(failed, "bad", expected="stale")
            self.assertEqual(self.operations.finish(failed)["status"], "failed")

    def test_version_failure_before_business_write_does_not_change_file(self):
        with bound(self.agent):
            operation = self.begin()
            with patch.object(self.history, "keep", side_effect=OSError("version store failed")):
                with self.assertRaises(OSError):
                    self.apply(operation, "failure", expected=self.etag())
            self.assertEqual(self.raw.read("resources/a.md")["data"], b"A\n")
            self.assertEqual(self.operations.finish(operation)["status"], "failed")

    def test_history_failure_after_commit_is_explicit_and_restart_recovers_evidence(self):
        with bound(self.agent):
            operation = self.begin()
            with patch.object(self.history, "record", side_effect=OSError("journal append failed")):
                with self.assertRaises(ProjectResourceAuditError) as raised:
                    self.apply(operation, "committed", expected=self.etag())
            self.assertTrue(raised.exception.committed)
            self.assertEqual(self.raw.read("resources/a.md")["data"], b"B\n")
            self.assertEqual(self.operations.operation(operation)["status"], "partial")
            self.clock_value += timedelta(minutes=31)
            reopened = self.new_service(FileHistory(self.store, clock=self.clock))
            detail = reopened.operation(operation)
            self.assertEqual(detail["status"], "interrupted")
            self.assertEqual(detail["mutations"][0]["state"], "committed")
            self.assertTrue(detail["mutations"][0]["recovered"])
            self.assertEqual(len(self.history.entries()[0]), 1)
            self.assertIn("+B\n", reopened.diff(operation, detail["deltas"][0]["id"])["segments"][0]["unified"])
            with self.assertRaises(OperationConflict):
                reopened.apply(operation, "committed", "write", "demo", "resources/a.md",
                               body="B\n", expected_etag=digest_of(b"A\n").removeprefix("sha256:"))

    def test_prepared_only_crash_is_uncertain_not_invented_from_current_bytes(self):
        with bound(self.agent):
            operation = self.begin()
            row = self.operations.journal.get(operation)
            with bind_operation(self.operations._context(row, "crash")):
                self.operations.prepare(
                    actor="alice", op="write", path="projects/demo/resources/a.md",
                    before=self.history.keep(b"A\n"), after=self.history.keep(b"B\n"),
                    before_exists=True, after_exists=True,
                )
                self.raw.write("resources/a.md", b"B\n")
            self.clock_value += timedelta(minutes=31)
            reopened = self.new_service(FileHistory(self.store, clock=self.clock))
            detail = reopened.operation(operation)
            self.assertEqual(detail["status"], "interrupted")
            self.assertEqual(detail["mutations"][0]["state"], "uncertain")
            diff = reopened.diff(operation, detail["deltas"][0]["id"])
            self.assertEqual(diff["segments"][0]["kind"], "unavailable")
            with self.assertRaises(OperationConflict):
                reopened.resume(operation)
            self.assertEqual(self.raw.read("resources/a.md")["data"], b"B\n")

    def test_lost_finish_is_visible_after_reopen_and_never_automatically_completed(self):
        with bound(self.agent):
            operation = self.begin()
            self.apply(operation, "saved", expected=self.etag())
            reopened = self.new_service(FileHistory(self.store, clock=self.clock))
            self.assertEqual(reopened.operation(operation)["status"], "open")
            self.clock_value += timedelta(minutes=31)
            detail = reopened.operation(operation)
            self.assertEqual(detail["status"], "interrupted")
            self.assertEqual(detail["mutation_count"], 1)
            self.assertEqual(detail["mutations"][0]["state"], "committed")
            self.assertIn("+B\n", reopened.diff(operation, detail["deltas"][0]["id"])["segments"][0]["unified"])

    def test_postcommit_call_receipt_failure_is_not_reported_as_a_safe_retry(self):
        with bound(self.agent):
            operation = self.begin()
            save = self.operations.journal.save

            def fail_receipt(row, **kwargs):
                if row["calls"].get("receipt", {}).get("state") == "completed":
                    raise OSError("receipt store failed")
                return save(row, **kwargs)

            with patch.object(self.operations.journal, "save", side_effect=fail_receipt):
                with self.assertRaises(OperationEvidenceError) as raised:
                    self.apply(operation, "receipt", expected=self.etag())
            self.assertTrue(raised.exception.committed)
            self.assertEqual(self.raw.read("resources/a.md")["data"], b"B\n")
            self.assertEqual(self.operations.operation(operation)["status"], "partial")
            self.assertEqual(len(self.history.entries()[0]), 1)

    def test_closed_partial_report_can_repair_its_history_without_erasing_the_failure(self):
        files = ProjectFilesFactory(self.store, history=self.history).for_project("alice", "demo")
        with bound(self.agent):
            with patch.object(self.history, "record", side_effect=OSError("append unavailable")):
                with self.assertRaises(ProjectResourceAuditError):
                    files.write("resources/a.md", b"B\n", expected_etag="sha256:" + self.etag())
            # Automatic single-call reports finish even when the owner raises.
            rows = list(self.operations.journal.rows())
            self.assertEqual(rows[0]["status"], "partial")
            self.assertEqual(rows[0]["mutations"][0]["state"], "applied")
            reopened = self.new_service(FileHistory(self.store, clock=self.clock))
            detail = reopened.operation(rows[0]["id"])
            self.assertEqual(detail["status"], "partial")
            self.assertEqual(detail["mutations"][0]["state"], "committed")
            self.assertTrue(detail["errors"])

    def test_repair_after_another_writer_does_not_make_old_content_the_current_history_head(self):
        with bound(self.agent):
            first = self.begin("目标 A")
            with patch.object(self.history, "record", side_effect=OSError("append unavailable")):
                with self.assertRaises(ProjectResourceAuditError):
                    self.apply(first, "one", expected=self.etag(), body="A changed\n")
        with bound(self.other_agent):
            second = self.begin("目标 B")
            self.apply(second, "two", expected=self.etag(), body="B newest\n")
            self.operations.finish(second)
        with bound(self.agent):
            self.operations.finish(first, outcome="failed")
            self.operations.recover()
            self.assertEqual(len(self.history.entries()[0]), 2)
            self.assertEqual(self.history.latest("projects/demo/resources/a.md")["after"], digest_of(b"B newest\n"))
            detail = self.operations.operation(first)
            diff = self.operations.diff(first, detail["deltas"][0]["id"])
            self.assertIn("+A changed\n", diff["segments"][0]["unified"])
            self.assertNotIn("+B newest\n", diff["segments"][0]["unified"])

    def test_mixed_scope_report_hides_intent_paths_and_counts_after_one_project_is_revoked(self):
        with bound(self.agent):
            operation = self.begin("涉及两个项目的私密意图", ["projects/demo", "projects/other"])
            self.apply(operation, "demo", expected=self.etag())
            self.operations.apply(operation, "other", "write", "other", "resources/new.md", body="other")
            self.operations.finish(operation)
        with bound(self.person):
            self.readable.remove("other")
            self.assertEqual(self.operations.operations("projects/demo")["operations"], [])
            with self.assertRaises(FileNotFoundError):
                self.operations.operation(operation)

    def test_pagination_and_budgets_are_explicit_and_unauthed_reads_are_refused(self):
        with self.assertRaises(PermissionError):
            self.operations.operations()
        with bound(self.agent):
            first = self.begin("目标一")
            self.operations.finish(first)
            self.clock_value += timedelta(seconds=1)
            second = self.begin("目标二")
            page = self.operations.operations("projects/demo", limit=1)
            self.assertEqual([row["id"] for row in page["operations"]], [second])
            self.assertEqual(page["next_cursor"], second)
            following = self.operations.operations("projects/demo", limit=1, cursor=page["next_cursor"])
            self.assertEqual([row["id"] for row in following["operations"]], [first])
            self.assertIsNone(following["next_cursor"])
            with self.assertRaises(ValueError):
                self.operations.operations(limit=101)
            with self.assertRaises(OperationLimit):
                self.apply(second, "oversize", body="x" * (12 * 1024 * 1024 + 1), expected=self.etag())
            self.assertEqual(self.raw.read("resources/a.md")["data"], b"A\n")

    def test_recovery_does_not_change_another_tenants_journal(self):
        with bound(self.agent):
            operation = self.begin()
            self.clock_value += timedelta(minutes=31)
            other_tenant = ChangeOperations(history=FileHistory(self.store, clock=self.clock), tenant_id="other",
                                            authorize=self.authorize, clock=self.clock)
            self.assertEqual(other_tenant.operations()["operations"], [])
            self.assertEqual(self.operations.journal.get(operation)["status"], "open")

    def test_identity_scope_and_live_version_authorization_are_separate(self):
        with bound(self.agent):
            operation = self.begin()
            self.apply(operation, "one", expected=self.etag())
            detail = self.operations.finish(operation)
        with bound(self.other_agent):
            with self.assertRaises(PermissionError):
                self.apply(operation, "foreign", expected=self.etag())
        with bound(self.person):
            self.assertEqual(self.operations.operation(operation)["resource_count"], 1)
            self.version_denied.add("projects/demo/resources/a.md")
            with self.assertRaises(PermissionError):
                self.operations.diff(operation, detail["deltas"][0]["id"])
            with self.assertRaises(PermissionError):
                self.operations.version_content(operation, detail["deltas"][0]["id"], side="before")
            self.readable.remove("demo")
            self.assertEqual(self.operations.operations()["operations"], [])
            with self.assertRaises(FileNotFoundError):
                self.operations.operation(operation)
        with bound(self.agent):
            self.readable.add("demo")
            scoped = self.begin(scope=["projects/demo/resources/a.md"])
            with self.assertRaises(PermissionError):
                self.apply(scoped, "escape", path="resources/outside.md")

    def test_legacy_history_is_not_backfilled_as_an_invented_operation(self):
        entry = self.history.record(actor="alice", op="write", path="projects/demo/resources/legacy.md",
                                    after=self.history.keep(b"old"))
        with bound(self.person):
            self.assertEqual(self.operations.operations()["operations"], [])
        self.assertNotIn("operation_id", entry)

    def test_stream_overflow_does_not_remove_persisted_operation_or_raw_history(self):
        async def execute():
            subscription = self.publisher.subscribe(capacity=1)
            try:
                with bound(self.agent):
                    operation = self.begin()
                    for index in range(5):
                        self.apply(operation, f"overflow-{index}", expected=self.etag(), body=f"{index}\n")
                    self.operations.finish(operation)
                with self.assertRaises(StreamResyncRequired):
                    await anext(subscription)
                with bound(self.person):
                    reopened = self.new_service(FileHistory(self.store, clock=self.clock))
                    self.assertEqual(reopened.operation(operation)["mutation_count"], 5)
                    self.assertEqual(len(reopened.operations()["operations"]), 1)
                self.assertEqual(len(self.history.entries()[0]), 5)
            finally:
                subscription.close()

        asyncio.run(execute())

    def test_owner_structured_projection_has_real_authorized_version_diffs(self):
        with bound(self.agent):
            entry = self.operations.record_projection(
                actor="alice", path="team/members/dev", resource_ref="team://member/dev",
                before=b'{"name":"dev","skills":["read"],"enabled":true}',
                after=b'{"enabled":true,"skills":["read","write"],"name":"dev"}',
            )
            detail = self.operations.operation(entry["operation_id"])
            diff = self.operations.diff(detail["id"], detail["deltas"][0]["id"])
            self.assertEqual(diff["segments"][0]["kind"], "structured")
            self.assertEqual([field["path"] for field in diff["segments"][0]["fields"]], ["/skills"])
            with patch.object(self.history, "keep", side_effect=OSError("projection versions unavailable")):
                with self.assertRaises(OperationEvidenceError) as raised:
                    self.operations.record_projection(
                        actor="alice", path="team/members/other", resource_ref="team://member/other",
                        before=b"{}", after=b'{"updated":true}',
                    )
            self.assertTrue(raised.exception.committed)
            reports = self.operations.operations("team")["operations"]
            incomplete = next(row for row in reports if row["status"] == "partial")
            self.assertTrue(incomplete["errors"][0]["committed"])
            with self.assertRaises(OperationEvidenceError):
                self.operations.record_projection(
                    actor="alice", path="projects/revoked/resources/x.json",
                    resource_ref="project://revoked/context/resources/x.json", before=b"{}", after=b"{}",
                )

    def test_diff_binary_crlf_missing_side_large_and_missing_objects(self):
        text = compare_versions(b"one\r\ntwo\r\n", b"one\r\nthree\r\n",
                                before_path="a.md", after_path="a.md")
        self.assertEqual(text["before"]["newline"], "crlf")
        self.assertIn("-two\r\n", text["unified"])
        self.assertEqual(compare_versions(b"\x00\xff", b"\x00\xfe", before_path="x.png",
                                          after_path="x.png")["kind"], "binary")
        created = compare_versions(None, b"new", before_path="x", after_path="x")
        self.assertFalse(created["before"]["exists"])
        self.assertIn("No newline at end of file", created["unified"])
        self.assertEqual(compare_versions(b"a" * (MAX_DIFF_BYTES + 1), b"b",
                                          before_path="x", after_path="x")["kind"], "too_large")
        structured = compare_versions(b'{"enabled":true}', b'{"enabled":1}', before_path="x", after_path="x",
                                      projection="structured")
        self.assertEqual(structured["fields"][0]["path"], "/enabled")
        created_null = compare_versions(None, b"null", before_path="x", after_path="x",
                                        projection="structured")
        self.assertEqual(created_null["fields"][0]["change"], "add")
        with bound(self.agent):
            operation = self.begin()
            self.apply(operation, "one", expected=self.etag())
            detail = self.operations.finish(operation)
            mutation = detail["mutations"][0]
            self.history.objects.delete(self.history._object_path(mutation["before"]))
            diff = self.operations.diff(operation, detail["deltas"][0]["id"])
            self.assertEqual(diff["segments"][0]["kind"], "unavailable")

    def test_http_real_begin_apply_read_diff_download_and_strict_errors(self):
        async def authenticate(request):
            return self.person if request.headers.get("authorization") == "Bearer good" else None

        http = ChangeHistoryHttpApplication(authenticate, self.operations)

        async def request(method, route, body=None, query=None, token="good"):
            messages = []
            raw = json.dumps(body or {}).encode()

            async def receive():
                return {"type": "http.request", "body": raw}

            async def send(value):
                messages.append(value)

            handled = await http.try_handle({
                "type": "http", "method": method, "path": "/v1/change-history" + route,
                "query_string": urlencode(query or {}).encode(),
                "headers": [(b"authorization", f"Bearer {token}".encode())],
            }, receive, send)
            self.assertTrue(handled)
            payload = messages[-1].get("body", b"")
            return messages[0]["status"], payload

        async def execute():
            self.assertEqual((await request("GET", "/operations", token="bad"))[0], 401)
            self.assertEqual((await request("POST", "/begin", {"intent": "x", "scope": ["projects/demo"],
                                                               "unknown": True}))[0], 422)
            status, body = await request("POST", "/begin", {"intent": "HTTP目标", "scope": ["projects/demo"]})
            self.assertEqual(status, 200)
            operation = json.loads(body)["operation"]["id"]
            status, _ = await request("POST", "/apply", {
                "operation_id": operation, "mutation_key": "one", "action": "write", "project": "demo",
                "path": "resources/a.md", "body": "HTTP\n", "expected_etag": self.etag(),
            })
            self.assertEqual(status, 200)
            status, body = await request("POST", "/finish", {"operation_id": operation})
            detail = json.loads(body)["operation"]
            self.assertEqual(detail["status"], "completed")
            delta = detail["deltas"][0]["id"]
            status, body = await request("GET", "/diff", query={"operation_id": operation, "delta_id": delta})
            self.assertEqual(status, 200)
            self.assertIn("+HTTP\n", json.loads(body)["segments"][0]["unified"])
            status, body = await request("GET", "/download", query={
                "operation_id": operation, "delta_id": delta, "side": "before"})
            self.assertEqual((status, body), (200, b"A\n"))
            self.assertEqual((await request("POST", "/finish", {"operation_id": operation, "_actor": "mallory"}))[0], 422)
            self.readable.clear()
            self.assertEqual((await request("GET", "/operation", query={"id": operation}))[0], 404)

        asyncio.run(execute())

    def test_durable_notice_deduplicates_an_operation_even_after_acknowledgment(self):
        from oc_app.bootstrap.storage import storage_runtime
        from oc_app.modules.automation.inbox import MessageActor, MessageApplication, ObjectDbMessageRepository
        from oc_app.modules.automation.inbox.adapters.change_notices import AgentChangeNotices

        runtime = storage_runtime(self.directory / "notices.db")
        try:
            runtime.initialize()
            messages = MessageApplication(
                ObjectDbMessageRepository(factory=runtime.relational), actor=lambda: MessageActor("alice"),
                clock=self.clock, principal_exists=lambda ref: True,
            )
            self.publisher.observe(AgentChangeNotices(messages, self.clock))
            with bound(self.agent):
                operation = self.begin("长" * 500, ["projects/demo", "projects/other"])
                self.apply(operation, "one", expected=self.etag())
                first = messages.list_messages()["messages"][0]["message"]
                messages.acknowledge(first["ref"], 0, "seen")
                self.apply(operation, "two", expected=self.etag(), body="C\n")
                self.operations.apply(operation, "other", "write", "other", "resources/b.md", body="other")
                self.operations.finish(operation)
                second = self.begin("另一个目标")
                self.apply(second, "three", expected=self.etag(), body="D\n")
            notices = messages.list_messages(state="all")["messages"]
            self.assertEqual(len(notices), 2)
            self.assertIn(f"oc-app://change-operation/{operation}", first["subject_refs"])
            self.assertLessEqual(len(first["summary"]), 240)
            self.assertEqual(len([event for event in self.events if event.resource == "project"]), 4)
            runtime.relational.close_pooled()
            self.assertEqual(len(messages.list_messages(state="all")["messages"]), 2)
        finally:
            runtime.relational.close_pooled()

    def test_legacy_notice_rules_and_non_agent_writes_keep_their_meaning(self):
        from oc_app.bootstrap.storage import storage_runtime
        from oc_app.modules.automation.inbox import MessageActor, MessageApplication, ObjectDbMessageRepository
        from oc_app.modules.automation.inbox.adapters.change_notices import AgentChangeNotices, TEAM_SUBJECT

        runtime = storage_runtime(self.directory / "legacy-notices.db")
        try:
            runtime.initialize()
            messages = MessageApplication(
                ObjectDbMessageRepository(factory=runtime.relational), actor=lambda: MessageActor("alice"),
                clock=self.clock, principal_exists=lambda ref: True,
            )
            self.publisher.observe(AgentChangeNotices(messages, self.clock))
            self.publisher.publish("project", "project://demo")
            with bound(self.person):
                self.publisher.publish("project", "project://demo")
            self.assertEqual(messages.list_messages()["messages"], [])
            with bound(self.agent):
                self.publisher.publish("project", "project://demo")
                self.publisher.publish("project", "project://demo/context/resources/a.md")
                self.publisher.publish("team", "draft-1", scope={"profile": "dev"})
                self.publisher.publish("work", "7")
                self.publisher.publish("work", "7", scope={"origin": "task"})
                self.publisher.publish("agent", "agent://a", scope={"event": "session"})
                self.publisher.publish("agent", "agent://a", scope={"event": "self-description"})
            notices = [row["message"] for row in messages.list_messages()["messages"]]
            self.assertEqual(sorted(row["message_type"] for row in notices),
                             ["agent.change", "project.change", "team.change", "work.change"])
            team = next(row for row in notices if row["message_type"] == "team.change")
            self.assertEqual(team["subject_refs"], [TEAM_SUBJECT, "oc-app://team/member/dev"])
            with bound(self.agent):
                operation = self.begin()
                self.apply(operation, "new-intent", expected=self.etag())
                self.operations.finish(operation)
            project = [row for row in messages.list_messages()["messages"]
                       if row["message"]["message_type"] == "project.change"]
            self.assertEqual(len(project), 2, "a new explicit intent is not swallowed by an old open legacy dot")
        finally:
            runtime.relational.close_pooled()


if __name__ == "__main__":
    unittest.main()
