#!/usr/bin/env python3
"""O1 isolated fixtures: no live env/DB/home/network/deploy or source Git commits."""
from contextlib import contextmanager, closing
import copy
import errno
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from ops.recovery import orchestrator as ops, payload
from ops.recovery.process import Commands, RecoveryError, environment
from ops.deploy import reconcile_host_cron as cron
from storage.recovery_locks import maintenance_locks


def write_json(path, value):
    path.write_text(json.dumps(value))
    path.chmod(0o600)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='oc-o1-', dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.state = self.base / 'state'
        self.state.mkdir(mode=0o700)
        self.live = self.base / 'live'
        self.live.mkdir(mode=0o700)
        (self.live / 'vault').mkdir(mode=0o700)
        (self.live / 'vault/note.md').write_text('独立灾备正文 fixture')
        with closing(sqlite3.connect(self.live / 'oc.db')) as c:
            c.execute('CREATE TABLE project(id TEXT PRIMARY KEY, title TEXT, body_ref TEXT)')
            c.execute("INSERT INTO project VALUES ('project-1', '中文项目 fixture', 'vault/note.md')")
            c.commit()
        self.sources = self.base / 'sources.json'
        self.document = {'schema': 'oc.owned-backup-sources/1', 'code_version': 'fixture-o1',
                         'resources': [
                             {'id': 'db', 'kind': 'sqlite', 'path': 'oc.db', 'datasets': ['sql.project'],
                              'format_version': 'fixture-1', 'sensitivity': 'restricted', 'exclusions': []},
                             {'id': 'vault', 'kind': 'tree', 'path': 'vault', 'datasets': ['files.notebook'],
                              'format_version': 'fixture-1', 'sensitivity': 'restricted',
                              'exclusions': [{'path': '.oc-storage/write.lock', 'reason': 'cooperative lock'}]}],
                         'uncovered': []}
        write_json(self.sources, self.document)
        self.key = self.base / 'key'
        self.key.write_text('fictional-fixture-only-not-a-real-secret\n')
        self.key.chmod(0o600)
        self.remote = self.base / 'remote.git'
        self.commands = Commands(self.base, 120)
        self.commands.run(['git', 'init', '--bare', '-q', '--template=', str(self.remote)])
        self.remote.chmod(0o700)
        self.settings = {'root': str(self.live), 'sources': str(self.sources), 'timeout': 45,
                         'publication': {'remote': str(self.remote), 'key_ref': 'fixture-key',
                                         'lfs': False, 'max_bytes': 10_000_000}}
        self.config = {'schema': 'oc.ops-recovery-config/1', 'state_root': str(self.state),
                       'jobs': {'oc-owned': self.settings},
                       'secret_refs': {'fixture-key': str(self.key)}}
        self.config_file = self.base / 'config.json'
        write_json(self.config_file, self.config)

    def run_job(self, **kwargs):
        return ops.execute(self.config, ['oc-owned'], apply=True, source_stopped=True,
                           approved_window=True, **kwargs)

    def cli(self, *args):
        return subprocess.run([sys.executable, '-B', str(ROOT / 'ops/recovery/cli.py'),
                               *args], capture_output=True, text=True, env=environment(self.base))

    def test_01_plan_cold_and_required_missing(self):
        shape = sorted(str(p) for p in self.base.rglob('*'))
        with patch.object(Commands, 'run', side_effect=AssertionError('plan executed')):
            report = ops.plan({'jobs': {}})
        self.assertFalse(report['ok'])
        self.assertTrue(any(r['status'] == 'manual' for r in report['jobs']))
        self.assertEqual(shape, sorted(str(p) for p in self.base.rglob('*')))

    def test_02_selection_disabled_untrusted(self):
        env = {'units': [{'id': 'oc-app', 'recovery': {'recipe': 'storage/storage-ops/recovery.json',
                                                     'enabled': False, 'required': True}}]}
        result = ops.plan(self.config, ['oc-owned'], environment=env)
        self.assertEqual(result['jobs'][0]['status'], 'skipped')
        self.assertFalse(result['ok'])
        env['units'][0]['recovery']['recipe'] = '/tmp/evil.json'
        with self.assertRaises(RecoveryError):
            ops.plan(self.config, environment=env)
        with self.assertRaises(RecoveryError):
            ops.plan(self.config, ['unknown'])

    def test_03_approval_gates(self):
        for flags in ({}, {'apply': True}, {'apply': True, 'approved_window': True}):
            with self.assertRaises(RecoveryError):
                ops.execute(self.config, ['oc-owned'], **flags)
        self.assertEqual(list(self.state.iterdir()), [])

    def test_04_real_encrypted_git_restore_business_fields(self):
        run = self.run_job()
        self.assertTrue(run['ok'], run)
        row = run['jobs'][0]
        self.assertEqual(row['verification_level'], 'remote-payload')
        self.assertTrue(row['exported'] and row['published'] and row['verified'])
        restore = ops.execute(self.config, ['oc-owned'], action='restore', run_id=run['run_id'],
                              target=self.base / 'restored', apply=True, approved_window=True)
        self.assertTrue(restore['ok'], restore)
        with closing(sqlite3.connect(self.base / 'restored/oc.db')) as c:
            record = c.execute('SELECT title, body_ref FROM project WHERE id=?', ('project-1',)).fetchone()
        self.assertEqual(record, ('中文项目 fixture', 'vault/note.md'))
        self.assertEqual((self.base / 'restored' / record[1]).read_text(), '独立灾备正文 fixture')
        self.assertEqual(restore['jobs'][0]['verification_level'], 'isolated-owner-restore')
        self.assertEqual(ops.status(self.config, run['run_id'])['action'], 'run')
        for receipt in self.state.glob('*.json'):
            self.assertEqual(receipt.stat().st_mode & 0o777, 0o600)
            self.assertNotIn('fictional-fixture', receipt.read_text())
            self.assertNotIn(str(self.remote), receipt.read_text())
        pub = row['publication']
        files = payload.git(self.commands, self.remote, 'ls-tree', '--name-only', pub['head'])
        self.assertEqual(files, 'payload.gpg')
        author = payload.git(self.commands, self.remote, 'show', '-s', '--format=%an', pub['head'])
        self.assertEqual(author, 'cartarshi')
        email = payload.git(self.commands, self.remote, 'show', '-s', '--format=%ae', pub['head'])
        self.assertEqual(email, 'cartarshi@users.noreply.github.com')
        self.assertFalse(any(p.name.startswith('.recovery-') for p in self.state.iterdir()))

    def test_05_wrong_key_failed_not_remote_restore_success(self):
        run = self.run_job()
        self.assertTrue(run['ok'], run)
        self.key.write_text('wrong-fixture-key\n')
        result = ops.execute(self.config, ['oc-owned'], action='restore', run_id=run['run_id'],
                             target=self.base / 'restore', apply=True, approved_window=True)
        self.assertFalse(result['ok'])
        self.assertEqual(result['jobs'][0]['failure_stage'], 'decrypt')
        self.assertFalse((self.base / 'restore').exists())

    def test_06_remote_object_missing(self):
        run = self.run_job()
        self.assertTrue(run['ok'], run)
        head = run['jobs'][0]['publication']['head']
        blob = payload.git(self.commands, self.remote, 'rev-parse', head + ':payload.gpg')
        (self.remote / 'objects' / blob[:2] / blob[2:]).unlink()
        result = ops.execute(self.config, ['oc-owned'], action='verify', run_id=run['run_id'])
        self.assertFalse(result['ok'])
        self.assertEqual(result['jobs'][0]['failure_stage'], 'remote-retrieval')

    def test_07_restore_existing_target_rejected(self):
        for target in (self.base / 'empty', self.base / 'nonempty'):
            target.mkdir()
            if target.name == 'nonempty':
                (target / 'keep').write_text('keep')
            with self.assertRaises(RecoveryError):
                ops.execute(self.config, ['oc-owned'], action='restore', run_id='a' * 32,
                            target=target, apply=True, approved_window=True)
        self.assertEqual((self.base / 'nonempty/keep').read_text(), 'keep')

    def test_08_fakeowner_success_without_artifact(self):
        with patch.object(ops, 'owner', return_value={'manifest_sha256': 'a' * 64}):
            result = self.run_job()
        self.assertFalse(result['ok'])
        self.assertEqual(result['jobs'][0]['reason'], 'missing-owner-artifact')
        self.assertFalse(result['jobs'][0]['exported'])

    def test_09_fakeowner_nonzero_and_stderr_redacted(self):
        with patch.object(ops, 'owner', side_effect=ValueError('credential=DO-NOT-LEAK')):
            result = self.run_job()
        self.assertNotIn('DO-NOT-LEAK', json.dumps(result))
        with self.assertRaisesRegex(RecoveryError, '^command-failed$'):
            self.commands.run([sys.executable, '-c', 'import sys; print("credential=DO-NOT-LEAK", file=sys.stderr); sys.exit(1)'])
        self.assertIn('manual-resume-required', result['writers'])

    def test_10_timeout_kills_and_reaps_child(self):
        script = ('import subprocess,sys,time; p=subprocess.Popen([sys.executable,"-c",'
                  '"import time; time.sleep(90)"]); print(p.pid,flush=True); time.sleep(90)')
        pidfile = self.base / 'pid'
        with pidfile.open('wb') as stream:
            with self.assertRaisesRegex(RecoveryError, '^timeout$'):
                Commands(self.base, 1).run([sys.executable, '-c', script], output=stream)
        pid = int(pidfile.read_text())
        self.assertFalse(Path('/proc', str(pid)).exists())

    def test_11_success_wrapper_cannot_leave_child(self):
        raw = self.commands.run([sys.executable, '-c',
                                'import subprocess,sys; p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(90)"],stdout=subprocess.DEVNULL); print(p.pid)'])
        self.assertFalse(Path('/proc', raw.decode().strip()).exists())

    def test_12_cross_process_migration_lock(self):
        lock = str(self.live / 'oc.db') + '.migration.lock'
        script = ('import sys; sys.path.insert(0,sys.argv[1]); '
                  'from storage.recovery_locks import maintenance_locks; '
                  'ctx=maintenance_locks([sys.argv[2]],timeout=.1); ctx.__enter__()')
        with maintenance_locks([lock]):
            result = subprocess.run([sys.executable, '-B', '-c', script, str(ROOT), lock],
                                    capture_output=True, env=environment(self.base))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'TimeoutError', result.stderr)

    def test_13_quota_failure_retains_export(self):
        self.settings['publication']['max_bytes'] = 1
        result = self.run_job()
        self.assertFalse(result['ok'])
        self.assertTrue(result['jobs'][0]['exported'])
        self.assertFalse(result['jobs'][0]['published'])
        self.assertEqual(result['jobs'][0]['reason'], 'quota-exceeded')
        self.assertTrue((self.state / result['run_id'] / 'oc-owned/manifest.json').exists())

    def test_14_encryption_failure_no_publish(self):
        with patch.object(payload, 'crypt', side_effect=RecoveryError('command-failed')):
            result = self.run_job()
        self.assertFalse(result['jobs'][0]['published'])
        self.assertEqual(payload.git(self.commands, self.remote, 'for-each-ref'), '')

    def test_15_missing_tool(self):
        with patch.object(payload.shutil, 'which', return_value=None):
            result = self.run_job()
        self.assertEqual(result['jobs'][0]['reason'], 'gpg-not-configured')

    def test_16_partial_and_independent_job_continues(self):
        notebook_sources = self.base / 'notebook.json'
        doc = copy.deepcopy(self.document)
        doc['resources'] = [doc['resources'][1]]
        write_json(notebook_sources, doc)
        notebook = copy.deepcopy(self.settings)
        notebook['sources'] = str(notebook_sources)
        self.config['jobs']['notebook-dr'] = notebook
        self.settings['publication']['max_bytes'] = 1
        result = ops.execute(self.config, apply=True, source_stopped=True, approved_window=True)
        self.assertFalse(result['ok'])
        jobs = {r['job_id']: r for r in result['jobs'] if r['job_id']}
        self.assertEqual(jobs['notebook-dr']['status'], 'verified', result)
        self.assertEqual(jobs['oc-owned']['status'], 'failed')

    def test_17_receipt_cannot_inject_command(self):
        run = self.run_job()
        self.assertTrue(run['ok'], run)
        run['jobs'][0]['command'] = ['touch', str(self.base / 'evil')]
        run['jobs'][0]['publication']['head'] = '--exec=evil'
        ops.save(self.state, run)
        result = ops.execute(self.config, ['oc-owned'], action='verify', run_id=run['run_id'])
        self.assertFalse(result['ok'])
        self.assertFalse((self.base / 'evil').exists())

    def test_18_lfs_explicitly_unsupported(self):
        self.settings['publication']['lfs'] = True
        result = self.run_job()
        self.assertFalse(result['ok'])
        self.assertEqual(result['jobs'][0]['status'], 'unsupported')

    def test_19_no_publication_partial(self):
        self.settings.pop('publication')
        result = self.run_job()
        self.assertFalse(result['ok'])
        self.assertTrue(result['jobs'][0]['exported'])
        self.assertEqual(result['jobs'][0]['status'], 'partial')

    def test_20_private_paths_and_cli_no_leak(self):
        self.config_file.chmod(0o644)
        result = self.cli('run', '--config', str(self.config_file))
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(str(self.base), result.stdout + result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(self.cli('--help').returncode, 0)

    def test_21_cron_unconfigured_dedupe_and_overlap(self):
        env = self.base / 'fixture.env'
        env.write_text('OC_STORAGE_ROOT=/fixture/storage\nOC_NOTEBOOK_DIR=/fixture/vault\n')
        self.assertEqual(cron.recovery_verify_line(), '')
        old = '0 4 * * * python /old/ops/recovery/cli.py run\n7 * * * * /unrelated\n'
        text = cron.reconcile_text(old, env)
        self.assertNotIn('ops/recovery/cli.py', text)
        self.assertIn('/unrelated', text)
        recovery = '15 4 * * * /fixture/ops/recovery/cli.py verify'
        text = cron.reconcile_text(old, env, recovery=recovery)
        self.assertEqual(text.count('ops/recovery/cli.py'), 1)
        self.assertEqual(text, cron.reconcile_text(text, env, recovery=recovery))
        with self.assertRaises(ValueError):
            cron.reconcile_text('0 * * * * backup_oc_owned.py backup', env, recovery=recovery)

    def test_22_scheduled_verify_requires_published_evidence(self):
        run = self.run_job()
        self.assertTrue(run['ok'], run)
        line = cron.recovery_verify_line(self.config_file, run['run_id'], 'oc-owned')
        self.assertIn('verify', line)
        self.assertNotIn('--apply', line)
        self.assertNotIn('--source-stopped', line)

    def test_23_atomic_receipt_failure_is_not_green(self):
        with patch.object(ops, 'atomic_replace_at', side_effect=OSError(errno.ENOSPC, 'secret')):
            with self.assertRaises(OSError):
                self.run_job()
        self.assertEqual(list(self.state.iterdir()), [])

    def test_24_real_backup_blocks_schema_migration_lock(self):
        # The actual schema lock and recovery source lock address the same inode.
        from types import SimpleNamespace
        from storage.migrations import _migration_lock
        factory = SimpleNamespace(path=self.live / 'oc.db',
                                  policy=SimpleNamespace(busy_timeout_ms=100))
        self.settings['timeout'] = .2
        write_json(self.config_file, self.config)
        with _migration_lock(factory):
            result = self.cli('run', '--config', str(self.config_file), '--job', 'oc-owned',
                              '--apply', '--source-stopped', '--approved-window')
        report = json.loads(result.stdout)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(report['jobs'][0]['failure_stage'], 'lock')
        self.assertFalse(report['jobs'][0]['exported'])

    def test_25_backup_obeys_filestore_context_migration_lock(self):
        from storage.files import FileStore
        self.settings['timeout'] = .2
        write_json(self.config_file, self.config)
        with FileStore(self.live / 'vault').locked():
            result = self.cli('run', '--config', str(self.config_file), '--job', 'oc-owned',
                              '--apply', '--source-stopped', '--approved-window')
        self.assertEqual(json.loads(result.stdout)['jobs'][0]['failure_stage'], 'lock')

    def test_26_owner_import_decorator_obeys_same_lock(self):
        # Verify decorator wiring without initializing a real owner DB.
        script = ('import sys; sys.path.insert(0,sys.argv[1]); from types import SimpleNamespace; '
                  'from pathlib import Path; from oc_app.bootstrap.owner_import import apply; '
                  'apply(None,factory=SimpleNamespace(path=Path(sys.argv[2]),'
                  'policy=SimpleNamespace(busy_timeout_ms=50)),approved_plan_digest="invalid")')
        with maintenance_locks([str(self.live / 'oc.db') + '.migration.lock']):
            result = subprocess.run([sys.executable, '-B', '-c', script, str(ROOT),
                                     str(self.live / 'oc.db')], capture_output=True,
                                    env=environment(self.base))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'StorageBusy', result.stderr)

    def test_27_interrupted_records_paused_no_auto_resume(self):
        with patch.object(ops, 'owner', side_effect=RecoveryError('interrupted')):
            result = self.run_job()
        self.assertEqual(result['status'], 'interrupted')
        saved = ops.status(self.config, result['run_id'])
        self.assertFalse(saved['ok'])
        self.assertIn('manual-resume-required', saved['writers'])

    def test_28_missing_key_reference_and_required_job_non_success(self):
        self.config['secret_refs'] = {}
        result = self.run_job()
        self.assertFalse(result['ok'])
        self.assertEqual(result['jobs'][0]['status'], 'not-configured')
        self.assertFalse(result['jobs'][0]['exported'])

    def test_29_cli_run_status_verify_restore(self):
        run = self.cli('run', '--config', str(self.config_file), '--job', 'oc-owned',
                       '--apply', '--source-stopped', '--approved-window')
        self.assertEqual(run.returncode, 0, run.stdout)
        run_id = json.loads(run.stdout)['run_id']
        for action in ('status', 'verify', 'restore'):
            arguments = [action, '--config', str(self.config_file), '--job', 'oc-owned', '--run-id', run_id]
            if action == 'restore':
                arguments += ['--target', str(self.base / 'cli-restored'), '--apply', '--approved-window']
            result = self.cli(*arguments)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(result.stderr, '')
        self.assertEqual((self.base / 'cli-restored/vault/note.md').read_text(), '独立灾备正文 fixture')

    def test_30_remote_network_and_symlink_rejected(self):
        for remote in ('https://invalid.example/secret.git', 'ext::evil'):
            with self.assertRaises(RecoveryError):
                payload.check_publication({**self.settings['publication'], 'remote': remote})
        alias = self.base / 'alias'
        alias.symlink_to(self.remote)
        with self.assertRaises(RecoveryError):
            payload.check_publication({**self.settings['publication'], 'remote': str(alias)})

    def test_31_publish_quota_failure_from_remote(self):
        original = payload.git
        def fail_push(commands, root, *args, **kwargs):
            if args and args[0] == 'push':
                raise RecoveryError('command-failed')
            return original(commands, root, *args, **kwargs)
        with patch.object(payload, 'git', side_effect=fail_push):
            result = self.run_job()
        self.assertTrue(result['jobs'][0]['exported'])
        self.assertFalse(result['jobs'][0]['published'])
        self.assertFalse(result['ok'])

    def test_32_local_success_cannot_cover_required_missing(self):
        self.config['jobs'] = {}
        result = ops.execute(self.config, apply=True, source_stopped=True, approved_window=True)
        self.assertFalse(result['ok'])
        self.assertEqual(next(r for r in result['jobs'] if r['job_id'] == 'oc-owned')['status'], 'not-configured')

    def test_33_uncovered_never_full_success(self):
        self.document['uncovered'] = [{'dataset': 'files.external', 'reason': 'not-selected'}]
        write_json(self.sources, self.document)
        result = self.run_job()
        self.assertFalse(result['ok'])
        self.assertEqual(result['jobs'][0]['status'], 'partial')
        self.assertTrue(result['jobs'][0]['published'])

    def test_34_no_ambient_secrets_or_shell(self):
        env = environment(self.base)
        self.assertNotIn('SSH_AUTH_SOCK', env)
        self.assertNotIn('GITHUB_TOKEN', env)
        self.assertEqual(env['GIT_ALLOW_PROTOCOL'], 'file')
        with self.assertRaises(RecoveryError):
            self.commands.run('touch /tmp/not-an-argv')

    def test_35_plan_never_loads_sources(self):
        with patch.object(ops, 'load_sources', side_effect=AssertionError('data access')):
            self.assertTrue(ops.plan(self.config, ['oc-owned'])['ok'])

    def test_36_fakeowner_timeout_receipt_and_orphan(self):
        self.settings['timeout'] = 1
        pidfile = self.base / 'timeout-pid'
        def slow_owner(commands, *args, **kwargs):
            with pidfile.open('wb') as stream:
                return commands.run([sys.executable, '-c',
                                     'import subprocess,sys,time; p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(90)"]); print(p.pid,flush=True); time.sleep(90)'], output=stream)
        with patch.object(ops, 'owner', side_effect=slow_owner):
            result = self.run_job()
        self.assertEqual(result['jobs'][0]['reason'], 'timeout')
        self.assertEqual(result['jobs'][0]['failure_stage'], 'export')
        self.assertFalse(result['ok'])
        self.assertFalse(Path('/proc', pidfile.read_text().strip()).exists())

    def test_37_later_independent_owner_runs_after_failure(self):
        doc = copy.deepcopy(self.document)
        doc['resources'] = [doc['resources'][1]]
        notebook_sources = self.base / 'notebook-sources.json'
        write_json(notebook_sources, doc)
        notebook = copy.deepcopy(self.settings)
        notebook['sources'] = str(notebook_sources)
        notebook['publication']['max_bytes'] = 1
        self.config['jobs']['notebook-dr'] = notebook
        result = ops.execute(self.config, apply=True, source_stopped=True, approved_window=True)
        jobs = [r for r in result['jobs'] if r['job_id']]
        self.assertEqual([(r['job_id'], r['status']) for r in jobs],
                         [('kanboard-owned', 'not-configured'),
                          ('notebook-dr', 'failed'), ('oc-owned', 'verified'),
                          ('openviking-content', 'not-configured')])
        self.assertFalse(result['ok'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
