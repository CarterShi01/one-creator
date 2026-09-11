#!/usr/bin/env python3
"""P5 independent SQL/Account review, disposable fixtures only."""
import asyncio
import contextlib
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from oc_app.bootstrap.storage import configure_storage, storage_runtime, activate_sql_storage
from oc_app.bootstrap import owner_import as imp
from oc_app.modules.account.adapters.sql_store import AccountStore, bind, current
from oc_app.modules.account.adapters.project_view import SqlAccountProjects, InMemoryAccountProjects
from oc_app.modules.account.adapters import users, credentials, session_tokens
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.tests.account_sql_fixture import account_store
from storage.activation import OBJECT_DB_SCOPE, activate_scope, revoke_scope, StorageActivationError
from storage.relational import SQLitePolicy, SqlStorageError, StorageBusy


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='oc-p5-', dir='/tmp')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_cold_missing_revoked_layout_and_old_evidence(self):
        with patch('sqlite3.connect', side_effect=AssertionError('cold I/O')):
            catalog, runtime = configure_storage(storage_root=self.root)
        runtime.initialize()
        with self.assertRaises(StorageActivationError): runtime.check()
        # Old v2 evidence has no newly invented token or provider requirement.
        activate_scope(OBJECT_DB_SCOPE, mode='fresh', source_digest='old-reviewed', value=catalog)
        self.assertEqual(runtime.check()['status'], 'ready')
        revoke_scope(OBJECT_DB_SCOPE, reason='review', value=catalog)
        with self.assertRaises(StorageActivationError): runtime.check()
        activate_sql_storage(catalog=catalog, runtime=runtime, mode='migrated', source_digest='reviewed')
        manifest = catalog.location('storage.activation', purpose='admin').path
        doc = json.loads(manifest.read_text()); doc['layout_version'] = 1
        manifest.write_text(json.dumps(doc))
        with self.assertRaises(StorageActivationError): runtime.check()

    def test_explicit_cli_activation_not_implicit_init(self):
        from oc_app.hosts.cli.storage_sql import main
        path = self.root/'oc.db'
        flags = ['--database', str(path), '--storage-root', str(self.root)]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['init', *flags]), 0)
            self.assertEqual(main(['check', *flags]), 2)
            self.assertEqual(main(['activate', *flags]), 2)
            self.assertEqual(main(['activate', *flags, '--approved', '--mode', 'fresh', '--source-digest', 'test']), 0)
            self.assertEqual(main(['check', *flags]), 0)

    def test_project_identity_and_auth_injection_conflicts_cold(self):
        from oc_app.bootstrap.authentication import configured_auth
        from oc_app.modules.project.application import ProjectApplication
        ca, a = configure_storage(storage_root=self.root/'a')
        cb, b = configure_storage(storage_root=self.root/'b')
        pa = ProjectApplication(ObjectDbProjectRepository(factory=a.relational), None)
        pb = ProjectApplication(ObjectDbProjectRepository(factory=b.relational), None)
        with patch('sqlite3.connect', side_effect=AssertionError('cold I/O')):
            store = AccountStore(factory=a.relational, project_api=pa)
            for bad in (pb, SimpleNamespace(repository=pa.repository, list_projects=pb.list_projects), object()):
                with self.assertRaises(SqlStorageError): AccountStore(factory=a.relational, project_api=bad)
            with patch.dict(os.environ, {}, clear=True):
                for kwargs in ({'sql_runtime': b, 'storage_catalog': cb}, {'storage_catalog': cb}, {'project_api': pb}):
                    with self.assertRaises(SqlStorageError):
                        configured_auth(issuer='https://i.test', resource='https://r.test', account_store=store, **kwargs)
                configured_auth(issuer='https://i.test', resource='https://r.test', account_store=store,
                                sql_runtime=a, storage_catalog=ca)
            with self.assertRaises(SqlStorageError): credentials.AccountCredentialTokenVerifier(store=store, project_api=pb)
            with self.assertRaises(SqlStorageError): session_tokens.AccountSessionTokenVerifier('x'*32, store, pb)
        a.initialize()
        # Changing the original application after binding cannot redirect auth.
        pa.repository = pb.repository
        self.assertEqual(store.project_api.list_projects(), {'projects': []})

    def test_nofollow_metadata_db_sidecars_ancestors_and_fifo(self):
        store = account_store(self.root/'db'/'oc.db')
        for suffix in ('', '-wal', '-shm'):
            path = Path(str(store.factory.path)+suffix)
            saved = path.with_name(path.name+'.saved'); path.rename(saved)
            try:
                for kind in ('symlink', 'fifo', 'directory'):
                    if kind == 'symlink': path.symlink_to(saved)
                    elif kind == 'fifo': os.mkfifo(path)
                    else: path.mkdir()
                    with patch('sqlite3.connect', side_effect=AssertionError('must reject before native open')):
                        with self.assertRaisesRegex(SqlStorageError, 'no-follow regular DB/WAL/SHM'):
                            with store.authentication_read(): pass
                    if kind == 'directory': path.rmdir()
                    else: path.unlink()
            finally: saved.rename(path)
        alias = self.root/'alias'; alias.symlink_to(store.factory.path.parent, target_is_directory=True)
        aliased = AccountStore(factory=storage_runtime(alias/'oc.db').relational)
        with self.assertRaises(SqlStorageError):
            with aliased.authentication_read(): pass

    def test_context_binding_restored_and_no_global_fallback(self):
        a = account_store(self.root/'a.db'); b = account_store(self.root/'b.db')
        with bind(a):
            self.assertEqual(b.adapter(users).list_users(), {'ok': True, 'users': []})
            self.assertIs(current(), a)
            with self.assertRaises(ValueError): b.adapter(users).list_users(selected=self.root/'old.json')
            self.assertIs(current(), a)
            def failed():
                self.assertIs(current(), b)
                raise RuntimeError('inside bound operation')
            with self.assertRaises(RuntimeError): b.adapter(SimpleNamespace(failed=failed)).failed()
            self.assertIs(current(), a)
        with self.assertRaises(SqlStorageError): users.list_users()

    def test_approved_plan_tamper_target_and_atomic_activation(self):
        runtime = storage_runtime(self.root/'oc.db'); runtime.initialize(); factory = runtime.relational
        p = imp.plan(dataset='account', sources={}, factory=factory, empty=True)
        with self.assertRaises(ValueError): imp.apply(p, factory=factory, approved_plan_digest='wrong')
        imp.apply(p, factory=factory, approved_plan_digest=p.digest)
        with self.assertRaises(ValueError): imp.activate(p, factory=factory, approved_plan_digest=p.digest)
        with patch('storage.relational.ClosingConnection.commit', side_effect=RuntimeError('commit failure')):
            with self.assertRaises(RuntimeError):
                imp.activate(p, factory=factory, approved_plan_digest=p.digest, writers_frozen=True)
        with factory.read() as c: self.assertEqual(c.execute('SELECT state FROM oc_account_authority').fetchone()[0], 'verified')
        imp.activate(p, factory=factory, approved_plan_digest=p.digest, writers_frozen=True)
        AccountStore(factory=factory).adapter(users).ensure_owner('owner-a', plain='temporary password')
        with self.assertRaises(ValueError): imp.activate(p, factory=factory, approved_plan_digest=p.digest, writers_frozen=True)

    def test_lifecycle_unsupported_fails_before_creation(self):
        from storage.relational import require_wal_lifecycle_support
        runtime = storage_runtime(self.root/'missing'/'oc.db')
        with patch.object(sqlite3, 'Connection', object):
            with self.assertRaisesRegex(SqlStorageError, 'Python >=3.12'): runtime.initialize()
        self.assertFalse(runtime.relational.path.parent.exists())

    def test_all_production_hosts_stop_before_consumers(self):
        import importlib
        blocked = SimpleNamespace(check=lambda: (_ for _ in ()).throw(StorageActivationError('P5 startup blocked')))
        entries = (
            ('oc_app.hosts.service.main', 'main', ()),
            ('oc_app.hosts.architecture.main', 'main', ()),
            ('oc_app.hosts.workers.information_delivery', 'main', ()),
            ('oc_app.hosts.cli.project_portfolio', 'main', ([],)),
            ('oc_app.hosts.cli.project_suggestions', 'main', (['--project', 'test'],)),
            ('oc_app.hosts.cli.founder_signal_conditions', 'main', (['learning', '--healthy'],)),
            ('oc_app.hosts.cli.team_usage', 'main', ([],)),
            ('oc_app.hosts.cli.team_suggestions', 'main', ([],)),
            ('oc_app.hosts.workers.team_usage', 'main', ([],)),
            ('oc_app.hosts.workers.team_otel', 'main', ([],)),
            ('automation.prefect_flows', 'main', (['dispatch'],)),
            ('automation.prefect_flows', 'execute_task', ('test', '1', '1', 'test')),
            ('automation.prefect_flows', 'dispatch_ready', ()),
            ('automation.prefect_flows', 'reconcile_human_waits', ()),
        )
        for module_name, name, args in entries:
            module = importlib.import_module(module_name)
            function = getattr(module, name); function = getattr(function, 'fn', function)
            with self.subTest(host=module_name, entry=name), contextlib.ExitStack() as stack:
                stack.enter_context(patch('oc_app.bootstrap.storage.configure_storage', return_value=(None, blocked)))
                if hasattr(module, 'configure_storage'):
                    stack.enter_context(patch.object(module, 'configure_storage', return_value=(None, blocked)))
                with self.assertRaisesRegex(StorageActivationError, 'P5 startup blocked'): function(*args)

    def test_checkpoint_pinned_reader_pressure_recovery_and_retention(self):
        policy = SQLitePolicy(busy_timeout_ms=10, wal_autocheckpoint_pages=1,
                              wal_size_limit=4096, wal_pressure_bytes=4096)
        runtime = storage_runtime(self.root/'oc.db', policy=policy); runtime.initialize()
        f = runtime.relational
        with f.transaction() as c: c.execute('CREATE TABLE p5_pressure (value BLOB)')
        reader = f.connect(readonly=True); self.addCleanup(reader.close)
        reader.execute('BEGIN'); reader.execute('SELECT * FROM p5_pressure').fetchall()
        # Explicit low-level write seeds pressure while reader pins its snapshot.
        with f.connect() as c:
            c.execute('BEGIN IMMEDIATE'); c.execute('INSERT INTO p5_pressure VALUES (zeroblob(32768))'); c.commit()
        self.assertEqual(f.checkpoint(restart=True)['busy'], 1)
        with self.assertRaises(StorageBusy):
            with f.transaction(): pass
        reader.close()
        self.assertEqual(f.checkpoint(restart=True)['busy'], 0)
        with f.transaction() as c: c.execute('DELETE FROM p5_pressure')
        for _ in range(4):
            with f.transaction() as c: c.execute('INSERT INTO p5_pressure VALUES (1)')
        self.assertLess(Path(str(f.path)+'-wal').stat().st_size, 64*1024)
        for suffix in ('-wal', '-shm'): self.assertTrue(Path(str(f.path)+suffix).is_file())
        with f.read() as c: self.assertEqual(c.execute('SELECT count(*) FROM p5_pressure').fetchone()[0], 4)


if __name__ == '__main__': unittest.main(verbosity=2)