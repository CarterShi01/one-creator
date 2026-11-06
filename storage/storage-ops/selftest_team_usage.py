#!/usr/bin/env python3
"""P3b isolated migration, authority, atomic cursor and multiprocess contracts."""
from pathlib import Path
import contextlib
import copy
import io
import json
import multiprocessing
import os
import tempfile
import unittest
from unittest.mock import patch

from oc_app.bootstrap import owner_import as imp
from oc_app.bootstrap.storage import storage_runtime, registered_schemas, configure_storage
from oc_app.modules.team.adapters.sql_state import (
    KINDS, SqlDraftRepository, SqlTeamOpsRepository, SqlAcquisitionRepository,
    SqlLearningRepository, SqlSuggestions, TeamSession)
from oc_app.modules.team.adapters.sql_usage import UsageStore
from oc_app.modules.team.adapters import gateway_usage, otel_usage
from oc_app.modules.team.application import TeamApplication, TeamActor
from storage import FileStore, StorageRuntime
from storage.relational import SqlStorageError


def competing(path, operation, barrier, output):
    factory = storage_runtime(path).relational
    try:
        if operation == 'draft':
            repo = SqlDraftRepository(factory=factory)
            rows = repo.rows()
            barrier.wait(30)
            rows[0]['status'] = 'approved'
            repo.save(rows)
        elif operation == 'cursor':
            store = UsageStore(factory=factory)
            observed = store.cursor('gateway:fixture')
            barrier.wait(30)
            store.counters(source='gateway:fixture', observed=observed, current={'server':7},kind='mcp',hand='*')
        elif operation == 'acquisition':
            repo = SqlAcquisitionRepository(factory=factory)
            barrier.wait(30)
            with repo.edit('ta_'+'a'*24) as row:
                if row['revision'] != 1:
                    raise ValueError('CAS')
                row['revision'] += 1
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
        for dataset in datasets or ('team','usage'):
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

    def usage_sources(self):
        event = {'name':'skill','kind':'skill','ts':3601,'user':'test-owner','count':3}
        return {
            'events:frozen': self.source('events.jsonl', (json.dumps(event)+'\n'+json.dumps(event)+'\n').encode(),True),
            'cursor:hermes:fixture': self.source('cursor.json', {'dev/skill':6}),
            'cutover': self.source('cutover.json', {'overlap_reconciled':True,'cursor_scopes':['hermes:fixture']}),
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
                self.assertEqual([tuple(row) for row in rows], expected[kind])
            legacy_tables = c.execute("SELECT count(*) FROM sqlite_schema WHERE type='table' AND name LIKE 'oc_team_%' AND name NOT IN ('oc_team_authority','oc_team_record')").fetchone()[0]
            self.assertEqual(legacy_tables, 0)

    def test_explicit_activation_no_fallback(self):
        self.source('team-drafts.json',[{'draft_id':'trap'}])
        self.source('resource-usage.jsonl',b'corrupt',True)
        with self.assertRaises(SqlStorageError):
            SqlDraftRepository(factory=self.factory).rows()
        with self.assertRaises(SqlStorageError):
            UsageStore(factory=self.factory).read_events()
        self.activate('team')
        self.assertEqual(SqlDraftRepository(factory=self.factory).rows(),[])
        with self.assertRaises(SqlStorageError):
            UsageStore(factory=self.factory).read_events()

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

    def test_usage_import_positions_totals_and_runtime_overlap(self):
        sources = self.usage_sources()
        self.lifecycle('usage',sources)
        store = UsageStore(factory=self.factory)
        self.assertEqual(store.usage_counts(),{'skill':6})
        with self.factory.read() as c:
            rows = c.execute('SELECT source,event_key FROM oc_usage_event ORDER BY event_key').fetchall()
        self.assertEqual([r['event_key'] for r in rows],['1','2'])
        self.assertTrue(rows[0]['source'].startswith('legacy:frozen:'))
        self.assertEqual(store.counters(source='hermes:fixture',
            observed=store.cursor('hermes:fixture'), current={'dev/skill':6},
            kind='skill',hand='external-fixture'),{})
        self.assertEqual(store.usage_counts(),{'skill':6})
        # Same runtime metadata is a distinct invocation, never content-hash merged.
        self.assertTrue(store.record('skill',kind='skill',ts=3601,user='test-owner',count=3))
        self.assertEqual(store.usage_counts(),{'skill':9})

    def test_strict_bad_lines_partial_duplicate_and_overlap_refusal(self):
        for data in (b'{bad}\n',b'{"name":"x","ts":1}',b'\n',
                     b'{"name":"x","name":"y","ts":1}\n',
                     b'{"name":"x","ts":NaN}\n', b'{"name":"x","ts":1,"count":0}\n'):
            with self.subTest(data=data):
                sources = self.usage_sources()
                Path(sources['events:frozen']).write_bytes(data)
                with self.assertRaises(ValueError):
                    imp.plan(dataset='usage',sources=sources,factory=self.factory)
        sources = self.usage_sources()
        Path(sources['cutover']).write_text('{"overlap_reconciled":false,"cursor_scopes":[]}')
        with self.assertRaises(ValueError):
            imp.plan(dataset='usage',sources=sources,factory=self.factory)

    def test_nonempty_target_and_symlink_rejected(self):
        sources = self.team_sources()
        with self.factory.transaction() as c:
            c.execute('INSERT INTO oc_team_record VALUES (\'draft\',?,1,0,?)',('other','{"draft_id":"other"}'))
        with self.assertRaises(ValueError):
            imp.plan(dataset='team',sources=sources,factory=self.factory)
        path = Path(sources['drafts']); alias=self.root/'alias'; alias.symlink_to(path)
        sources['drafts']=str(alias)
        with self.assertRaises(ValueError):
            imp.plan(dataset='team',sources=sources,factory=self.factory)

    def test_event_identity_duplicate_conflict_and_source_scoping(self):
        self.activate()
        store = UsageStore(factory=self.factory)
        event={'name':'x','ts':1}
        self.assertTrue(store.append(event,source='one',event_key='event1'))
        self.assertFalse(store.append(event,source='one',event_key='event1'))
        self.assertTrue(store.append(event,source='two',event_key='event1'))
        with self.assertRaises(ValueError):
            store.append({**event,'count':2},source='one',event_key='event1')
        self.assertEqual(store.usage_counts(),{'x':2})

    def test_atomic_cursor_failure_rolls_back_event_and_visible_gap(self):
        self.activate()
        store = UsageStore(factory=self.factory)
        text='agentgateway_mcp_requests_total{method="tools/call",server="x"} 4\n'
        with patch.object(store,'_advance',side_effect=OSError('injected')):
            with self.assertLogs('oc_app.modules.team.adapters.sql_usage',level='ERROR') as log:
                result=gateway_usage.scrape(store=store,text=text,source='gateway:test')
        self.assertIn('__error__',result)
        self.assertIn('cursor retained',str(log.output))
        self.assertEqual(store.cursor('gateway:test'),(0,{}))
        self.assertEqual(store.read_events(),[])
        self.assertEqual(gateway_usage.scrape(store=store,text=text,source='gateway:test'),{'x':4})
        self.assertEqual(gateway_usage.scrape(store=store,text=text,source='gateway:test'),{})

    def test_replayable_pages_repeat_conflict_pagination(self):
        self.activate()
        store=UsageStore(factory=self.factory)
        events=[(str(i),{'name':'x','ts':1,'count':i+1}) for i in range(5)]
        self.assertEqual(store.commit_page(source='pages',expected_revision=0,position={'page':1},events=events),5)
        self.assertEqual(store.commit_page(source='pages',expected_revision=1,position={'page':2},events=events),0)
        with self.assertRaises(ValueError):
            store.commit_page(source='pages',expected_revision=1,position={'page':3},events=[])
        collected=[]; after=None
        while True:
            page=store.page(after=after,limit=2)
            if not page['events']:break
            collected.extend(page['events']);after=page['next']
        self.assertEqual(len(collected),5)
        self.assertEqual(sum(e['count'] for e in collected),15)
        self.assertEqual(store.cursor('pages'),(2,{'page':2}))

    def test_counter_absent_series_stale_fetch_and_resets(self):
        self.activate()
        store=UsageStore(factory=self.factory)
        old=store.cursor('s')
        store.counters(source='s',observed=old,current={'a':5,'b':8},kind='mcp',hand='*')
        with self.assertRaises(ValueError):
            store.counters(source='s',observed=old,current={'a':3},kind='mcp',hand='*')
        store.counters(source='s',observed=store.cursor('s'),current={'a':6},kind='mcp',hand='*')
        self.assertEqual(store.cursor('s')[1],{'a':6,'b':8})
        self.assertEqual(store.counters(source='s',observed=store.cursor('s'),current={'a':1},kind='mcp',hand='*'),{'a':1})

    def test_push_loss_visible_and_no_content_hash_dedup(self):
        self.activate()
        store=UsageStore(factory=self.factory)
        payload={'resourceLogs':[{'scopeLogs':[{'logRecords':[{'eventName':otel_usage.SKILL_EVENT,
            'attributes':[{'key':'skill.name','value':{'stringValue':'x'}}]}]}]}]}
        self.assertEqual(otel_usage.ingest(payload,store=store,source='otel:test'),1)
        self.assertEqual(otel_usage.ingest(payload,store=store,source='otel:test'),1)
        with patch.object(store,'append',side_effect=OSError('secret sentinel')):
            with self.assertLogs('oc_app.modules.team.adapters.sql_usage',level='ERROR') as log:
                self.assertEqual(otel_usage.ingest(payload,store=store,source='otel:test'),0)
        self.assertIn('push lost',str(log.output));self.assertNotIn('secret sentinel',str(log.output))
        self.assertEqual(store.usage_counts(),{'x':2})

    def test_multiprocess_draft_acquisition_cursor_cas(self):
        self.activate()
        drafts=SqlDraftRepository(factory=self.factory);rows=drafts.rows()
        rows.append({'draft_id':'d','status':'pending'});drafts.save(rows)
        SqlAcquisitionRepository(factory=self.factory).create_idempotent(
            {'task_id':'ta_'+'a'*24,'revision':1,'updated_at':'now'})
        ctx=multiprocessing.get_context('spawn')
        for operation in ('draft','acquisition','cursor'):
            barrier=ctx.Barrier(3);output=ctx.Queue()
            processes=[ctx.Process(target=competing,args=(str(self.factory.path),operation,barrier,output)) for _ in range(3)]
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

    def test_real_team_session_draft_and_acquisition_rollback(self):
        self.activate()
        session=TeamSession(self.factory)
        acquisition=SqlAcquisitionRepository(factory=self.factory,session=session)
        drafts=SqlDraftRepository(factory=self.factory,session=session)
        identity='ta_'+'a'*24
        acquisition.create_idempotent({'task_id':identity,'revision':1,'updated_at':'now'})
        team=TeamApplication(None,drafts,actor=lambda:TeamActor('test',permissions=frozenset({'team.optimize'})),clock=lambda:'now')
        def submit():
            return team.submit_draft(kind='skill',title='x',reason='test',name='x',target_scope='resource',
                                     body='name: x',source='team-construction:'+identity,idempotency_key='first')
        with self.assertRaises(OSError):
            with acquisition.edit(identity) as row:
                result=submit();row['draft_id']=result['draft']['draft_id']
                self.assertEqual(len(drafts.rows()),1)
                raise OSError('after draft')
        self.assertEqual(drafts.rows(),[])
        self.assertNotIn('draft_id',acquisition.get(identity))
        with acquisition.edit(identity) as row:
            row['draft_id']=submit()['draft']['draft_id']
        self.assertEqual(len(drafts.rows()),1)

    def test_ops_cas_taskset_export_and_suggestions(self):
        self.activate()
        ops=SqlTeamOpsRepository(factory=self.factory,exports=FileStore(self.root/'exports'))
        first,stale=ops.state(),ops.state()
        first['runs'].append({'run_id':'r'});ops.save_state(first)
        stale['runs'].append({'run_id':'lost'})
        with self.assertRaises(ValueError):ops.save_state(stale)
        taskset={'taskset_id':'tset_test','reviewed':True,'tasks':[]}
        ops.put_taskset('tset_test',taskset)
        path=ops.taskset_path('tset_test')
        path.chmod(0o600);path.write_text('corrupt projection')
        self.assertEqual(ops.get_taskset('tset_test'),taskset)
        self.assertEqual(json.loads(ops.taskset_path('tset_test').read_text()),taskset)
        suggestions=SqlSuggestions(factory=self.factory)
        team_doc=[{'id':'t','type':'sharpen','priority':'low','title':'x','reason':'y','handoff':'z','targets':[]}]
        project_doc=[{'id':'p','type':'focus','priority':'high','title':'x','reason':'y','handoff':'z','evidence':[]}]
        suggestions.write('team',team_doc);suggestions.write('project:test',project_doc)
        self.assertEqual(suggestions.read('team'),team_doc)
        self.assertEqual(suggestions.read('project:test'),project_doc)

    def test_configuration_isolation_and_query_no_collection(self):
        from oc_app.bootstrap.operations import build_team_operations
        root=self.root/'app'
        catalog,runtime=configure_storage(storage_root=root);runtime.initialize()
        imp.initialize_empty(dataset='usage',factory=runtime.relational)
        with patch.dict(os.environ,{'OC_STORAGE_ROOT':str(self.root/'trap'),'OC_USAGE_LEDGER':str(self.root/'trap.jsonl')}):
            app=build_team_operations(storage_catalog=catalog,sql_runtime=runtime)
            app.usage.record('bound')
            with patch.object(app.usage_sweep,'sweep',side_effect=AssertionError('query collected')):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(app.run_usage(['counts']),0)
            self.assertEqual(app.usage.usage_counts(),{'bound':1})
        self.assertFalse((self.root/'trap.jsonl').exists())
        self.assertIs(app.usage.factory,runtime.relational)

    def test_explicit_database_override_operations_and_role_query(self):
        from oc_app.bootstrap.operations import build_team_operations, build_project_suggestions_writer
        self.activate()
        catalog,runtime=configure_storage(path=self.factory.path,storage_root=self.root,runtime=self.runtime)
        app=build_team_operations(storage_catalog=catalog,sql_runtime=runtime)
        self.assertIs(app.usage.factory,self.factory)
        writer=build_project_suggestions_writer(storage_catalog=catalog,sql_runtime=runtime)
        writer('test',[])
        self.assertEqual(SqlSuggestions(factory=self.factory).read('project:test'),[])
        from types import SimpleNamespace
        fake=SimpleNamespace(project_api=SimpleNamespace(list_projects=lambda:{'projects':[{'slug':'test'}]}),
            work_api=SimpleNamespace(list_tasks=lambda slug:{'tasks':[{'assignee':'role1'}]}))
        with patch('oc_app.bootstrap.services.ApplicationServices',return_value=fake) as build:
            self.assertEqual(app.usage.of('role'),{'role1':1})
            self.assertEqual(build.call_args.kwargs['goal_db_path'],self.factory.path)
            self.assertIs(build.call_args.kwargs['sql_runtime'],runtime)

    def test_same_source_alias_and_hardlink_refused_without_content_dedup(self):
        sources=self.usage_sources()
        sources['events:alias']=sources['events:frozen']
        with self.assertRaises(ValueError):imp.plan(dataset='usage',sources=sources,factory=self.factory)
        alias=self.root/'hardlink.jsonl'
        os.link(sources['events:frozen'],alias)
        sources['events:alias']=str(alias)
        with self.assertRaises(ValueError):imp.plan(dataset='usage',sources=sources,factory=self.factory)
        alias.unlink()
        alias.write_bytes(Path(sources['events:frozen']).read_bytes())
        # Distinct physical sources with identical metadata remain distinct;
        # declaring that these are independent is part of operator reconciliation.
        plan=imp.plan(dataset='usage',sources=sources,factory=self.factory)
        self.assertEqual(plan.counts['oc_usage_event'],4)

    def test_cli_dry_default_and_redacted_receipt(self):
        from oc_app.hosts.cli.owner_storage import main
        sources=self.usage_sources();sink=io.StringIO()
        args=['--dataset','usage','--database',str(self.factory.path)]
        for name,path in sources.items():args.extend(['--source',name+'='+path])
        with contextlib.redirect_stdout(sink):self.assertEqual(main(args),0)
        receipt=sink.getvalue()
        self.assertNotIn(str(self.root),receipt);self.assertNotIn('test-owner',receipt)
        self.assertIn('plan-only',receipt)
        with self.factory.read() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM oc_usage_authority').fetchone()[0],0)

    def test_full_team_machine_import_and_duplicate_refusal(self):
        sources=self.team_sources()
        acquisition_id='ta_'+'b'*24
        sources['acquisition:'+acquisition_id]=self.source('acquisition.json',
            {'task_id':acquisition_id,'schema_version':3,'revision':7,'updated_at':'now',
             'draft_ids':['trd_1'],'request_key':'request','status':'paused'})
        sources['taskset:tset_1']=self.source('taskset.json',{
            'taskset_id':'tset_1','format':'skillopt_sleep.tasks.v1','reviewed':True,'skill':'research',
            'tasks':[{'id':'t','intent':'test','reference':'ref','split':'train'},
                     {'id':'v','intent':'validate','reference':'ref','split':'val'}]})
        ops={'schema_version':1,'runs':[{'run_id':'run1','taskset_id':'tset_1','status':'candidate'}],
             'routines':[{'routine_id':'routine1','taskset_id':'tset_1','status':'disabled'}],
             'promotions':{'run1':'trd_1'}}
        Path(sources['ops']).write_text(json.dumps(ops))
        learning={'schema_version':1,'tasks':[{'task_id':'learn1','status':'paused'}],
            'batches':[{'batch_id':'batch1','task_id':'learn1','status':'ready','evidence':[{'messages':[]}]}],
            'recommendations':[{'recommendation_id':'rec1','task_id':'learn1','status':'pending'}]}
        Path(sources['learning']).write_text(json.dumps(learning))
        plan=self.lifecycle('team',sources)
        self.assertEqual(SqlAcquisitionRepository(factory=self.factory).get(acquisition_id)['revision'],7)
        self.assertEqual(SqlLearningRepository(factory=self.factory).read(),learning)
        self.assertEqual(SqlTeamOpsRepository(factory=self.factory).state(),ops)
        self.assertEqual(sum(plan.counts.values()),9)
        duplicate=copy.deepcopy(ops);duplicate['runs']*=2
        Path(sources['ops']).write_text(json.dumps(duplicate))
        with self.assertRaises(ValueError):imp.plan(dataset='team',sources=sources,factory=self.factory)

    def test_usage_import_source_drift_and_transaction_failure(self):
        sources=self.usage_sources()
        plan=imp.plan(dataset='usage',sources=sources,factory=self.factory)
        Path(sources['events:frozen']).write_bytes(Path(sources['events:frozen']).read_bytes()+b'\n')
        with self.assertRaises(ValueError):imp.apply(plan,factory=self.factory,approved_plan_digest=plan.digest)
        sources=self.usage_sources()
        plan=imp.plan(dataset='usage',sources=sources,factory=self.factory)
        from storage.relational import ClosingConnection
        original=ClosingConnection.execute
        def fail(connection, sql, *args, **kwargs):
            if sql.startswith('INSERT INTO oc_usage_cursor'):
                raise OSError('injected cursor import failure')
            return original(connection,sql,*args,**kwargs)
        with patch.object(ClosingConnection,'execute',fail):
            with self.assertRaises(OSError):imp.apply(plan,factory=self.factory,approved_plan_digest=plan.digest)
        with self.factory.read() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM oc_usage_event').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT count(*) FROM oc_usage_authority').fetchone()[0],0)
        self.lifecycle('usage',sources)

    def test_cross_factory_snapshot_and_healthy_sql_heartbeat(self):
        self.activate()
        other=storage_runtime(self.root/'other.db');other.initialize()
        imp.initialize_empty(dataset='team',factory=other.relational)
        first=SqlDraftRepository(factory=self.factory)
        rows=first.rows();rows.append({'draft_id':'x'})
        with self.assertRaises(ValueError):SqlDraftRepository(factory=other.relational).save(rows)
        first.save(rows)
        # Read-only heartbeat never updates cursor/status and rejects failed probes.
        import importlib.util
        path=Path(__file__).with_name('health_paths.py')
        spec=importlib.util.spec_from_file_location('p3b_health',path)
        health=importlib.util.module_from_spec(spec);spec.loader.exec_module(health)
        catalog,runtime=configure_storage(path=self.factory.path,storage_root=self.root,runtime=self.runtime)
        store=UsageStore(factory=self.factory)
        store.write_state({'gateway':{'__error__':'failed'},'hermes':{}})
        self.assertEqual(health.paths(catalog=catalog,runtime=runtime)[1],'0')
        store.write_state({'gateway':{},'hermes':{}})
        before=store.read_state()
        self.assertGreater(int(health.paths(catalog=catalog,runtime=runtime)[1]),0)
        self.assertEqual(store.read_state(),before)

    def test_otlp_http_failure_acknowledges_gap(self):
        import threading
        import urllib.request
        from http.server import HTTPServer
        self.activate()
        store=UsageStore(factory=self.factory)
        payload={'resourceLogs':[{'scopeLogs':[{'logRecords':[{'eventName':otel_usage.SKILL_EVENT,
            'attributes':[{'key':'skill.name','value':{'stringValue':'x'}}]}]}]}]}
        server=HTTPServer(('127.0.0.1',0),otel_usage._Handler)
        server.timeout=5;server.usage_store=store;server.usage_source='otel:test'
        with patch.object(store,'append',side_effect=OSError('injected')):
            thread=threading.Thread(target=server.handle_request);thread.start()
            try:
                request=urllib.request.Request(f'http://127.0.0.1:{server.server_address[1]}/v1/logs',
                    data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
                with urllib.request.urlopen(request,timeout=10) as response:
                    self.assertEqual(response.status,200)
                    self.assertEqual(json.load(response)['partialSuccess']['rejectedLogRecords'],1)
            finally:
                thread.join(10);server.server_close()
                self.assertFalse(thread.is_alive())
        self.assertEqual(store.read_events(),[])


if __name__=='__main__':
    unittest.main(verbosity=2)
