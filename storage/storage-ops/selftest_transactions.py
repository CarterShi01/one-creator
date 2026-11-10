#!/usr/bin/env python3
"""P2b isolation/atomicity/fencing contracts. Only disposable Linux /tmp data."""

from __future__ import annotations

import asyncio
import concurrent.futures
from contextlib import closing
from copy import deepcopy
import importlib
import multiprocessing
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from storage.api import StorageCatalog, StorageRuntime, SchemaMismatch, TransactionError
from storage.relational import ClosingConnection
from oc_app.bootstrap.storage import configure_storage, registered_schemas, storage_runtime
from oc_app.modules.information.adapters.objectdb_repository import ObjectDbInformationRepository
from oc_app.modules.information.adapters.outbox import SqliteInformationUnitOfWork
from oc_app.modules.information.api import InformationActor
from oc_app.modules.information.application import InformationApplication, ContentOutgressApplication
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.tests.check_project_repository import make_project
from oc_app.platform.messaging import SqliteMessageStore, OutboxMessage, OutboxWorker, utc_now


REPOSITORIES = (
    ("oc_app.modules.project.adapters", "ObjectDbProjectRepository", "projects", ()),
    ("oc_app.modules.project.adapters", "ObjectDbProjectBindingRepository", "has_applied_receipt", None),
    ("oc_app.modules.project.adapters", "ObjectDbKnowledgePromotionRepository", "get", ("missing",)),
    ("oc_app.modules.project.adapters", "ObjectDbProjectWorkspaceRepository", "workspaces", ()),
    ("oc_app.modules.project_intent.adapters", "ObjectDbProjectIntentRepository", "nodes", ("test",)),
    ("oc_app.modules.project_adoption.adapters", "ObjectDbAdoptionRepository", "active", ("source", "owner")),
    ("oc_app.modules.audit.adapters", "ObjectDbReceiptRepository", "list", ("owner",)),
    ("oc_app.modules.work.adapters", "ObjectDbPlanReceiptRepository", "get_commit", ("test", "digest")),
    ("oc_app.modules.information.adapters", "ObjectDbInformationRepository", "counts", ()),
    ("oc_app.modules.message.adapters", "ObjectDbMessageRepository", "get", ("missing",)),
    ("hands.control.adapters", "ObjectDbHandsRepository", "host_links", ("owner",)),
    ("hands.task_sessions.repository", "TaskSessionRepository", "get", ("missing",)),
    ("automation.repository", "AutomationAttemptRepository", "get", ("missing",)),
    ("automation.control.repository", "AutomationControlRepository", "runners", ()),
)


def information(factory):
    return InformationApplication(
        repository=ObjectDbInformationRepository(factory=factory), ingress=None, outgress=None,
        actor=lambda: InformationActor("fixture", frozenset({"information.manage"})), clock=utc_now,
        uow=lambda: SqliteInformationUnitOfWork(factory, clock=utc_now),
    )


def queue_process(path, event_id, barrier, result):
    try:
        app = information(storage_runtime(path).relational)
        barrier.wait(timeout=30)
        app.queue_delivery(event_id=event_id, channel="test", target="local", body="fixture")
        result.put("committed")
    except ValueError:
        result.put("state-conflict")
    except BaseException as exc:
        result.put(type(exc).__name__ + ":" + str(exc))


def claim_process(path, barrier, result):
    try:
        store = SqliteMessageStore(path)
        barrier.wait(timeout=30)
        # Intentionally identical worker names; ownership is the lease token.
        messages = store.claim(worker_id="same-name", limit=5)
        result.put([(m.message_id, m.lease_token) for m in messages])
    except BaseException as exc:
        result.put(type(exc).__name__ + ":" + str(exc))


def cas_process(path, barrier, result):
    try:
        repo = ObjectDbProjectRepository(path)
        old = repo.project("one-creator")
        barrier.wait(timeout=30)
        repo.put(old.model_copy(update={"revision": old.revision + 1}), expected_revision=old.revision)
        result.put("committed")
    except RuntimeError:
        result.put("cas-conflict")
    except BaseException as exc:
        result.put(type(exc).__name__ + ":" + str(exc))


