#!/usr/bin/env python3
"""P3a disposable Linux fixtures; never discovers production sources."""
from __future__ import annotations
import asyncio
import copy
from dataclasses import replace
import json
import multiprocessing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(REPO))
from oc_app.bootstrap.storage import storage_runtime, registered_schemas
from oc_app.bootstrap import owner_import as imp
from oc_app.modules.account.adapters import users, credentials, device_authorizations as devices, session_tokens
from oc_app.modules.account.adapters.sql_store import AccountStore, bind, decode
from oc_app.modules.schedule.adapters.ownership import SqlScheduleOwnership
from oc_app.tests.account_sql_fixture import account_store, EmptyProjects
from storage.relational import SqlStorageError
from storage.runtime import StorageRuntime

VERIFIER='a'*43
SECRET='isolated-session-secret-more-than-32-bytes'


def worker(path, action, value, output):
    try:
        store=account_store(path,initialize=False)
        with bind(store):
            if action=='identity':
                subject=f"race-{multiprocessing.current_process().pid}"
                result=users.authenticate_identity(
                    'https://identity.example.test',subject,value,'Member A')['ok']
            elif action=='device':
                result=devices.exchange(value,VERIFIER,lambda row: credentials.issue(
                    'device-race',owner=row['approved_by'],engine='client',kind='client')).get('ok',False)
            elif action=='revoke': result=credentials.revoke(value,owner='owner-a')
            else:
                result=users.set_permissions('member-a','full-collaborator',{'schedule.manage':False},1)['ok']
        output.put(result)
    except Exception as e:
        output.put(type(e).__name__)


