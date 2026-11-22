#!/usr/bin/env python3
"""Team SQL owner: migration, authority, import and multiprocess contracts.

The usage ledger that shared this selftest was removed in 2026-11 (round one, D10).
"""
from pathlib import Path
import contextlib
import io
import json
import multiprocessing
import tempfile
import unittest

from oc_app.bootstrap import owner_import as imp
from oc_app.bootstrap.storage import storage_runtime, registered_schemas, configure_storage
from oc_app.modules.team.adapters.sql_state import (
    KINDS, RECORD_KINDS, SqlDraftRepository, TeamSession)
from oc_app.modules.team.application import TeamApplication, TeamActor
from storage import StorageRuntime
from storage.relational import SqlStorageError


def competing(path, barrier, output):
    factory = storage_runtime(path).relational
    try:
        repo = SqlDraftRepository(factory=factory)
        rows = repo.rows()
        barrier.wait(30)
        rows[0]['status'] = 'approved'
        repo.save(rows)
        output.put('ok')
    except ValueError:
        output.put('conflict')
    except BaseException as exc:
        output.put(type(exc).__name__)


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='oc-p3b-', dir='/tmp')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.runtime = storage_runtime(self.root/'object.db')
        self.runtime.initialize()
        self.factory = self.runtime.relational

    def activate(self, *datasets):
        for dataset in datasets or ('team',):
            imp.initialize_empty(dataset=dataset, factory=self.factory)

    def source(self, name, value, raw=False):
        path = self.root/name
        path.write_bytes(value if raw else json.dumps(value).encode())
        return str(path)

    def team_sources(self):
        return {
            'drafts': self.source('drafts.json', [{'draft_id':'trd_1','body':'name: demo',
                'status':'pending','created_at':'2026-09-10T00:00:00Z','decision':None}]),
            'ops': self.source('ops.json', {'schema_version':1,'runs':[],'routines':[],'promotions':{}}),
            'learning': self.source('learning.json', {'schema_version':1,'tasks':[],'batches':[],'recommendations':[]}),
        }

    def lifecycle(self, dataset, sources):
        plan = imp.plan(dataset=dataset,sources=sources,factory=self.factory)
        imp.apply(plan,factory=self.factory,approved_plan_digest=plan.digest)
        imp.apply(plan,factory=self.factory,approved_plan_digest=plan.digest)
        self.assertEqual(imp.verify(plan,factory=self.factory)['status'],'equivalent')
        with self.assertRaises(ValueError):
            imp.activate(plan,factory=self.factory,approved_plan_digest=plan.digest)
        imp.activate(plan,factory=self.factory,approved_plan_digest=plan.digest,writers_frozen=True)
        return plan

    def test_frozen_pre_team_upgrade(self):
        schemas = registered_schemas()
        boundary = next(i for i, m in enumerate(schemas) if m.migration_id == 'team.v1')
        # The production migration ledger is append-only: the historical Team
        # boundary remains unchanged and new owners follow the full old prefix.
        self.assertEqual(boundary, 18)
        old = StorageRuntime(path=self.root/'old.db',migrations=schemas[:boundary])
        old.initialize()
        with old.relational.read() as c:
            before = dict(c.execute('SELECT migration_id,checksum FROM oc_storage_migration'))
        current = storage_runtime(self.root/'old.db')
        self.assertEqual(current.upgrade()['registered'], len(schemas) - boundary)
        with current.relational.read() as c:
            after = dict(c.execute('SELECT migration_id,checksum FROM oc_storage_migration'))
        self.assertEqual({k:after[k] for k in before},before)
        with self.assertRaises(SqlStorageError):
            old.check()

    def test_team_v2_consolidates_legacy_tables_without_payload_drift(self):
        schemas = registered_schemas()
        boundary = next(i for i, m in enumerate(schemas) if m.migration_id == 'team.v1')
        path = self.root/'team-v1.db'
        legacy = StorageRuntime(path=path, migrations=schemas[:boundary + 1])
        legacy.initialize()
        expected = {}
        with legacy.relational.transaction() as c:
            c.execute("INSERT INTO oc_team_authority VALUES (1,'active','legacy',1,'2026-10-21T00:00:00Z')")
            for kind in KINDS:
                expected[kind] = []
                for position in (0, 1):
                    identity = f'shared-{position}'
                    revision = position + 2
                    payload = json.dumps(
                        {'kind': kind, 'position': position},
                        sort_keys=True, separators=(',', ':'),
                    )
                    c.execute(
                        f'INSERT INTO oc_team_{kind} VALUES (?,?,?,?)',
                        (identity, revision, position, payload),
                    )
                    expected[kind].append(
                        (kind, identity, revision, position, payload)
                    )
        current = storage_runtime(path)
        self.assertGreater(current.upgrade()['registered'], 0)
        self.assertEqual(current.upgrade()['registered'], 0)
        with current.relational.read() as c:
            for kind in KINDS:
                rows = c.execute(
                    'SELECT kind,id,revision,position,payload FROM oc_team_record '
                    'WHERE kind=? ORDER BY position,id',
                    (kind,),
                ).fetchall()
                # retired.drop.v6/v7 delete the rows of the retired SkillOpt, learning
                # and acquisition kinds; suggestion rows stay, unread (D10).
                self.assertEqual([tuple(row) for row in rows],
                                 expected[kind] if kind in RECORD_KINDS + ('suggestion',) else [])
            legacy_tables = c.execute("SELECT count(*) FROM sqlite_schema WHERE type='table' AND name LIKE 'oc_team_%' AND name NOT IN ('oc_team_authority','oc_team_record')").fetchone()[0]
            self.assertEqual(legacy_tables, 0)

    def test_explicit_activation_no_fallback(self):
        self.source('team-drafts.json',[{'draft_id':'trap'}])
        with self.assertRaises(SqlStorageError):
            SqlDraftRepository(factory=self.factory).rows()
        self.activate('team')
        self.assertEqual(SqlDraftRepository(factory=self.factory).rows(),[])

    def test_team_import_equivalence_drift_conflict(self):
        sources = self.team_sources()
        plan = self.lifecycle('team',sources)
        repo = SqlDraftRepository(factory=self.factory)
        self.assertEqual(repo.rows()[0]['body'],'name: demo')
        rows = repo.rows(); rows[0]['status']='approved'; repo.save(rows)
        with self.assertRaises(ValueError):
            imp.apply(plan,factory=self.factory,approved_plan_digest=plan.digest)
        Path(sources['drafts']).write_text('[]')
        with self.assertRaises(ValueError):
            imp.verify(plan,factory=self.factory)

    def test_multiprocess_draft_cas(self):
        self.activate()
        drafts=SqlDraftRepository(factory=self.factory);rows=drafts.rows()
        rows.append({'draft_id':'d','status':'pending'});drafts.save(rows)
        ctx=multiprocessing.get_context('spawn')
        barrier=ctx.Barrier(3);output=ctx.Queue()
        processes=[ctx.Process(target=competing,args=(str(self.factory.path),barrier,output)) for _ in range(3)]
        for process in processes:process.start()
        try:
            results=[output.get(timeout=90) for _ in processes]
            for process in processes:
                process.join(90)
                self.assertEqual(process.exitcode,0)
            self.assertEqual(sorted(results),['conflict','conflict','ok'])
        finally:
            for process in processes:
                if process.is_alive():process.terminate()
                process.join()
            output.close();output.join_thread()

    def test_real_team_session_draft_rollback(self):
        self.activate()
        session=TeamSession(self.factory)
        drafts=SqlDraftRepository(factory=self.factory,session=session)
        team=TeamApplication(None,drafts,actor=lambda:TeamActor('test',permissions=frozenset({'team.optimize'})),clock=lambda:'now')
        def submit():
            return team.submit_draft(kind='skill',title='x',reason='test',name='x',target_scope='resource',
                                     body='name: x',source='reconciliation:run',idempotency_key='first')
        with self.assertRaises(OSError):
            with session.transaction():
                submit()
                self.assertEqual(len(drafts.rows()),1)
                raise OSError('after draft')
        self.assertEqual(drafts.rows(),[])
        submit()
        self.assertEqual(len(drafts.rows()),1)

    def test_cli_dry_default_and_redacted_receipt(self):
        from oc_app.hosts.cli.owner_storage import main
        sources=self.team_sources();sink=io.StringIO()
        args=['--dataset','team','--database',str(self.factory.path)]
        for name,path in sources.items():args.extend(['--source',name+'='+path])
        with contextlib.redirect_stdout(sink):self.assertEqual(main(args),0)
        receipt=sink.getvalue()
        self.assertNotIn(str(self.root),receipt);self.assertNotIn('name: demo',receipt)
        self.assertIn('plan-only',receipt)
        with self.factory.read() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM oc_team_authority').fetchone()[0],0)

    def test_full_team_machine_import_and_duplicate_refusal(self):
        sources=self.team_sources()
        acquisition_id='ta_'+'b'*24
        sources['acquisition:'+acquisition_id]=self.source('acquisition.json',
            {'task_id':acquisition_id,'schema_version':3,'revision':7,'updated_at':'now',
             'draft_ids':['trd_1'],'request_key':'request','status':'paused'})
        # Retired acquisition sources are accepted and not imported.
        plan=self.lifecycle('team',sources)
        self.assertEqual(sum(plan.counts.values()),1)
        Path(sources['drafts']).write_text(json.dumps(json.loads(Path(sources['drafts']).read_text())*2))
        with self.assertRaises(ValueError):imp.plan(dataset='team',sources=sources,factory=self.factory)

    def test_cross_factory_snapshot_and_heartbeat_paths(self):
        self.activate()
        other=storage_runtime(self.root/'other.db');other.initialize()
        imp.initialize_empty(dataset='team',factory=other.relational)
        first=SqlDraftRepository(factory=self.factory)
        rows=first.rows();rows.append({'draft_id':'x'})
        with self.assertRaises(ValueError):SqlDraftRepository(factory=other.relational).save(rows)
        first.save(rows)
        # The heartbeat resolves only the Storage backup directory.
        import importlib.util
        path=Path(__file__).with_name('health_paths.py')
        spec=importlib.util.spec_from_file_location('p3b_health',path)
        health=importlib.util.module_from_spec(spec);spec.loader.exec_module(health)
        catalog,runtime=configure_storage(path=self.factory.path,storage_root=self.root,runtime=self.runtime)
        self.assertEqual(len(health.paths(catalog=catalog,runtime=runtime)),1)



if __name__=='__main__':
    unittest.main(verbosity=2)
