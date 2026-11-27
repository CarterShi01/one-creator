#!/usr/bin/env python3
"""P2a contracts. All databases are disposable /tmp fixtures, no production I/O."""

from __future__ import annotations

from contextlib import closing
from dataclasses import replace
import ast
import asyncio
import multiprocessing
import importlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from storage.api import (Migration, MigrationRegistry, SchemaMismatch, SQLitePolicy,
                         StorageBusy, StorageRuntime, SqlStorageError, TransactionError,
                         immediate_transaction)
from storage.migrations import LEDGER, _migration_lock, statements
from oc_app.bootstrap.storage import registered_schemas, storage_runtime
from oc_app.platform.messaging import SqliteMessageStore, OutboxMessage


IDENTITIES = Path(__file__).with_name("migration-identities.json")


def identity_drift(migrations):
    """Differences between the given migrations (in ledger order) and the frozen identity list."""
    frozen = [tuple(row) for row in json.loads(IDENTITIES.read_text(encoding="utf-8"))["migrations"]]
    current = [(*migration.identity(), migration.baseline)
               for migration in MigrationRegistry(migrations).migrations]
    drift = [f"#{index}: frozen={old} current={new}"
             for index, (old, new) in enumerate(zip(frozen, current)) if old != new]
    if len(frozen) != len(current):
        drift.append(f"count: frozen={len(frozen)} current={len(current)}")
    return drift


def concurrent_init(path, output):
    try:
        output.put(storage_runtime(path).initialize())
    except Exception as exc:
        output.put(repr(exc))


def interrupted_upgrade(path):
    import storage.migrations as migrations
    original = migrations._execute

    def stop_after_ddl(connection, sql, **kwargs):
        original(connection, sql, **kwargs)
        if "interrupted_marker" in sql and connection.execute("PRAGMA database_list").fetchone()[2]:
            os._exit(23)  # real abrupt process death, not exception rollback

    migrations._execute = stop_after_ddl
    new = Migration("interrupt.v1", "interrupt", 1,
                    "CREATE TABLE interrupted_marker(id INTEGER PRIMARY KEY);",
                    ("messaging.v1",))
    StorageRuntime(path=path, migrations=(*registered_schemas(), new)).upgrade()


class RelationalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="oc-p2a-", dir="/tmp")
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "data" / "oc.db"
        self.runtime = storage_runtime(self.path)

    def raw(self):
        return closing(sqlite3.connect(self.path, isolation_level=None))

    def legacy(self, *, transform=lambda sql: sql):
        self.path.parent.mkdir()
        with self.raw() as connection:
            for migration in registered_schemas():
                if not migration.baseline:
                    break  # The initial contiguous prefix is the old ledgerless image.
                for statement in statements(transform(migration.sql)):
                    connection.execute(statement)
            connection.execute("PRAGMA user_version=73")
            connection.execute("CREATE TABLE unknown_payload(id TEXT PRIMARY KEY, value BLOB)")
            connection.execute("INSERT INTO unknown_payload VALUES ('old', x'001122')")

    def test_registered_migration_identities_match_the_frozen_list(self):
        self.assertEqual(identity_drift(registered_schemas()), [])
        schemas = registered_schemas()
        renamed = (*schemas[:5], replace(schemas[5], owner=schemas[5].owner + "x"), *schemas[6:])
        self.assertTrue(identity_drift(renamed))
        self.assertTrue(identity_drift(schemas[:-1]))

    def test_cold_construct_and_missing_database(self):
        modules = (
            ("oc_app.modules.project.adapters", "ObjectDbProjectRepository"),
            ("oc_app.modules.project.adapters", "ObjectDbKnowledgePromotionRepository"),
            ("oc_app.modules.audit.adapters", "ObjectDbReceiptRepository"),
            ("oc_app.modules.automation.sources.adapters", "ObjectDbInformationRepository"),
            ("oc_app.modules.automation.inbox.adapters", "ObjectDbMessageRepository"),
        )
        constructors = [getattr(importlib.import_module(module), name) for module, name in modules]
        from oc_app.bootstrap.background_workers import build_information_delivery_worker
        from oc_app.bootstrap.services import ApplicationServices
        with patch("sqlite3.connect", side_effect=AssertionError("cold SQLite open")), \
                patch("socket.socket", side_effect=AssertionError("cold network")):
            runtime = storage_runtime(self.path)
            for constructor in constructors:
                constructor(factory=runtime.relational)
            SqliteMessageStore(self.path)
            with patch.dict(os.environ, {"OC_STORAGE_ROOT": self.temp.name}):
                ApplicationServices(goal_db_path=self.path, storage_root=self.temp.name)
                build_information_delivery_worker(worker_id="test", batch_size=1)
        self.assertFalse(self.path.parent.exists())
        for action in (runtime.check, runtime.relational.connect, runtime.upgrade):
            with self.assertRaises(SqlStorageError):
                action()
        self.assertFalse(self.path.parent.exists())

    def test_init_policy_close_and_idempotence(self):
        self.assertEqual(self.runtime.initialize()["registered"], len(registered_schemas()))
        self.assertEqual(self.runtime.initialize()["registered"], 0)
        self.assertEqual(self.runtime.upgrade()["registered"], 0)
        with self.runtime.relational.connect() as connection:
            self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            self.assertEqual(connection.execute("PRAGMA synchronous").fetchone()[0], 2)
            self.assertEqual(connection.execute("PRAGMA busy_timeout").fetchone()[0], 30_000)
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            tables = connection.execute("SELECT count(*) FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchone()[0]
            # 68 owner tables + ledger: Automation added three, five tables of the
            # automation OC used to run itself were dropped by retired.drop.v1, and
            # retired.drop.v2 dropped the Project Intent graph, retired.drop.v3 the
            # Project execution workspaces and binding tickets, retired.drop.v4 the
            # three Project Adoption tables, retired.drop.v5 the knowledge-sync
            # bindings and Coverage, retired.drop.v6 the four Team usage tables;
            # account.v6 added the session sign-out table and retired.drop.v7
            # dropped four retired tables (assistant, hand host link, schedule).
            # automation.v2 adds router-seat intent, schedules and settled runs.
            self.assertEqual(tables, 56)
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")
        self.assertEqual(self.runtime.check()["status"], "ready")

    def test_verified_legacy_keeps_unknown_values_and_user_version(self):
        self.legacy()
        self.assertTrue(self.runtime.initialize()["baseline"])
        with self.raw() as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 73)
            self.assertEqual(connection.execute("SELECT value FROM unknown_payload").fetchone()[0], b"\x00\x11\x22")
            schemas = registered_schemas()
            baseline = next(index for index, migration in enumerate(schemas) if not migration.baseline)
            # Only the initial ledgerless image is registered as baseline. A
            # later baseline-capable owner (notification.v1) is applied normally.
            expected = [("applied", len(schemas) - baseline), ("baseline", baseline)]
            self.assertEqual(connection.execute(
                f"SELECT result,count(*) FROM {LEDGER} GROUP BY result ORDER BY result"
            ).fetchall(), expected)

    def test_bad_structure_index_constraint_and_partial_baseline_rejected(self):
        # Later baseline-capable owners are applied, never blindly registered.
        schemas = registered_schemas()
        notification = next(index for index, row in enumerate(schemas) if row.migration_id == "notification.v1")
        self.assertTrue(schemas[notification].baseline)
        self.assertEqual(schemas[notification + 1].migration_id, "message.v1")
        self.assertFalse(schemas[notification + 1].baseline)
        historical_end = next(index for index, row in enumerate(schemas) if row.migration_id == "automation.v2") + 1
        self.assertEqual(
            [migration.migration_id for migration in schemas[notification + 2:historical_end]],
            ["authorization.v1", "assistant.v1", "project.v2", "team.v2", "resident.v1",
             "account.v3", "account.v4", "reconciliation.v1", "account.v5", "work.tasks.v1",
             "message.v2", "work.leases.v1", "work.planning.v2", "work.tasks.v2",
             "automation.v1", "retired.drop.v1", "retired.drop.v2",
             "retired.drop.v3",
             "retired.drop.v4", "retired.drop.v5",
             "retired.drop.v6", "account.v6", "retired.drop.v7", "retired.drop.v8",
             "project.v3", "retired.drop.v9", "automation.v2"],
        )
        by_id = {migration.migration_id: migration for migration in schemas}
        expected_dependencies = {
            "account.v3": ("resident.v1",), "account.v4": ("account.v3",),
            "reconciliation.v1": ("account.v4",), "account.v5": ("reconciliation.v1",),
            "work.tasks.v1": (), "message.v2": ("message.v1",),
            "work.leases.v1": ("work.tasks.v1",), "work.planning.v2": ("work.planning.v1",),
            "work.tasks.v2": ("work.leases.v1",), "automation.v1": ("work.tasks.v2",),
            "retired.drop.v1": ("automation.v1",), "retired.drop.v2": ("retired.drop.v1",),
            "retired.drop.v3": ("retired.drop.v2",), "retired.drop.v4": ("retired.drop.v3",),
            "retired.drop.v5": ("retired.drop.v4",), "retired.drop.v6": ("retired.drop.v5",),
            "account.v6": ("retired.drop.v6",), "retired.drop.v7": ("account.v6",),
            "retired.drop.v8": ("retired.drop.v7",), "project.v3": ("retired.drop.v8",),
            "retired.drop.v9": ("project.v3",), "automation.v2": ("retired.drop.v9",),
        }
        for migration_id, dependencies in expected_dependencies.items():
            self.assertFalse(by_id[migration_id].baseline)
            self.assertEqual(by_id[migration_id].dependencies, dependencies)
        self.assertIn("team.v2", by_id["resident.v1"].dependencies)
        variants = (
            ("owner_ref   TEXT NOT NULL", "owner_ref   TEXT"),
            ("CHECK(id = 'current')", "CHECK(id = 'other')"),
            ("ON area(owner_ref, status)", "ON area(status, owner_ref)"),
            ("ON DELETE CASCADE", "ON DELETE RESTRICT"),
            ("UNIQUE(owner_ref, machine_ref)", "UNIQUE(machine_ref)"),
        )
        for index, (before, after) in enumerate(variants):
            with self.subTest(index=index):
                self.path = Path(self.temp.name) / str(index) / "oc.db"
                self.runtime = storage_runtime(self.path)
                self.legacy(transform=lambda sql: sql.replace(before, after))
                with self.assertRaises(SchemaMismatch):
                    self.runtime.initialize()
                with self.raw() as connection:
                    self.assertFalse(connection.execute("SELECT 1 FROM sqlite_schema WHERE name=?", (LEDGER,)).fetchone())
                    self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone()[0], "delete")
        with self.raw() as connection:
            connection.execute("DROP TABLE oc_inbox")
        with self.assertRaises(SchemaMismatch):
            self.runtime.initialize()

    def test_legacy_index_missing_or_extra_trigger_rejected(self):
        self.legacy()
        with self.raw() as connection:
            connection.execute("DROP INDEX oc_outbox_delivery")
        with self.assertRaises(SchemaMismatch):
            self.runtime.initialize()
        with self.raw() as connection:
            connection.execute("CREATE INDEX oc_outbox_delivery ON oc_outbox(state, created_at, message_id)")
            connection.execute("CREATE TRIGGER unexpected AFTER INSERT ON oc_inbox BEGIN DELETE FROM oc_inbox; END;")
        with self.assertRaises(SchemaMismatch):
            self.runtime.initialize()

    def test_legacy_fk_violation_rejected_without_ledger(self):
        self.legacy()
        with self.raw() as connection:
            connection.execute("INSERT INTO project_member VALUES ('missing','principal://test')")
        with self.assertRaises(SchemaMismatch):
            self.runtime.initialize()

    def test_missing_unknown_checksum_version_and_dependency_fail_closed(self):
        self.legacy()
        with self.assertRaises(SchemaMismatch):
            self.runtime.relational.connect()
        self.runtime.initialize()
        for update in (
            "UPDATE oc_storage_migration SET checksum='wrong' WHERE migration_id='goal.v1'",
            "UPDATE oc_storage_migration SET version=99 WHERE migration_id='goal.v1'",
            "UPDATE oc_storage_migration SET migration_id='future' WHERE migration_id='goal.v1'",
            "DELETE FROM oc_storage_migration WHERE migration_id='project.v1'",
        ):
            with self.subTest(update=update), self.raw() as connection:
                rows = connection.execute(f"SELECT * FROM {LEDGER}").fetchall()
                connection.execute(update)
                for action in (self.runtime.check, self.runtime.upgrade, self.runtime.initialize):
                    with self.assertRaises(SchemaMismatch):
                        action()
                connection.execute(f"DELETE FROM {LEDGER}")
                connection.executemany(f"INSERT INTO {LEDGER} VALUES (?,?,?,?,?,?,?)", rows)
        changed = (replace(registered_schemas()[0], sql=registered_schemas()[0].sql + "\n"), *registered_schemas()[1:])
        with self.assertRaises(SchemaMismatch):
            StorageRuntime(path=self.path, migrations=changed).upgrade()

    def test_additive_upgrade_and_old_new_runtime_version_bounds(self):
        self.runtime.initialize()
        extra = Migration("extra.v1", "extra", 1, "CREATE TABLE extra(id TEXT PRIMARY KEY);", ("messaging.v1",))
        newer = StorageRuntime(path=self.path, migrations=(*registered_schemas(), extra))
        with self.assertRaises(SchemaMismatch):
            newer.check()
        self.assertEqual(newer.upgrade()["registered"], 1)
        self.assertEqual(newer.check()["migrations"], len(registered_schemas()) + 1)
        with self.assertRaises(SchemaMismatch):
            self.runtime.check()

    def test_project_tree_upgrade_preserves_the_production_ledger_prefix(self):
        schemas = registered_schemas()
        # The frozen production prefix ends before the newest append-only
        # migrations. Team v2 and Account v3/v4 must not be inserted beside
        # their historical owner migrations.
        tail = ["project.v2", "team.v2", "resident.v1", "account.v3", "account.v4",
                "reconciliation.v1", "account.v5", "work.tasks.v1", "message.v2",
                "work.leases.v1", "work.planning.v2", "work.tasks.v2",
                "automation.v1", "retired.drop.v1", "retired.drop.v2",
                "retired.drop.v3", "retired.drop.v4", "retired.drop.v5",
                "retired.drop.v6", "account.v6", "retired.drop.v7", "retired.drop.v8",
                "project.v3", "retired.drop.v9", "automation.v2"]
        boundary = next(index for index, row in enumerate(schemas) if row.migration_id == "project.v2")
        previous = schemas[:boundary]
        tail.extend(row.migration_id for row in schemas[boundary + len(tail):])
        old_runtime = StorageRuntime(path=self.path, migrations=previous)
        self.assertEqual(old_runtime.initialize()["registered"], len(previous))
        with self.raw() as connection:
            self.assertEqual(
                [row[0] for row in connection.execute(
                    f"SELECT migration_id FROM {LEDGER} ORDER BY rowid"
                )],
                [migration.migration_id for migration in previous],
            )
        self.assertEqual(self.runtime.upgrade()["registered"], len(tail))
        with self.raw() as connection:
            self.assertEqual(
                [row[0] for row in connection.execute(
                    f"SELECT migration_id FROM {LEDGER} ORDER BY rowid DESC LIMIT ?", (len(tail),)
                )][::-1],
                tail,
            )
        self.assertEqual(self.runtime.check()["migrations"], len(schemas))

    def test_failed_ddl_and_ledger_are_one_transaction(self):
        self.runtime.initialize()
        extra = Migration("broken.v1", "broken", 1,
                          "CREATE TABLE rollback_marker(id INTEGER); INSERT INTO absent VALUES (1);", ("messaging.v1",))
        with self.assertRaises(sqlite3.Error):
            StorageRuntime(path=self.path, migrations=(*registered_schemas(), extra)).upgrade()
        with self.raw() as connection:
            self.assertFalse(connection.execute("SELECT 1 FROM sqlite_schema WHERE name='rollback_marker'").fetchone())
            self.assertEqual(connection.execute(f"SELECT count(*) FROM {LEDGER}").fetchone()[0],
                             len(registered_schemas()))
        self.runtime.check()

    def test_failed_fresh_init_rolls_back_ledger_and_all_ddl(self):
        extra = Migration("broken.v1", "broken", 1, "CREATE TABLE marker(id INT); SELECT absent FROM nope;", ("messaging.v1",))
        with self.assertRaises(sqlite3.Error):
            StorageRuntime(path=self.path, migrations=(*registered_schemas(), extra)).initialize()
        with self.raw() as connection:
            self.assertEqual(connection.execute("SELECT name FROM sqlite_schema").fetchall(), [])
        with self.assertRaises(SchemaMismatch):
            self.runtime.check()
        self.runtime.initialize()

    def test_statement_parser_and_trigger_are_transactional(self):
        extra = Migration("parser.v1", "parser", 1, """
            CREATE TABLE parser(id INTEGER PRIMARY KEY, value TEXT);
            CREATE TRIGGER parser_value AFTER INSERT ON parser BEGIN
                UPDATE parser SET value='two; statements' WHERE id=NEW.id;
            END;
            INSERT INTO parser(id,value) VALUES (1, 'one; literal');
        """, ("messaging.v1",))
        runtime = StorageRuntime(path=self.path, migrations=(*registered_schemas(), extra))
        runtime.initialize()
        with runtime.relational.connect() as connection:
            self.assertEqual(connection.execute("SELECT value FROM parser").fetchone()[0], "two; statements")

    def test_incomplete_wal_activation_is_fail_closed_and_explicitly_resumable(self):
        self.runtime.initialize()
        with self.raw() as connection:
            self.assertEqual(connection.execute("PRAGMA journal_mode=DELETE").fetchone()[0], "delete")
        with self.assertRaises(SchemaMismatch):
            self.runtime.check()
        self.assertEqual(self.runtime.upgrade()["registered"], 0)
        self.runtime.check()

    def test_transaction_escape_and_user_version_mutation_denied(self):
        self.runtime.initialize()
        for sql in ("COMMIT;", "PRAGMA user_version=0;", "DELETE FROM oc_storage_migration;", "VACUUM;"):
            with self.subTest(sql=sql):
                migration = Migration("escape.v1", "escape", 1, sql, ("messaging.v1",))
                with self.assertRaises(sqlite3.Error):
                    StorageRuntime(path=self.path, migrations=(*registered_schemas(), migration)).upgrade()
                self.runtime.check()

    def test_upgrade_cannot_drop_or_rewrite_unknown_data(self):
        self.legacy()
        self.runtime.initialize()
        for sql in ("DROP TABLE unknown_payload;", "DELETE FROM unknown_payload;",
                    "ALTER TABLE unknown_payload ADD COLUMN hidden TEXT;"):
            with self.subTest(sql=sql):
                migration = Migration("bad-owner.v1", "bad-owner", 1, sql, ("messaging.v1",))
                with self.assertRaises(sqlite3.Error):
                    StorageRuntime(path=self.path, migrations=(*registered_schemas(), migration)).upgrade()
                with self.raw() as connection:
                    self.assertEqual(connection.execute("SELECT value FROM unknown_payload").fetchone()[0], b"\x00\x11\x22")
                self.runtime.check()

    def test_interrupted_process_rolls_back_and_retry_is_explicit(self):
        self.runtime.initialize()
        process = multiprocessing.get_context("spawn").Process(target=interrupted_upgrade, args=(str(self.path),))
        process.start()
        process.join(20)
        self.assertEqual(process.exitcode, 23)
        with self.raw() as connection:
            self.assertFalse(connection.execute("SELECT 1 FROM sqlite_schema WHERE name='interrupted_marker'").fetchone())
        self.runtime.check()
        self.runtime.upgrade()

    def test_concurrent_initialization_and_lock_timeout(self):
        context = multiprocessing.get_context("spawn")
        output = context.Queue()
        processes = [context.Process(target=concurrent_init, args=(str(self.path), output)) for _ in range(3)]
        for process in processes:
            process.start()
        for process in processes:
            process.join(25)
            self.assertEqual(process.exitcode, 0)
        results = [output.get(timeout=3) for _ in processes]
        self.assertTrue(all(isinstance(result, dict) for result in results), results)
        self.assertEqual(sorted(result["registered"] for result in results),
                         [0, 0, len(registered_schemas())])
        quick = storage_runtime(self.path, policy=SQLitePolicy(busy_timeout_ms=25))
        with _migration_lock(self.runtime.relational), self.assertRaises(StorageBusy):
            quick.upgrade()
        with self.runtime.relational.transaction(), self.assertRaises(StorageBusy):
            with quick.relational.transaction():
                pass

    def test_readonly_live_wal_and_check_are_nonmutating(self):
        self.runtime.initialize()
        with self.runtime.relational.connect() as writer:
            # Keep WAL/SHM alive. mode=ro must observe new commits, not immutable.
            with immediate_transaction(writer):
                writer.execute("INSERT INTO oc_inbox VALUES ('r','a','hash','now')")
            def snapshot():
                # mode=ro uses live WAL reader marks in SHM. That is not a
                # business write, and immutable would be incorrect here.
                return {p.name: None if p.name.endswith("-shm") else
                        (p.stat().st_mtime_ns, p.read_bytes())
                        for p in self.path.parent.iterdir()}
            before = snapshot()
            self.runtime.check()
            self.assertEqual(snapshot(), before)
            with self.runtime.relational.connect(readonly=True) as reader:
                self.assertEqual(reader.execute("SELECT count(*) FROM oc_inbox").fetchone()[0], 1)
                with self.assertRaises(sqlite3.OperationalError):
                    reader.execute("INSERT INTO oc_inbox VALUES ('r','bad','hash','now')")
                with immediate_transaction(writer):
                    writer.execute("INSERT INTO oc_inbox VALUES ('r','b','hash','now')")
                self.assertEqual(reader.execute("SELECT count(*) FROM oc_inbox").fetchone()[0], 2)
            # The intentional writer changed WAL; a separate check must not.
            before = snapshot()
            self.runtime.check()
            self.assertEqual(snapshot(), before)

    def test_readonly_does_not_activate_wal_or_ledger(self):
        self.legacy()
        before = {p.name: p.read_bytes() for p in self.path.parent.iterdir()}
        with self.assertRaises(SchemaMismatch):
            self.runtime.check()
        self.assertEqual({p.name: p.read_bytes() for p in self.path.parent.iterdir()}, before)

    def test_check_sql_trace_never_writes_or_switches_journal(self):
        self.runtime.initialize()
        original = sqlite3.connect
        queries = []

        def traced(database, *args, **kwargs):
            connection = original(database, *args, **kwargs)
            if database != ":memory:":
                self.assertIn("mode=ro", str(database))
                self.assertNotIn("immutable", str(database))
                connection.set_trace_callback(queries.append)
            return connection

        with patch("sqlite3.connect", side_effect=traced), \
                patch.object(Path, "mkdir", side_effect=AssertionError("check mkdir")):
            self.runtime.check()
        self.assertTrue(queries)
        for query in queries:
            sql = query.strip().upper()
            self.assertTrue(sql.startswith(("SELECT", "PRAGMA")), sql)
            self.assertFalse("JOURNAL_MODE=" in sql.replace(" ", ""), sql)

    def test_hosts_check_before_service_or_worker_start(self):
        from oc_app.hosts.service import main as service
        from oc_app.hosts.workers import information_delivery as worker
        for module, entry, downstream in (
            (service, service.main, "options_from_environment"),
            (worker, lambda: asyncio.run(worker.run()), "build_information_delivery_worker"),
        ):
            with (
                patch.object(module, "configure_storage", return_value=(None, self.runtime)),
                patch.object(StorageRuntime, "check", side_effect=SchemaMismatch("not ready")),
                patch.object(module, downstream, side_effect=AssertionError("started prematurely")),
            ):
                with self.assertRaises(SchemaMismatch):
                    entry()

    def test_storage_has_no_owner_import_and_delegates_have_no_mechanics(self):
        for name in ("relational.py", "migrations.py", "runtime.py", "api.py"):
            tree = ast.parse((REPO / "storage" / name).read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    self.assertFalse((node.module or "").startswith(("oc_app", "hands")))
        for name in ("oc_app/platform/persistence/object_db.py", "oc_app/bootstrap/retired_schemas.py",
                     "oc_app/platform/messaging/sqlite_store.py"):
            source = (REPO / name).read_text()
            self.assertNotIn("sqlite3.connect(", source)
            self.assertNotIn(".executescript(", source)
            self.assertNotIn('execute("PRAGMA', source)

    def test_uow_participation_commit_rollback_and_close(self):
        self.runtime.initialize()
        factory = self.runtime.relational
        message = OutboxMessage(message_id="shared", topic="test", payload={}, created_at="now")
        for commit in (False, True):
            with factory.uow() as uow:
                connection = uow.connection
                with factory.transaction(connection=connection) as borrowed:
                    self.assertIs(borrowed, connection)
                    borrowed.execute("INSERT INTO oc_inbox VALUES ('u','a','hash','now')")
                store = SqliteMessageStore(self.path, factory=factory, connection=connection)
                store.append(message)
                self.assertTrue(connection.in_transaction)
                with self.assertRaises(TransactionError):
                    with immediate_transaction(connection):
                        pass
                if commit:
                    uow.commit()
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")
            with factory.connect() as reader:
                self.assertEqual(reader.execute("SELECT count(*) FROM oc_inbox").fetchone()[0], int(commit))
                self.assertEqual(reader.execute("SELECT count(*) FROM oc_outbox").fetchone()[0], int(commit))
        with self.assertRaises(ValueError):
            with factory.uow() as uow:
                SqliteMessageStore(self.path, factory=factory, connection=uow.connection).record(
                    consumer="fail", message_id="x", payload_hash="h")
                raise ValueError("business failure")
        with factory.connect() as reader:
            self.assertEqual(reader.execute("SELECT count(*) FROM oc_inbox").fetchone()[0], 1)
            with self.assertRaises(TransactionError):
                with factory.transaction(connection=reader):
                    pass
        with factory.connect() as forgotten:
            forgotten.execute("BEGIN IMMEDIATE")
            forgotten.execute("DELETE FROM oc_inbox")
        with factory.connect() as reader:
            self.assertEqual(reader.execute("SELECT count(*) FROM oc_inbox").fetchone()[0], 1)

    def test_registry_dependency_validation(self):
        first = Migration("a", "owner-a", 1, "CREATE TABLE a(id INT);", ("b",))
        second = Migration("b", "owner-b", 1, "CREATE TABLE b(id INT);")
        self.assertEqual(MigrationRegistry((first, second)).migrations, (second, first))
        for migrations in ((first,), (first, first), (first, replace(second, dependencies=("a",)))):
            with self.assertRaises(ValueError):
                MigrationRegistry(migrations)

    def test_shared_connection_wrong_resource_rejected(self):
        self.runtime.initialize()
        other = storage_runtime(Path(self.temp.name) / "other.db")
        other.initialize()
        with self.runtime.relational.uow() as uow:
            with self.assertRaises(TransactionError):
                with other.relational.transaction(connection=uow.connection):
                    pass
        with self.assertRaises(ValueError):
            SqliteMessageStore(self.path, factory=other.relational)

    def test_restored_backup_retains_ledger_recognition(self):
        from storage.sqlite_backup import create_backup, restore_backup
        self.runtime.initialize()
        backup = Path(self.temp.name) / "backup.db"
        created = create_backup(self.path, backup)
        restored = Path(self.temp.name) / "restored.db"
        restore_backup(backup, restored, created["manifest"])
        self.assertEqual(storage_runtime(restored).check()["migrations"], len(registered_schemas()))

    def test_cli_explicit_init_upgrade_check_and_missing(self):
        def cli(action):
            return subprocess.run([sys.executable, "-B", "-m", "oc_app.hosts.cli.storage_sql", action,
                                   "--database", str(self.path)], cwd=REPO, capture_output=True, text=True)
        self.assertEqual(cli("check").returncode, 2)
        self.assertFalse(self.path.parent.exists())
        for action in ("init", "upgrade"):
            result = cli(action)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(cli('check').returncode, 2)
        from oc_app.bootstrap.storage import configure_storage, activate_sql_storage
        catalog, runtime = configure_storage(path=self.path)
        activate_sql_storage(catalog=catalog, runtime=runtime, mode='fresh', source_digest='cli-fixture')
        self.assertEqual(cli('check').returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