class P3aTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='oc-p3a-',dir='/tmp')
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.store=account_store(self.root/'oc.db')
        self.users=self.store.adapter(users)
        self.credentials=self.store.adapter(credentials)
        self.devices=self.store.adapter(devices)
        self.users.ensure_owner('owner-a')

    def race(self,action,value):
        ctx=multiprocessing.get_context('spawn'); queue=ctx.Queue()
        processes=[ctx.Process(target=worker,args=(self.store.factory.path,action,value,queue)) for _ in range(3)]
        for p in processes:p.start()
        result=[queue.get(timeout=90) for p in processes]
        for p in processes:
            p.join(90)
            if p.is_alive(): p.kill(); p.join(); self.fail('child timeout')
            self.assertEqual(p.exitcode,0)
        queue.close(); queue.join_thread()
        self.assertEqual(result.count(True),1,result)
        return result

    def source(self):
        self.users.invite_identity('member-a','member-a@example.test')
        self.credentials.issue('source',owner='owner-a')
        grant=self.devices.start(agent='pi',machine_ref='machine://test',machine_label='test',
                                 code_challenge=devices._challenge(VERIFIER))
        self.devices.approve(grant['user_code'],owner='owner-a')
        rows={t:self.store.rows(t) for t in ('oc_account_user','oc_account_credential','oc_account_device')}
        # Reconstruct the actual v1 file shape without projected SQL-only nulls.
        for row in rows['oc_account_user']:
            if row.get('preferences') is None: row.pop('preferences',None)
        # The offline converter still accepts the frozen historical envelope,
        # but account.v4 deliberately ignores its obsolete invite collection.
        documents={'users':{'schema_version':2,'users':rows['oc_account_user'],'invites':[]},
                   'credentials':{'schema':'oc.account-credentials/1','credentials':rows['oc_account_credential']},
                   'devices':{'schema':devices.SCHEMA,'authorizations':rows['oc_account_device']}}
        sources={}
        for name,doc in documents.items():
            path=self.root/(name+'.json');path.write_text(json.dumps(doc));sources[name]=str(path)
        return sources,documents

    def target(self):
        runtime=storage_runtime(self.root/'target.db');runtime.initialize()
        return runtime.relational

    def test_schema_upgrade_frozen_v1_v2(self):
        schemas = registered_schemas()
        boundary = next(i for i, m in enumerate(schemas) if m.migration_id == 'account.v1')
        self.assertEqual(boundary, 16)
        old=StorageRuntime(path=self.root/'old.db',migrations=schemas[:boundary])
        old.initialize()
        with old.relational.read() as c:
            before=dict(c.execute('SELECT migration_id,checksum FROM oc_storage_migration'))
        current=storage_runtime(self.root/'old.db')
        # Account v1 is followed by Team consolidation, the existing owners,
        # Assistant/Authorization bindings, Project Tree, Team consolidation,
        # and the append-only Resident report ledger.
        self.assertEqual(current.upgrade()['registered'],14)
        with current.relational.read() as c:
            after=dict(c.execute('SELECT migration_id,checksum FROM oc_storage_migration'))
        self.assertEqual({k:after[k] for k in before},before)
        self.assertEqual(current.upgrade()['registered'],0)
        with self.assertRaises(SqlStorageError):old.check()

    def test_authority_missing_and_cold_multi_instance(self):
        factory=self.target(); other=AccountStore(factory=factory,project_api=EmptyProjects())
        with self.assertRaises(SqlStorageError):other.adapter(users).ensure_owner('other')
        with self.assertRaises(SqlStorageError):SqlScheduleOwnership(factory=factory).owner_of('job')
        with patch.dict(os.environ,{'OC_PLATFORM_ROOT':str(self.root),'OC_ACCOUNT_CREDENTIAL_LEDGER':'/not/a/source'}):
            with self.assertRaises(SqlStorageError):users.list_users()
            self.assertIsNotNone(self.users.get('owner-a'))
        imp.initialize_empty(dataset='account',factory=factory)
        self.assertIsNone(other.adapter(users).get('owner-a'))
        with patch('sqlite3.connect',side_effect=AssertionError('cold DB')):
            from oc_app.bootstrap.services import ApplicationServices
            a=ApplicationServices(goal_db_path=self.store.factory.path)
            b=ApplicationServices(goal_db_path=factory.path)
        self.assertNotEqual(a.account_store.factory.path,b.account_store.factory.path)
        self.assertIsNone(b.account_api.get_account('owner-a'))
        self.assertIsNotNone(a.account_api.get_account('owner-a'))

    def test_account_import_equivalence_activation_idempotency(self):
        sources,_=self.source();factory=self.target()
        p=imp.plan(dataset='account',sources=sources,factory=factory)
        text=json.dumps(p.receipt())
        for row in self.store.rows('oc_account_credential'):self.assertNotIn(row['hash'],text)
        imp.apply(p,factory=factory,approved_plan_digest=p.digest)
        imp.apply(p,factory=factory,approved_plan_digest=p.digest)
        target=AccountStore(factory=factory,project_api=EmptyProjects())
        with self.assertRaises(SqlStorageError):target.adapter(users).get('owner-a')
        imp.verify(p,factory=factory)
        with self.assertRaises(ValueError):imp.activate(p,factory=factory,approved_plan_digest=p.digest)
        imp.activate(p,factory=factory,approved_plan_digest=p.digest,writers_frozen=True)
        imp.activate(p,factory=factory,approved_plan_digest=p.digest,writers_frozen=True)
        self.assertEqual(target.adapter(users).get('owner-a'),self.users.get('owner-a'))
        self.assertFalse(hasattr(target.adapter(users),'authenticate'))
        for path in sources.values():self.assertTrue(Path(path).is_file())
        target.adapter(users).revoke_sessions('owner-a')
        with self.assertRaises(ValueError):imp.apply(p,factory=factory,approved_plan_digest=p.digest)

    def test_source_drift_bad_json_bad_rows_and_conflict(self):
        sources,documents=self.source();factory=self.target()
        p=imp.plan(dataset='account',sources=sources,factory=factory)
        path=Path(sources['users']); original=path.read_bytes()
        path.write_bytes(original+b' ')
        with self.assertRaises(ValueError):imp.apply(p,factory=factory,approved_plan_digest=p.digest)
        for bad in (b'{',b'{"schema_version":1,"schema_version":2}',b'NaN'):
            path.write_bytes(bad)
            with self.assertRaises(ValueError):imp.plan(dataset='account',sources=sources,factory=factory)
        path.write_bytes(original)
        bad=copy.deepcopy(documents['credentials']);bad['credentials'].append('not-a-row')
        Path(sources['credentials']).write_text(json.dumps(bad))
        with self.assertRaises(ValueError):imp.plan(dataset='account',sources=sources,factory=factory)
        Path(sources['credentials']).write_text(json.dumps(documents['credentials']))
        imp.initialize_empty(dataset='account',factory=factory)
        target=AccountStore(factory=factory,project_api=EmptyProjects())
        target.adapter(users).ensure_owner('different')
        with self.assertRaises(ValueError):imp.plan(dataset='account',sources=sources,factory=factory)

    def test_nonempty_exact_match_and_v1_permissions(self):
        sources,documents=self.source();factory=self.target()
        documents['users']['schema_version']=1
        for row in documents['users']['users']:
            for key in ('permission_profile','permission_overrides','permission_revision'):row.pop(key)
        Path(sources['users']).write_text(json.dumps(documents['users']))
        rows,_=imp.source_data('account',sources)
        with factory.transaction() as c:
            for t,values in rows.items():
                for row in values:
                    c.execute(f'INSERT INTO {t} ({",".join(row)}) VALUES ({",".join("?" for _ in row)})',tuple(row.values()))
        p=imp.plan(dataset='account',sources=sources,factory=factory)
        imp.apply(p,factory=factory,approved_plan_digest=p.digest)
        imp.verify(p,factory=factory)

    def test_multiprocess_identity_permission_and_device_once(self):
        self.users.invite_identity('member-a','member-a@example.test')
        self.race('identity','member-a@example.test')
        self.race('permission','')
        request=self.devices.start(agent='pi',machine_ref='machine://race',machine_label='race',
                                   code_challenge=devices._challenge(VERIFIER))
        code=self.devices.approve(request['user_code'],owner='owner-a')['authorization_code']
        self.race('device',code)
        self.assertEqual(len(self.store.rows('oc_account_credential')),1)

    def test_device_issuance_failure_rolls_back_both(self):
        request=self.devices.start(agent='pi',machine_ref='machine://rollback',machine_label='rollback',
                                   code_challenge=devices._challenge(VERIFIER))
        code=self.devices.approve(request['user_code'],owner='owner-a')['authorization_code']
        def failed(row):
            self.credentials.issue('rollback',owner=row['approved_by'])
            raise ValueError('injected after issuance')
        with self.assertRaises(ValueError):self.devices.exchange(code,VERIFIER,failed)
        self.assertEqual(self.store.rows('oc_account_credential'),[])
        self.assertIsNone(self.store.rows('oc_account_device')[0]['consumed_at'])
        self.assertTrue(self.devices.exchange(code,VERIFIER,lambda row:self.credentials.issue('ok',owner=row['approved_by']))['ok'])

    def test_fresh_crossprocess_revocation_readonly_verifiers(self):
        writer=self.store.factory.connect()
        self.addCleanup(writer.close)
        token=self.credentials.issue('revoke-race',owner='owner-a')['token']
        with self.store.factory.uow() as unit:
            borrowed=AccountStore(factory=self.store.factory,connection=unit.connection)
            with self.assertRaises(SqlStorageError):
                asyncio.run(credentials.AccountCredentialTokenVerifier(store=borrowed).verify(token))
        verifier=credentials.AccountCredentialTokenVerifier(store=self.store)
        self.assertIsNotNone(asyncio.run(verifier.verify(token)))
        self.race('revoke','revoke-race')
        with patch.object(self.store.factory,'transaction',side_effect=AssertionError('auth write')):
            self.assertIsNone(asyncio.run(verifier.verify(token)))
            session=session_tokens.issue(self.users.get('owner-a'),secret=SECRET,ttl_seconds=300)
            sv=session_tokens.AccountSessionTokenVerifier(SECRET,self.store)
            self.assertIsNotNone(asyncio.run(sv.verify(session)))
        self.users.revoke_sessions('owner-a')
        self.assertIsNone(asyncio.run(sv.verify(session)))

    def test_schedule_import_permissions_adoption_and_isolation(self):
        from oc_app.modules.schedule.adapters.adopt_system_jobs import adopt
        path=self.root/'ownership.json'; path.write_text(json.dumps({'schema_version':1,'own':{'cron:job-a':'owner-a'}}))
        factory=self.store.factory
        p=imp.plan(dataset='schedule',sources={'ownership':str(path)},factory=factory)
        imp.apply(p,factory=factory,approved_plan_digest=p.digest)
        imp.verify(p,factory=factory)
        imp.activate(p,factory=factory,approved_plan_digest=p.digest,writers_frozen=True)
        ownership=SqlScheduleOwnership(factory=factory)
        self.assertTrue(ownership.owned_by('job-a','owner-a'))
        with self.assertRaises(PermissionError):ownership.claim('job-a','other')
        path.write_text('broken legacy source ignored by runtime')
        ownership.claim('job-b','owner-b')
        self.assertEqual(ownership.owner_of('job-a'),'owner-a')
        manifest=self.root/'jobs.json';manifest.write_text('{"jobs":[{"name":"system"}]}')
        class Provider:
            @staticmethod
            def list_jobs():return [{'name':'system','id':'system-job'}]
        self.assertEqual(adopt(ownership=ownership,manifest=manifest,provider=Provider)['claimed'],['system-job'])
        self.assertEqual(adopt(ownership=ownership,manifest=manifest,provider=Provider)['unchanged'],['system-job'])
        self.assertEqual(path.read_text(),'broken legacy source ignored by runtime')

    def test_cli_dry_apply_verify_activate_and_permissions(self):
        from oc_app.hosts.cli.owner_storage import main
        import contextlib,io
        sources,_=self.source(); factory=self.target(); artifact=self.root/'plan.json'
        common=['--dataset','account','--database',str(factory.path),'--plan-file',str(artifact)]
        options=[arg for name,path in sources.items() for arg in ('--source',name+'='+path)]
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(['plan',*common,*options]),0)
        receipt=json.loads(output.getvalue()); digest=receipt['plan_digest']
        with factory.read() as c:self.assertEqual(c.execute('SELECT count(*) FROM oc_account_user').fetchone()[0],0)
        self.assertEqual(artifact.stat().st_mode & 0o777,0o600)
        for operation in ('apply','verify','activate'):
            flags=[] if operation=='verify' else ['--approved-plan-digest',digest]
            if operation=='activate':flags.append('--writers-frozen')
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main([operation,*common,*flags]),0)
        self.assertEqual(factory.path.stat().st_mode & 0o777,0o600)
        self.assertIsNotNone(AccountStore(factory=factory).adapter(users).get('owner-a'))

    def test_readonly_plan_source_and_schedule_rejections(self):
        source=self.root/'own.json';source.write_text('{"schema_version":1,"own":{"cron:a":"alice"}}')
        source.chmod(0o444);factory=self.target()
        p=imp.plan(dataset='schedule',sources={'ownership':str(source)},factory=factory)
        source.chmod(0o600);source.write_text('{"schema_version":1,"own":{"cron:a":"bob"}}')
        with self.assertRaises(ValueError):imp.apply(p,factory=factory,approved_plan_digest=p.digest)
        for content in ('{','{"schema_version":1,"own":{"cron:a":null}}','{"schema_version":1,"own":{"job":"alice"}}'):
            source.write_text(content)
            with self.assertRaises(ValueError):imp.plan(dataset='schedule',sources={'ownership':str(source)},factory=factory)
        source.write_text('{"schema_version":1,"own":{"cron:a":"alice"}}')
        p=imp.plan(dataset='schedule',sources={'ownership':str(source)},factory=factory)
        imp.apply(p,factory=factory,approved_plan_digest=p.digest)
        imp.apply(p,factory=factory,approved_plan_digest=p.digest)
        other=self.root/'alias';other.symlink_to(self.root,target_is_directory=True)
        with self.assertRaises(Exception):imp.plan(dataset='schedule',sources={'ownership':str(other/'own.json')},factory=factory)

    def test_session_config_isolation_and_revoked_fallback(self):
        from oc_app.bootstrap.services import ApplicationServices
        with patch.dict(os.environ,{'OC_ACCOUNT_SESSION_SECRET':'first-secret-isolated-1234567890123456'}):
            first=ApplicationServices(goal_db_path=self.store.factory.path)
        with patch.dict(os.environ,{'OC_ACCOUNT_SESSION_SECRET':'second-secret-isolated-123456789012345'}):
            second=ApplicationServices(goal_db_path=self.store.factory.path)
        self.assertNotEqual(first.account_session_secret,second.account_session_secret)
        writer=self.store.factory.connect();self.addCleanup(writer.close)
        provisioned='non-prefixed-test-credential'
        self.credentials.register_provisioned(provisioned,label='provisioned',owner='owner-a',engine='cc')
        self.credentials.revoke('provisioned',owner='owner-a')
        with self.assertRaises(ValueError):self.credentials.register_provisioned(provisioned,label='provisioned',owner='owner-a',engine='cc')
        class Legacy:
            async def verify(self,token):raise AssertionError('revoked credential fell through')
        verifier=session_tokens.CompositeTokenVerifier((credentials.AccountCredentialTokenVerifier(store=self.store),Legacy()))
        self.assertIsNone(asyncio.run(verifier.verify(provisioned)))

    def test_expired_import_and_unactivated_auth_never_fallback(self):
        sources,documents=self.source();factory=self.target()
        documents['devices']['authorizations'][0]['expires_at']='2000-01-01T00:00:00Z'
        code=documents['devices']['authorizations'][0]['user_code']
        Path(sources['devices']).write_text(json.dumps(documents['devices']))
        p=imp.plan(dataset='account',sources=sources,factory=factory)
        imp.apply(p,factory=factory,approved_plan_digest=p.digest)
        imp.activate(p,factory=factory,approved_plan_digest=p.digest,writers_frozen=True)
        target=AccountStore(factory=factory)
        self.assertEqual(target.adapter(devices).get(code)['error'],'not_found')
        self.assertEqual(target.rows('oc_account_device')[0]['expires_at'],'2000-01-01T00:00:00Z')
        writer=factory.connect();self.addCleanup(writer.close)
        with factory.transaction() as c:c.execute("UPDATE oc_account_authority SET state='verified'")
        class Legacy:
            async def verify(self,token):raise AssertionError('storage error fell through to anonymous/legacy')
        chain=session_tokens.CompositeTokenVerifier((credentials.AccountCredentialTokenVerifier(store=target),Legacy()))
        with self.assertRaises(SqlStorageError):asyncio.run(chain.verify('any-token'))

    def test_schedule_readonly_permission_and_cross_instance(self):
        factory=self.target();imp.initialize_empty(dataset='schedule',factory=factory)
        repo=SqlScheduleOwnership(factory=factory);repo.claim('a','alice')
        other=SqlScheduleOwnership(factory=self.store.factory)
        with self.assertRaises(SqlStorageError):other.owner_of('a')
        writer=factory.connect();self.addCleanup(writer.close)
        directory=factory.path.parent
        # Database readonly under a real non-root UID; reads use live sidecars.
        if os.geteuid()==0:self.fail('permission test requires unprivileged UID')
        for suffix in ('','-wal','-shm'):
            file=Path(str(factory.path)+suffix)
            if file.exists():file.chmod(0o444)
        try:
            self.assertEqual(repo.owner_of('a'),'alice')
            with self.assertRaises((SqlStorageError,sqlite3.DatabaseError)):repo.claim('b','bob')
            self.assertIsNone(repo.owner_of('b'))
        finally:
            for suffix in ('','-wal','-shm'):
                file=Path(str(factory.path)+suffix)
                if file.exists():file.chmod(0o600)


if __name__=='__main__':
    unittest.main(verbosity=2)
