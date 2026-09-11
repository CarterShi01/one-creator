#!/usr/bin/env python3
"""Pinned network SSH -> real Git/GPG/owner restore, isolated loopback only."""
import copy
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from ops.recovery import orchestrator as ops, payload, transport
from ops.recovery.process import Commands, RecoveryError, environment
from ops.tests import selftest_recovery as base_tests
from ops.tests.ssh_fixture import GitServer, asyncssh


class RemoteGitTests(unittest.TestCase):
    def setUp(self):
        base_tests.RecoveryTests.setUp(self)
        self.server = GitServer(self.base, self.remote)
        self.addCleanup(self.server.close)
        self.pub = self.settings['publication']
        self.pub.update(transport='ssh', remote=f'ssh://fixture@127.0.0.1:{self.server.port}{self.remote}',
                        ssh={'identity_ref': 'ssh-key', 'known_hosts_ref': 'ssh-pin'})
        self.config['secret_refs'].update({'ssh-key': str(self.server.key), 'ssh-pin': str(self.server.known_hosts)})
        self.settings['timeout'] = 90
        base_tests.write_json(self.config_file, self.config)

    run_job = base_tests.RecoveryTests.run_job
    cli = base_tests.RecoveryTests.cli

    def prepared(self, name='client', timeout=30):
        home = self.base / name
        home.mkdir(mode=0o700)
        commands = Commands(home, timeout)
        pin, _ = ops.ssh_pin(self.config, self.pub)
        ops.prepare_ssh(commands, self.config, self.pub, pin)
        return commands

    def captured(self):
        result = self.run_job()
        self.assertTrue(result['ok'], result)
        return result

    def restore(self, run, **kwargs):
        return ops.execute(self.config, ['oc-owned'], action='restore', run_id=run['run_id'],
                           target=self.base / 'restored', apply=True, approved_window=True, **kwargs)

    def test_01_real_cli_gpg_push_clone_decrypt_restore(self):
        result = self.cli('run', '--config', str(self.config_file), '--job', 'oc-owned',
                          '--apply', '--source-stopped', '--approved-window')
        self.assertEqual(result.returncode, 0, result.stdout)
        run = json.loads(result.stdout)
        pub = run['jobs'][0]['publication']
        self.assertTrue(self.server.authenticated)
        self.assertIn('git-receive-pack', self.server.commands)
        self.assertGreaterEqual(self.server.commands.count('git-upload-pack'), 3)
        shutil.rmtree(self.live)
        for action in ('verify', 'restore'):
            args = [action, '--config', str(self.config_file), '--job', 'oc-owned', '--run-id', run['run_id']]
            if action == 'restore':
                args += ['--target', str(self.base / 'restored'), '--apply', '--approved-window']
            else:
                args += ['--verification-level', 'decrypted-owner-verify']
            result = self.cli(*args)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(result.stderr, '')
            self.assertTrue(json.loads(result.stdout)['jobs'][0]['decrypted_verified'])
        with closing(sqlite3.connect(self.base / 'restored/oc.db')) as db:
            self.assertEqual(db.execute('SELECT title,body_ref FROM project').fetchone(),
                             ('中文项目 fixture', 'vault/note.md'))
        self.assertEqual((self.base / 'restored/vault/note.md').read_text(), '独立灾备正文 fixture')
        self.assertEqual(payload.git(self.commands, self.remote, 'ls-tree', '--name-only', pub['head']), 'payload.gpg')
        self.assertEqual(payload.git(self.commands, self.remote, 'show', '-s', '--format=%an <%ae>|%cn <%ce>', pub['head']),
                         'cartarshi <cartarshi@users.noreply.github.com>|cartarshi <cartarshi@users.noreply.github.com>')
        for receipt in self.state.glob('*.json'):
            text = receipt.read_text()
            for secret in (self.pub['remote'], str(self.server.key), str(self.server.known_hosts), 'PRIVATE KEY',
                           self.server.host_key.export_public_key().decode().split()[1]):
                self.assertNotIn(secret, text)
        self.assertFalse(any(p.name.startswith('.recovery-') for p in self.state.iterdir()))

    def test_02_url_and_option_injection_rejected_before_process(self):
        bad = ['https://user:SECRET@example.com/r', 'ext::sh -c evil', 'git://example.com/r',
               'ssh://u:SECRET@127.0.0.1/r', 'ssh://u@127.0.0.1/r?token=SECRET',
               'ssh://u@127.0.0.1/r#SECRET', 'ssh://u@127.0.0.1/r%27',
               'ssh://-oProxyCommand=evil@host/r', 'ssh://u@-host/r', 'ssh://u@host:0/r',
               'ssh://u@host:65536/r', 'ssh://u@host/../r', 'ssh://u@host//r',
               'ssh://u@host/r;touch', "ssh://u@host/r'", 'ssh://u@host/r\n',
               'u@host:r', 'ssh://u@host/~/r', 'ssh://u@host/r$(id)', 'ssh://u@host/']
        with patch.object(Commands, 'run', side_effect=AssertionError('network attempted')):
            for address in bad:
                with self.subTest(address=address), self.assertRaises(RecoveryError):
                    payload.check_publication({**self.pub, 'remote': address})
        for kind in ('https', 'ext', 'ssh -oProxyCommand=evil'):
            with self.assertRaises(RecoveryError):
                transport.validate({**self.pub, 'transport': kind})
        with self.assertRaises(RecoveryError):
            transport.validate({**self.pub, 'ssh': {**self.pub['ssh'], 'ProxyCommand': 'evil'}})

    def test_03_default_file_never_enables_network(self):
        with self.assertRaises(RecoveryError):
            payload.check_publication({k: v for k, v in self.pub.items() if k not in ('transport', 'ssh')})
        with self.assertRaisesRegex(RecoveryError, 'command-failed'):
            payload.git(self.commands, self.base, 'ls-remote', self.pub['remote'])
        self.assertEqual(self.server.commands, [])

    def test_04_hostkey_mismatch_real_handshake_redacted(self):
        self.server.write_pin(asyncssh.generate_private_key('ssh-ed25519'))
        result = self.run_job()
        self.assertFalse(result['ok'])
        self.assertEqual(result['jobs'][0]['reason'], 'command-failed')
        self.assertEqual(self.server.commands, [])
        self.assertEqual(self.server.authenticated, [])
        self.assertNotIn(self.pub['remote'], json.dumps(result))

    def test_05_missing_wrong_symlink_and_permissions_key(self):
        self.server.key.unlink()
        result = self.run_job()
        self.assertFalse(result['ok'])
        self.assertEqual(result['jobs'][0]['failure_stage'], 'ssh-preflight')
        self.server.key.write_bytes(asyncssh.generate_private_key('ssh-ed25519').export_private_key('openssh'))
        self.server.key.chmod(0o600)
        self.assertFalse(self.run_job()['ok'])  # actual rejected public-key auth
        self.assertEqual(self.server.commands, [])
        for ref in ('ssh-key', 'ssh-pin'):
            path = Path(self.config['secret_refs'][ref])
            path.chmod(0o644)
            with self.assertRaises(RecoveryError):
                ops.private_material(self.config, ref)
            path.chmod(0o600)
            alias = self.base / ('alias-' + ref)
            alias.symlink_to(path)
            self.config['secret_refs'][ref] = str(alias)
            with self.assertRaises((RecoveryError, OSError, ValueError)):
                ops.private_material(self.config, ref)
            alias.unlink()
            os.link(path, alias)
            with self.assertRaises(RecoveryError):
                ops.private_material(self.config, ref)
            alias.unlink()
            self.config['secret_refs'][ref] = str(path)

    def test_06_ambient_environment_config_and_helper_injection_ignored(self):
        fake = self.base / '.ssh'
        fake.mkdir(mode=0o700)
        (fake / 'config').write_text('Host *\n ProxyCommand /bin/false\n IdentityFile /never/read\n')
        (self.base / '.gitconfig').write_text('[core]\n sshCommand = /bin/false\n')
        poison = {name: '/bin/false' for name in ('GIT_SSH', 'GIT_SSH_COMMAND', 'SSH_AUTH_SOCK',
                  'GIT_CONFIG_SYSTEM', 'LD_PRELOAD', 'PYTHONPATH', 'HTTPS_PROXY', 'GIT_PROXY_COMMAND')}
        poison.update(GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='url.ext::evil.insteadOf', GIT_CONFIG_VALUE_0='ssh://')
        with patch.dict(os.environ, poison):
            commands = self.prepared()
            self.assertEqual(payload.git(commands, self.base, 'ls-remote', self.pub['remote'], network='ssh'), '')
        with self.assertRaises(RecoveryError):
            payload.git(commands, self.base, 'ls-remote', str(self.remote), network='ssh')
        with self.assertRaises(RecoveryError):
            payload.git(commands, self.base, 'ls-remote', 'ext::/bin/true', network='ssh')
        self.assertEqual(self.server.commands, ['git-upload-pack'])

    def test_07_ssh_trampoline_rejects_untrusted_argv(self):
        commands = self.prepared()
        address = transport.ssh_address(self.pub['remote'])
        valid = ['-p', str(address['port']), 'fixture@127.0.0.1', f"git-upload-pack '{self.remote}'"]
        for argv in (['-o', 'ProxyCommand=evil', *valid], [*valid[:-1], 'sh -c evil'],
                     [*valid[:-1], f"git-upload-pack '{self.remote};evil'"],
                     ['-p', str(address['port']), 'other@127.0.0.1', valid[-1]]):
            with self.assertRaisesRegex(RecoveryError, 'command-failed'):
                commands.run([str(commands.ssh_client), *argv])
        self.assertEqual(self.server.commands, [])

    def test_08_remote_disconnect_and_deadline_kill_ssh_group(self):
        self.server.hang = True
        commands = self.prepared(timeout=1.5)
        before = time.monotonic()
        launched = []
        popen = subprocess.Popen
        def track(*args, **kwargs):
            child = popen(*args, **kwargs)
            launched.append(child)
            return child
        with patch('ops.recovery.process.subprocess.Popen', side_effect=track):
            with self.assertRaisesRegex(RecoveryError, '^timeout$'):
                payload.git(commands, self.base, 'ls-remote', self.pub['remote'], network='ssh')
        self.assertLess(time.monotonic() - before, 6)
        for child in launched:
            self.assertFalse(Path('/proc', str(child.pid)).exists())
            with self.assertRaises(ChildProcessError):
                os.waitpid(-child.pid, os.WNOHANG)
        # An unused port on the same isolated host exercises real connect failure.
        import socket
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        bad = self.pub['remote'].replace(':' + str(self.server.port), ':' + str(port))
        self.pub['remote'] = bad
        self.server.known_hosts.write_bytes(f'[127.0.0.1]:{port} '.encode() + self.server.host_key.export_public_key())
        with self.assertRaises(RecoveryError):
            payload.git(self.prepared('disconnect'), self.base, 'ls-remote', bad, network='ssh')

    def test_09_receipt_identity_drift_and_explicit_restore_approval(self):
        run = self.captured()
        original = copy.deepcopy(self.config)
        # Change the identity locator, not key bytes, then approve exact challenge.
        relocated = self.base / 'relocated-key'
        shutil.copyfile(self.server.key, relocated)
        relocated.chmod(0o600)
        self.config['secret_refs']['ssh-key'] = str(relocated)
        failed = self.restore(run)
        self.assertEqual(failed['jobs'][0]['reason'], 'compatibility-approval-required')
        challenge = failed['jobs'][0]['required_compatibility_approval_sha256']
        self.assertFalse(self.restore(run, approve_compatibility='a' * 64)['ok'])
        self.assertTrue(self.restore(run, approve_compatibility=challenge)['ok'])
        self.config = original
        for change in ('repo', 'transport', 'pin-locator', 'pin-content'):
            cfg = copy.deepcopy(original)
            if change == 'repo':
                cfg['jobs']['oc-owned']['publication']['remote'] += '-changed'
            elif change == 'transport':
                cfg['jobs']['oc-owned']['publication'].update(transport='file', remote=str(self.remote))
                cfg['jobs']['oc-owned']['publication'].pop('ssh')
            elif change == 'pin-locator':
                moved = self.base / 'pin-relocated'
                shutil.copyfile(self.server.known_hosts, moved); moved.chmod(0o600)
                cfg['secret_refs']['ssh-pin'] = str(moved)
            else:
                self.server.write_pin(asyncssh.generate_private_key('ssh-ed25519'))
            result = ops.execute(cfg, ['oc-owned'], action='verify', run_id=run['run_id'])
            self.assertEqual(result['jobs'][0]['reason'], 'compatibility-approval-required', change)

    def test_10_real_clone_checks_payload_bytes_not_only_ref(self):
        run = self.captured()
        run['jobs'][0]['publication']['sha256'] = '0' * 64
        ops.save(self.state, run)
        result = ops.execute(self.config, ['oc-owned'], action='verify', run_id=run['run_id'])
        self.assertFalse(result['ok'])
        self.assertEqual(result['jobs'][0]['reason'], 'remote-payload-digest-mismatch')
        self.assertFalse(result['jobs'][0]['verified'])
        self.assertGreaterEqual(self.server.commands.count('git-upload-pack'), 4)

    def test_11_atomic_new_ref_rejects_racing_fast_forward(self):
        commands = self.prepared()
        work = self.base / 'writer'
        work.mkdir(mode=0o700)
        payload.git(commands, work, 'init', '-q', '--template=')
        for message in ('ancestor', 'descendant'):
            payload.git(commands, work, '-c', 'user.name=cartarshi', '-c',
                        'user.email=cartarshi@users.noreply.github.com', 'commit', '-q', '--allow-empty', '-m', message)
        ancestor = payload.git(commands, work, 'rev-parse', 'HEAD^')
        ref = 'refs/heads/recovery/' + 'b' * 32 + '/oc-owned'
        self.assertEqual(payload.git(commands, work, 'ls-remote', self.pub['remote'], ref, network='ssh'), '')
        # Writer A creates after B observed missing; B is a valid fast-forward.
        payload.git(commands, work, 'push', '-q', '--force-with-lease=' + ref + ':',
                    self.pub['remote'], ancestor + ':' + ref, network='ssh')
        with self.assertRaises(RecoveryError):
            payload.git(commands, work, 'push', '-q', '--force-with-lease=' + ref + ':',
                        self.pub['remote'], 'HEAD:' + ref, network='ssh')
        self.assertEqual(payload.git(commands, work, 'ls-remote', self.pub['remote'], ref, network='ssh').split()[0], ancestor)
        with self.assertRaisesRegex(RecoveryError, 'remote-ref-already-exists'):
            payload.create_ref(commands, work, self.pub['remote'], ref, network='ssh')
        # Actual two concurrent create_ref callers, both see absent before either
        # push. Only scheduling is controlled; transport/auth/Git CAS are real.
        race_ref = 'refs/heads/recovery/' + 'c' * 32 + '/oc-owned'
        other = self.prepared('second-writer')
        barrier = threading.Barrier(2)
        git = payload.git
        def synchronized(*args, **kwargs):
            result = git(*args, **kwargs)
            if len(args) > 2 and args[2] == 'ls-remote':
                self.assertEqual(result, '')
                barrier.wait(timeout=10)
            return result
        def writer(client):
            try:
                payload.create_ref(client, work, self.pub['remote'], race_ref, network='ssh')
                return 'created'
            except RecoveryError:
                return 'rejected'
        with patch.object(payload, 'git', side_effect=synchronized), ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(writer, (commands, other))), ['created', 'rejected'])
        self.assertEqual(git(commands, work, 'ls-remote', self.pub['remote'], race_ref, network='ssh').split()[0],
                         git(commands, work, 'rev-parse', 'HEAD'))

    def test_12_cold_plan_no_keys_read_and_missing_refs_not_ready(self):
        with patch.object(ops, 'private_material', side_effect=AssertionError('read key')):
            self.assertTrue(ops.plan(ops.load_config(self.config_file), ['oc-owned'])['ok'])
        del self.config['secret_refs']['ssh-key']
        self.assertFalse(ops.plan(self.config, ['oc-owned'])['ok'])

    def test_13_invalid_pin_and_staging_paths_fail_closed(self):
        for pin in (b'* ssh-ed25519 AAAA', b'@cert-authority * ssh-ed25519 AAAA',
                    b'127.0.0.1 ssh-ed25519 AAAA', b'Include secret', b'\xff'):
            with self.assertRaises(RecoveryError):
                transport.pin_digest(pin, transport.ssh_address(self.pub['remote']))
        path = self.base / 'unsafe space'
        path.mkdir(mode=0o700)
        pin, _ = ops.ssh_pin(self.config, self.pub)
        with self.assertRaises(RecoveryError):
            ops.prepare_ssh(Commands(path, 10), self.config, self.pub, pin)


if __name__ == '__main__':
    unittest.main(verbosity=2)