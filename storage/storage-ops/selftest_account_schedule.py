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
            else: result=credentials.revoke(value,owner='owner-a')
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
        self.assertEqual(current.upgrade()['registered'], len(schemas) - boundary)
        with current.relational.read() as c:
            after=dict(c.execute('SELECT migration_id,checksum FROM oc_storage_migration'))
        self.assertEqual({k:after[k] for k in before},before)
        self.assertEqual(current.upgrade()['registered'],0)
        with self.assertRaises(SqlStorageError):old.check()

    def test_authority_missing_and_cold_multi_instance(self):
        factory=self.target(); other=AccountStore(factory=factory,project_api=EmptyProjects())
        with self.assertRaises(SqlStorageError):other.adapter(users).ensure_owner('other')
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

    def test_account_json_import_is_retired(self):
        # Round two (06-F30): the legacy JSON converter is gone; only empty init remains.
        source=self.root/'users.json'; source.write_text('{}')
        with self.assertRaises(ValueError):
            imp.plan(dataset='account',sources={'users':str(source)},factory=self.target())
        factory=self.target()
        imp.initialize_empty(dataset='account',factory=factory)
        self.assertIsNone(AccountStore(factory=factory).adapter(users).get('owner-a'))

    def test_multiprocess_identity_and_device_once(self):
        self.users.invite_identity('member-a','member-a@example.test')
        self.race('identity','member-a@example.test')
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

    def test_schedule_owner_dataset_is_retired(self):
        # OC no longer owns schedules; its import path is gone and refuses clearly.
        with self.assertRaises(ValueError):imp.owner_contract('schedule')
        with self.assertRaises(ValueError):imp.initialize_empty(dataset='schedule',factory=self.target())

    def test_session_config_isolation_and_revoked_fallback(self):
        from oc_app.bootstrap.services import ApplicationServices
        with patch.dict(os.environ,{'OC_ACCOUNT_SESSION_SECRET':'first-secret-isolated-1234567890123456'}):
            first=ApplicationServices(goal_db_path=self.store.factory.path)
        with patch.dict(os.environ,{'OC_ACCOUNT_SESSION_SECRET':'second-secret-isolated-123456789012345'}):
            second=ApplicationServices(goal_db_path=self.store.factory.path)
        self.assertNotEqual(first.account_session_secret,second.account_session_secret)
        writer=self.store.factory.connect();self.addCleanup(writer.close)
        provisioned=self.credentials.issue('provisioned',owner='owner-a')['token']
        self.credentials.revoke('provisioned',owner='owner-a')
        class Legacy:
            async def verify(self,token):raise AssertionError('revoked credential fell through')
        verifier=session_tokens.CompositeTokenVerifier((credentials.AccountCredentialTokenVerifier(store=self.store),Legacy()))
        self.assertIsNone(asyncio.run(verifier.verify(provisioned)))

    def test_unactivated_auth_never_fallback(self):
        factory=self.target()
        imp.initialize_empty(dataset='account',factory=factory)
        target=AccountStore(factory=factory)
        writer=factory.connect();self.addCleanup(writer.close)
        with factory.transaction() as c:c.execute("UPDATE oc_account_authority SET state='verified'")
        class Legacy:
            async def verify(self,token):raise AssertionError('storage error fell through to anonymous/legacy')
        chain=session_tokens.CompositeTokenVerifier((credentials.AccountCredentialTokenVerifier(store=target),Legacy()))
        with self.assertRaises(SqlStorageError):asyncio.run(chain.verify('any-token'))


if __name__=='__main__':
    unittest.main(verbosity=2)
