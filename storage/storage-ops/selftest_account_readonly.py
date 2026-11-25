#!/usr/bin/env python3
"""Real unprivileged Linux chmod and isolated bind-ro mount Account probes.

Not production certification: UID/GID, image SQLite and service restart policy
must still be rehearsed in the approved deployment window.
"""
from __future__ import annotations
import asyncio
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(REPO))
from oc_app.tests.account_sql_fixture import account_store
from oc_app.modules.account.adapters import users,credentials
from storage.relational import SqlStorageError


def reader(path,token):
    store=account_store(path,initialize=False)
    verifier=credentials.AccountCredentialTokenVerifier(store=store)
    return asyncio.run(verifier.verify(token))


def mount_child():
    # stdin carries temporary test material, never CLI/logs or persistent token copies.
    import json
    facts=json.loads(sys.stdin.readline())
    root=Path(facts['root'])
    subprocess.run(['mount','--bind',str(root),str(root)],check=True,capture_output=True)
    subprocess.run(['mount','-o','remount,bind,ro',str(root)],check=True,capture_output=True)
    # Namespace root maps to the unprivileged host UID, not host root. The ro
    # mount enforces EROFS even with namespace capabilities; separate chmod test
    # executes as uid1000 without a user namespace.
    result=subprocess.run(['findmnt','-n','-o','OPTIONS','--target',str(root)],capture_output=True,text=True,check=True)
    assert 'ro' in result.stdout.split(',') or result.stdout.startswith('ro,')
    try:
        (root/'must-not-exist').write_text('forbidden')
    except OSError as e:
        import errno
        assert e.errno==errno.EROFS
    else:raise AssertionError('mount is writable')
    print('MOUNT_RO_READY',flush=True)
    for line in sys.stdin:
        command=line.strip()
        try:
            principal=reader(root/'oc.db',facts['token'])
            print('ACCEPT' if principal is not None else 'REJECT',flush=True)
        except (SqlStorageError, __import__('sqlite3').DatabaseError):
            print('STORAGE_BLOCKED',flush=True)
        if command=='last':break


class ReadonlyTests(unittest.TestCase):
    def setUp(self):
        if os.geteuid()==0:self.fail('run under a real unprivileged Linux UID')
        self.tmp=tempfile.TemporaryDirectory(prefix='oc-p3a-ro-',dir='/tmp')
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.store=account_store(self.root/'oc.db')
        self.store.adapter(users).ensure_owner('owner-a')
        # A normal writer owns its own connection; reader never initializes WAL.
        self.writer=self.store.factory.connect()
        self.addCleanup(self.writer.close)
        self.token=self.store.adapter(credentials).issue('ro',owner='owner-a')['token']

    def permissions(self,readonly):
        self.root.chmod(0o700)
        for p in self.root.iterdir():p.chmod(0o444 if readonly else 0o600)
        self.root.chmod(0o555 if readonly else 0o700)

    def test_unprivileged_permissions_wal_checkpoint_reopen(self):
        self.permissions(True)
        try:
            self.assertIsNotNone(reader(self.root/'oc.db',self.token))
            self.writer.execute("BEGIN IMMEDIATE")
            self.writer.execute("UPDATE oc_account_credential SET revoked=1")
            self.writer.commit()
            self.assertIsNone(reader(self.root/'oc.db',self.token))
            self.writer.execute('PRAGMA wal_checkpoint(PASSIVE)')
            self.assertIsNone(reader(self.root/'oc.db',self.token))
        finally:self.permissions(False)
        self.writer.close()
        self.permissions(True)
        try:
            self.assertIsNone(reader(self.root/'oc.db',self.token))
            self.assertTrue(Path(str(self.root/'oc.db')+'-wal').is_file())
            self.assertTrue(Path(str(self.root/'oc.db')+'-shm').is_file())
        finally:self.permissions(False)

    def test_independent_readonly_bind_mount(self):
        import json
        probe=subprocess.run(['unshare','--user','--map-root-user','--mount','true'],capture_output=True)
        if probe.returncode:self.skipTest('unshare unavailable: production mount gate remains BLOCKED')
        child=subprocess.Popen(['unshare','--user','--map-root-user','--mount',
                                sys.executable,'-B',str(Path(__file__).resolve()),'--mount-child'],
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            child.stdin.write(json.dumps({'root':str(self.root),'token':self.token})+'\n');child.stdin.flush()
            line=child.stdout.readline().strip()
            if line!='MOUNT_RO_READY':
                raise AssertionError('readonly mount setup failed: '+child.stderr.read())
            def command(text):
                child.stdin.write(text+'\n');child.stdin.flush()
                return child.stdout.readline().strip()
            self.assertEqual(command('read'),'ACCEPT')
            self.store.adapter(credentials).revoke('ro',owner='owner-a')
            self.assertEqual(command('read'),'REJECT')
            self.assertEqual(self.store.factory.checkpoint(restart=True)['busy'], 0)
            self.assertEqual(command('read'),'REJECT')
            self.writer.close()
            self.assertEqual(command('read'),'REJECT')
            # Short-lived writers must not require a keeper to make ro usable.
            for index in range(3):
                self.store.adapter(credentials).issue('fresh-'+str(index), owner='owner-a')
                self.assertEqual(command('read'),'REJECT')
            self.assertEqual(self.store.factory.checkpoint(restart=True)['busy'], 0)
            self.assertEqual(command('last'),'REJECT')
            child.stdin.close();child.wait(timeout=15)
            self.assertEqual(child.returncode,0,child.stderr.read())
        finally:
            if child.poll() is None:child.kill();child.wait()
            child.stdout.close();child.stderr.close()
        self.assertFalse((self.root/'must-not-exist').exists())

    def test_missing_individual_sidecars_refuses_without_creation(self):
        for suffix in ('-wal','-shm'):
            path=Path(str(self.root/'oc.db')+suffix)
            hidden=path.with_name(path.name+'.held')
            path.rename(hidden)
            try:
                with self.assertRaises(SqlStorageError):reader(self.root/'oc.db',self.token)
                self.assertFalse(path.exists())
            finally:hidden.rename(path)
        self.assertIsNotNone(reader(self.root/'oc.db',self.token))

    def test_readonly_first_after_all_writers_close(self):
        self.writer.close()
        # Reuse the actual mount protocol with no writable connection alive.
        self.test_independent_readonly_bind_mount()

    def test_absent_both_sidecars_and_legacy_writer_close_blocked(self):
        self.writer.close()
        # Every OC handle is gone, including the idle ones the store reuses.
        self.store.factory.close_pooled()
        # Deliberately model an old/unmanaged binary. It cannot acquire the new
        # flag retroactively; its final close removes the files and MUST block.
        import sqlite3
        old = sqlite3.connect(self.root/'oc.db')
        old.execute('SELECT count(*) FROM oc_account_user').fetchone()
        old.close()
        self.assertFalse(Path(str(self.root/'oc.db')+'-wal').exists())
        self.assertFalse(Path(str(self.root/'oc.db')+'-shm').exists())
        with self.assertRaises(SqlStorageError):reader(self.root/'oc.db',self.token)
        self.assertFalse(Path(str(self.root/'oc.db')+'-wal').exists())


if __name__=='__main__':
    if '--mount-child' in sys.argv:mount_child()
    else:unittest.main(verbosity=2)