class MemoryDeliveryUnit:
    """Explicit transactional test seam, never selected by production adapters."""
    def __init__(self, state, *, fail=False):
        self.state, self.fail, self.committed = state, fail, False

    def __enter__(self):
        self.working = deepcopy(self.state)
        self.repository = self
        self.outgress = ContentOutgressApplication(self, clock=utc_now)
        return self

    def get(self, event_id):
        return self.working["events"].get(event_id)

    def save(self, event, *, expected_updated_at):
        if self.fail:
            raise RuntimeError("memory save failure")
        assert self.get(event["event_id"])["updated_at"] == expected_updated_at
        self.working["events"][event["event_id"]] = event
        return event

    def append(self, message):
        self.working["messages"].append(message)
        return True

    def commit(self):
        self.state.update(self.working)
        self.committed = True

    def rollback(self):
        self.working = None

    def __exit__(self, *args):
        if not self.committed:
            self.rollback()
        return False


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="oc-p2b-", dir="/tmp")
        self.addCleanup(self.temp.cleanup)
        self.catalog, self.runtime = configure_storage(storage_root=self.temp.name)
        self.runtime.initialize()
        self.factory = self.runtime.relational
        self.path = self.factory.path

    def event(self):
        app = information(self.factory)
        event_id = app.ingest(source="test", source_event_id="one", payload={"text": "fixture"})["event"]["event_id"]
        app.record_triage(event_id=event_id, decision="reply")
        return app, event_id

    def assert_unqueued(self, event_id):
        self.assertEqual(ObjectDbInformationRepository(self.path).get(event_id)["stage"], "triaged")
        with self.factory.read() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM oc_outbox").fetchone()[0], 0)

    def test_application_fail_after_append_before_save(self):
        app, event_id = self.event()
        with patch.object(ObjectDbInformationRepository, "save", side_effect=RuntimeError("save failed")):
            with self.assertRaisesRegex(RuntimeError, "save failed"):
                app.queue_delivery(event_id=event_id, target="local", body="fixture")
        self.assert_unqueued(event_id)

    def test_application_fail_after_both_writes_before_commit(self):
        app, event_id = self.event()
        original = SqliteInformationUnitOfWork.commit

        def fail(unit):
            conn = unit._unit.connection
            self.assertEqual(conn.execute("SELECT stage FROM information_event").fetchone()[0], "actioned")
            self.assertEqual(conn.execute("SELECT count(*) FROM oc_outbox").fetchone()[0], 1)
            raise sqlite3.OperationalError("injected commit failure")

        with patch.object(SqliteInformationUnitOfWork, "commit", fail):
            with self.assertRaisesRegex(sqlite3.OperationalError, "commit failure"):
                app.queue_delivery(event_id=event_id, target="local", body="fixture")
        self.assert_unqueued(event_id)
        # Retry through normal independent adapters must remain usable.
        self.assertIs(SqliteInformationUnitOfWork.commit, original)
        self.assertEqual(app.queue_delivery(event_id=event_id, target="local", body="fixture")["event"]["stage"], "actioned")

    def test_application_sql_execute_failure_cannot_half_commit(self):
        app, event_id = self.event()
        original = ClosingConnection.execute

        def broken(conn, sql, *args, **kwargs):
            if sql.startswith("UPDATE information_event"):
                return original(conn, "INSERT INTO deliberately_missing_table VALUES (1)")
            return original(conn, sql, *args, **kwargs)

        with patch.object(ClosingConnection, "execute", broken):
            with self.assertRaises(sqlite3.OperationalError):
                app.queue_delivery(event_id=event_id, target="local", body="fixture")
        self.assert_unqueued(event_id)

    def test_atomic_memory_seam_and_missing_uow_fail_closed(self):
        app, event_id = self.event()
        state = {"events": {event_id: app.repository.get(event_id)}, "messages": []}
        app.uow = None
        with self.assertRaisesRegex(RuntimeError, "atomic unit"):
            app.queue_delivery(event_id=event_id, target="local", body="fixture")
        for fail in (True, False):
            app.uow = lambda: MemoryDeliveryUnit(state, fail=fail)
            if fail:
                with self.assertRaisesRegex(RuntimeError, "memory save"):
                    app.queue_delivery(event_id=event_id, target="local", body="fixture")
                self.assertEqual(state["messages"], [])
                self.assertEqual(state["events"][event_id]["stage"], "triaged")
            else:
                app.queue_delivery(event_id=event_id, target="local", body="fixture")
                self.assertEqual(len(state["messages"]), 1)
                self.assertEqual(state["events"][event_id]["stage"], "actioned")
        self.assert_unqueued(event_id)  # memory implementation never writes SQL

    def run_processes(self, target, *extra):
        context = multiprocessing.get_context("spawn")
        barrier, result = context.Barrier(3), context.Queue()
        processes = [context.Process(target=target, args=(self.path, *extra, barrier, result)) for _ in range(3)]
        try:
            for process in processes:
                process.start()
            output = [result.get(timeout=60) for _ in processes]
            for process in processes:
                process.join(timeout=60)
                self.assertEqual(process.exitcode, 0)
            return output
        finally:
            for process in processes:
                if process.is_alive():
                    process.terminate()
                    process.join()
                process.close()
            result.close()
            result.join_thread()

    def test_three_concurrent_application_deliveries(self):
        _, event_id = self.event()
        self.assertEqual(sorted(self.run_processes(queue_process, event_id)), ["committed", "state-conflict", "state-conflict"])
        with self.factory.read() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM oc_outbox").fetchone()[0], 1)
        self.assertEqual(ObjectDbInformationRepository(self.path).get(event_id)["stage"], "actioned")

    def test_three_concurrent_claims_are_disjoint(self):
        store = SqliteMessageStore(self.path)
        for i in range(15):
            store.append(OutboxMessage(str(i), "test", {}, utc_now()))
        batches = self.run_processes(claim_process)
        self.assertTrue(all(isinstance(batch, list) and len(batch) == 5 for batch in batches), batches)
        self.assertEqual(len({mid for batch in batches for mid, _ in batch}), 15)
        self.assertEqual(len({token for batch in batches for _, token in batch}), 3)

    def test_three_process_project_cas(self):
        ObjectDbProjectRepository(self.path).put(make_project(), expected_revision=None)
        self.assertEqual(sorted(self.run_processes(cas_process)), ["cas-conflict", "cas-conflict", "committed"])
        self.assertEqual(ObjectDbProjectRepository(self.path).project("one-creator").revision, 2)

    def test_expiry_same_worker_aba_mark_and_release_fencing(self):
        store = SqliteMessageStore(self.path)
        store.append(OutboxMessage("aba", "test", {}, utc_now()))
        old = store.claim(worker_id="reused")[0]
        with self.factory.transaction() as conn:
            conn.execute("UPDATE oc_outbox SET claimed_at='2000-01-01T00:00:00Z'")
        for action in (store.mark_sent, lambda **kw: store.release(error="old", **kw)):
            with self.assertRaisesRegex(RuntimeError, "fence"):
                action(message_id="aba", worker_id="reused", lease_token=old.lease_token)
        current = store.claim(worker_id="reused")[0]
        self.assertNotEqual(current.lease_token, old.lease_token)
        for action in (store.mark_sent, lambda **kw: store.release(error="old", **kw)):
            with self.assertRaisesRegex(RuntimeError, "fence"):
                action(message_id="aba", worker_id="reused", lease_token=old.lease_token)
        with self.assertRaisesRegex(RuntimeError, "fence"):
            store.mark_sent(message_id="aba", worker_id="different", lease_token=current.lease_token)
        store.release(message_id="aba", worker_id="reused", lease_token=current.lease_token, error="retry")
        latest = store.claim(worker_id="reused")[0]
        self.assertEqual(latest.attempts, 1)
        self.assertNotEqual(latest.lease_token, current.lease_token)
        store.mark_sent(message_id="aba", worker_id="reused", lease_token=latest.lease_token)
        self.assertFalse(store.claim(worker_id="reused"))

    def test_outbox_and_inbox_share_transaction_and_close(self):
        for commit in (False, True):
            with self.factory.uow() as unit:
                connection = unit.connection
                store = SqliteMessageStore(factory=self.factory, connection=connection)
                with self.assertRaises(TransactionError):
                    store.claim(worker_id="no-network-in-uow")
                store.append(OutboxMessage("both", "test", {}, utc_now()))
                store.record(consumer="test", message_id="both", payload_hash="hash")
                self.assertTrue(connection.in_transaction)
                with self.factory.read() as separate:
                    self.assertEqual(separate.execute("SELECT count(*) FROM oc_outbox").fetchone()[0], 0)
                if commit:
                    unit.commit()
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")
            with self.factory.read() as separate:
                for table in ("oc_outbox", "oc_inbox"):
                    self.assertEqual(separate.execute(f"SELECT count(*) FROM {table}").fetchone()[0], int(commit))

    def test_caught_execute_and_borrow_failure_poison_commit(self):
        for sql in ("INSERT INTO missing VALUES (1)", "INSERT INTO oc_inbox VALUES ('p','one','h','now')"):
            with self.factory.uow() as unit:
                unit.connection.execute("INSERT INTO oc_inbox VALUES ('p','one','h','now')")
                with self.assertRaises(sqlite3.DatabaseError):
                    unit.connection.execute(sql)
                with self.assertRaises(TransactionError):
                    unit.commit()
            with self.factory.read() as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM oc_inbox").fetchone()[0], 0)
        with self.factory.uow() as unit:
            with self.assertRaises(ValueError):
                with self.factory.transaction(connection=unit.connection) as borrowed:
                    borrowed.execute("INSERT INTO oc_inbox VALUES ('p','one','h','now')")
                    raise ValueError("caught domain failure")
            self.assertTrue(unit.connection.in_transaction)
            with self.assertRaises(TransactionError):
                unit.commit()

    def test_handle_thread_process_and_cross_database_rejected(self):
        with self.factory.uow() as unit:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                with self.assertRaises(sqlite3.ProgrammingError):
                    executor.submit(unit.connection.execute, "SELECT 1").result()
            with patch("storage.relational.os.getpid", return_value=-1):
                with self.assertRaises(TransactionError):
                    unit.connection.execute("SELECT 1")
            foreign = storage_runtime(Path(self.temp.name) / "foreign.db").relational
            with self.assertRaises(TransactionError):
                ObjectDbInformationRepository(factory=foreign, connection=unit.connection).counts()

    def test_project_business_write_borrowed_rollback_and_independent_visibility(self):
        for commit in (False, True):
            with self.factory.uow() as unit:
                repo = ObjectDbProjectRepository(factory=self.factory, connection=unit.connection)
                repo.put(make_project(), expected_revision=None)
                self.assertEqual(repo.project("one-creator").title, "One Creator")
                self.assertEqual(ObjectDbProjectRepository(self.path).projects(), [])
                SqliteMessageStore(factory=self.factory, connection=unit.connection).append(
                    OutboxMessage("project", "test", {}, utc_now()))
                if commit:
                    unit.commit()
            self.assertEqual(len(ObjectDbProjectRepository(self.path).projects()), int(commit))
            with self.factory.read() as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM project").fetchone()[0], int(commit))
                self.assertEqual(conn.execute("SELECT count(*) FROM oc_outbox").fetchone()[0], int(commit))

    def test_catalog_captures_environment_once(self):
        with patch.dict(os.environ, {"OC_STORAGE_ROOT": self.temp.name}):
            catalog, runtime = configure_storage(catalog=StorageCatalog())
        with patch.dict(os.environ, {"OC_STORAGE_ROOT": "/tmp/not-this-resource"}):
            self.assertEqual(catalog.instance_root, Path(self.temp.name))
            self.assertEqual(catalog.location("oc.object-db").path, runtime.relational.path)

    def test_all_owner_repositories_borrow_without_open_commit_or_close(self):
        self.assertEqual(len(REPOSITORIES), 14)
        with self.factory.uow() as unit:
            connection = unit.connection
            with patch.object(self.factory, "connect", side_effect=AssertionError("participant opened connection")), \
                    patch.object(ClosingConnection, "commit", side_effect=AssertionError("participant committed")), \
                    patch.object(ClosingConnection, "close", side_effect=AssertionError("participant closed")):
                for module, name, method, args in REPOSITORIES:
                    with self.subTest(repository=name):
                        cls = getattr(importlib.import_module(module), name)
                        repo = cls(factory=self.factory, connection=connection)
                        if args is None:
                            getattr(repo, method)(project_ref="project://x", machine_ref="machine://x", root_fingerprint="f")
                        else:
                            getattr(repo, method)(*args)
                        with repo._write() as borrowed:
                            self.assertIs(borrowed, connection)
                            borrowed.execute("INSERT INTO oc_inbox VALUES (?,?,?,?)", (name, "one", "hash", "now"))
                        self.assertTrue(connection.in_transaction)
            unit.commit()
        with self.factory.read() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM oc_inbox").fetchone()[0], 14)
        for module, name, _, _ in REPOSITORIES:
            cls = getattr(importlib.import_module(module), name)
            with self.assertRaises(ValueError):
                cls()
            with self.assertRaises(ValueError):
                cls(self.path.with_name("different.db"), factory=self.factory)
            with self.assertRaises(sqlite3.ProgrammingError):
                with cls(factory=self.factory, connection=connection)._read():
                    pass

    def test_cold_assembly_and_root_isolation(self):
        from oc_app.bootstrap.services import ApplicationServices
        from oc_app.bootstrap.background_workers import build_information_delivery_worker
        from automation.runtime import build_automation_application
        other_root = Path(self.temp.name) / "other"
        # The automation worker reads Team from the served managed graph; the
        # source is configured but never contacted during cold assembly.
        with patch.dict(os.environ, {"OC_STORAGE_ROOT": str(other_root),
                                     "OC_AUTOMATION_TEAM_URL": "http://127.0.0.1:1",
                                     "OC_AUTOMATION_TEAM_TOKEN": "cold-assembly"}), \
                patch("sqlite3.connect", side_effect=AssertionError("cold DB")), \
                patch("socket.socket", side_effect=AssertionError("cold network")):
            services = ApplicationServices(storage_catalog=self.catalog, sql_runtime=self.runtime)
            worker = build_information_delivery_worker(worker_id="test", batch_size=1,
                                                       storage_catalog=self.catalog, sql_runtime=self.runtime)
            from storage.providers.openviking import OpenVikingStore
            automation = build_automation_application(storage_catalog=self.catalog, sql_runtime=self.runtime,
                                                      content_store=OpenVikingStore())
            self.assertIs(worker.store._factory, self.factory)
            self.assertIs(automation.repository.factory, self.factory)
            repositories = [value for value in vars(services).values() if hasattr(value, "factory")]
            repositories += [services.work_api.plan_receipts, services.audit_api.repository,
                             services.information_api.repository]
            # Existing repositories plus Account, Notifications, Authorization,
            # the Resident report ledger, and Work leases.
            self.assertEqual(len(repositories), 19)
            self.assertTrue(all(repo.factory is self.factory for repo in repositories))
            self.assertIs(services._storage_catalog, self.catalog)
            with self.assertRaises(ValueError):
                configure_storage(storage_root=other_root, catalog=self.catalog)
            with self.assertRaises(ValueError):
                configure_storage(path=other_root / "foreign.db", storage_root=self.temp.name,
                                  runtime=self.runtime)
            with self.assertRaises(ValueError):
                configure_storage(path=self.path, storage_root=other_root)
            with self.assertRaises(ValueError):
                ApplicationServices(storage_root=other_root, sql_runtime=self.runtime)
        self.assertFalse(other_root.exists())

    def test_v1_frozen_upgrade_requeues_only_claims(self):
        legacy_path = Path(self.temp.name) / "legacy.db"
        # The historical v1 image ends at messaging.v1. Later baseline-capable
        # migrations are not part of that old image or a valid ledger prefix.
        schemas = registered_schemas()
        boundary = next(i for i, m in enumerate(schemas) if m.migration_id == "messaging.v2")
        frozen = schemas[:boundary]
        self.assertEqual(len(frozen), 15)
        self.assertTrue(all(m.baseline for m in frozen))
        old = StorageRuntime(path=legacy_path, migrations=frozen)
        old.initialize()
        with old.relational.transaction() as conn:
            checksums = dict(conn.execute("SELECT migration_id,checksum FROM oc_storage_migration"))
            for state in ("pending", "claimed", "sent"):
                conn.execute("INSERT INTO oc_outbox(message_id,topic,payload_json,created_at,state,claimed_by,claimed_at) VALUES (?, 'test','{}','now',?,'old','now')", (state, state))
        current = storage_runtime(legacy_path)
        with self.assertRaises(SchemaMismatch):
            current.check()
        # Includes Team consolidation, Account recovery/identity/passwordless,
        # Notifications, Message, Assistant bindings, Authorization, Project
        # Tree, Resident reports, Reconciliation state, Work Tasks, the Notebook
        # Message retirement, and Work leases.
        self.assertEqual(current.upgrade()["registered"], 20)
        with current.relational.read() as conn:
            upgraded = dict(conn.execute('SELECT migration_id,checksum FROM oc_storage_migration'))
            self.assertEqual({key:upgraded[key] for key in checksums}, checksums)
            rows = conn.execute("SELECT message_id,state,lease_token FROM oc_outbox ORDER BY message_id").fetchall()
            self.assertEqual([tuple(row) for row in rows], [("claimed", "pending", None), ("pending", "pending", None), ("sent", "sent", None)])
        with self.assertRaises(SchemaMismatch):
            old.relational.connect()  # old binary fails closed after upgrade
        store = SqliteMessageStore(legacy_path)
        messages = store.claim(worker_id="old")
        self.assertEqual({m.message_id for m in messages}, {"pending", "claimed"})
        self.assertTrue(all(m.lease_token for m in messages))

    def test_worker_network_after_transaction_and_atleastonce(self):
        store = SqliteMessageStore(self.path)
        store.append(OutboxMessage("worker", "test", {}, utc_now()))
        seen = []

        class Dispatcher:
            async def publish(inner, **message):
                # Another writer can obtain IMMEDIATE: HTTP is outside claim UoW.
                with self.factory.transaction() as conn:
                    conn.execute("SELECT 1")
                seen.append(message["message_id"])
                if len(seen) == 1:
                    raise RuntimeError("temporary external failure")

        worker = OutboxWorker(worker_id="same", store=store, dispatcher=Dispatcher())
        self.assertEqual(asyncio.run(worker.run_once()), (0, 1))
        self.assertEqual(asyncio.run(worker.run_once()), (1, 0))
        self.assertEqual(seen, ["worker", "worker"])

    def test_auth_bootstrap_pins_project_factory_not_global(self):
        from oc_app.bootstrap.authentication import configured_auth
        from oc_app.modules.account.adapters.sql_store import AccountStore
        from oc_app.modules.account.adapters import credentials, session_tokens
        with patch.dict(os.environ, {}, clear=True), \
                patch("oc_app.bootstrap.authentication.credentials_configured", return_value=True), \
                patch("oc_app.bootstrap.authentication.secret_from_environment", return_value="x" * 32), \
                patch("sqlite3.connect", side_effect=AssertionError("cold auth DB")):
            auth = configured_auth(issuer="https://issuer.test", resource="https://resource.test",
                                   storage_catalog=self.catalog, sql_runtime=self.runtime)
        verifiers = auth.verifier.verifiers
        self.assertEqual(len(verifiers), 2)
        for verifier in verifiers:
            self.assertIs(verifier.project_api.factory, self.factory)
        # A second assembly cannot retarget an existing verifier's Project view.
        other = AccountStore(factory=self.factory)
        for verifier in verifiers:
            self.assertIsNot(verifier.store, other)
            self.assertEqual(verifier.project_api.list_projects(), {"projects": []})

    def test_service_compile_uses_supplied_runtime_without_io(self):
        from contexture.server import ContextureOptions
        from oc_app.bootstrap.service import build_service_host
        environment = {
            "OC_CONTENT_PROVIDER": "local",
            "OC_STORAGE_ROOT": str(self.catalog.instance_root),
        }
        with patch.dict(os.environ, environment), \
            patch("sqlite3.connect", side_effect=AssertionError("cold service DB")), \
                patch("socket.socket", side_effect=AssertionError("cold service network")):
            from oc_app.bootstrap.graph_managed import ManagedGraphSettings, managed_service_options
            host = build_service_host(
                ContextureOptions(transport="streamable-http", host="127.0.0.1", port=8932),
                storage_catalog=self.catalog, sql_runtime=self.runtime,
                **managed_service_options(ManagedGraphSettings(
                    "managed", self.catalog.instance_root / "state/graph/runtime")),
            )
        self.assertIs(host.compiled.index.channels.services.relational, self.factory)
        self.assertIs(host.compiled.index.channels.services, host.http.module_routes.channels)


if __name__ == "__main__":
    unittest.main(verbosity=2)
