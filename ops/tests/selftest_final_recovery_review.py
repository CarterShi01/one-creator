"""P5 real GPG/local-bare adversarial receipts; no new security assertions mocked."""
import copy
import json
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from ops.tests import selftest_recovery as base_tests
write_json = base_tests.write_json
from ops.recovery import orchestrator as ops, payload


class FinalRecoveryTests(unittest.TestCase):
    setUp = base_tests.RecoveryTests.setUp
    run_job = base_tests.RecoveryTests.run_job
    cli = base_tests.RecoveryTests.cli

    def captured(self):
        run = self.run_job()
        self.assertTrue(run['ok'], run)
        return run

    def restore(self, run, **kwargs):
        return ops.execute(self.config, ['oc-owned'], action='restore', run_id=run['run_id'],
                           target=self.base / 'restored', apply=True, approved_window=True, **kwargs)

    def test_disaster_missing_live_sources_and_decrypted_verify(self):
        run = self.captured()
        shutil.rmtree(self.live)
        verified = ops.execute(self.config, ['oc-owned'], action='verify', run_id=run['run_id'],
                               verification_level='decrypted-owner-verify')
        self.assertTrue(verified['ok'], verified)
        self.assertEqual(verified['jobs'][0]['verification_level'], 'decrypted-owner-verify')
        self.assertTrue(verified['jobs'][0]['decrypted_verified'])
        self.assertFalse(verified['jobs'][0]['restored'])
        restored = self.restore(run)
        self.assertTrue(restored['ok'], restored)
        self.assertEqual((self.base / 'restored/vault/note.md').read_text(), '独立灾备正文 fixture')

    def test_sources_content_drift_same_path_and_owner_version_rejected(self):
        run = self.captured()
        original = self.sources.read_bytes()
        for key in ('code_version', 'resource'):
            doc = copy.deepcopy(self.document)
            if key == 'resource': doc['resources'][1]['path'] = 'another-vault'
            else: doc['code_version'] = 'other-owner-version'
            write_json(self.sources, doc)
            failed = self.restore(run)
            self.assertFalse(failed['ok'])
            self.assertEqual(failed['jobs'][0]['failure_stage'], 'identity')
            self.assertEqual(failed['jobs'][0]['reason'], 'owner-selection-identity-mismatch')
            self.assertFalse((self.base / 'restored').exists())
        self.sources.write_bytes(original)
        self.assertTrue(self.restore(run)['ok'])

    def test_config_remote_and_key_locator_drift_require_exact_cli_approval(self):
        run = self.captured()
        original = copy.deepcopy(self.config)
        self.settings['root'] = str(self.base / 'lost-renamed-source')
        failed = self.restore(run)
        self.assertFalse(failed['ok'])
        challenge = failed['jobs'][0]['required_compatibility_approval_sha256']
        self.assertFalse(self.restore(run, approve_compatibility='a' * 64)['ok'])
        # Changing config again invalidates an earlier approval.
        self.settings['root'] = str(self.base / 'different-source')
        self.assertFalse(self.restore(run, approve_compatibility=challenge)['ok'])
        self.settings['root'] = str(self.base / 'lost-renamed-source')
        write_json(self.config_file, self.config)
        result = self.cli('restore', '--config', str(self.config_file), '--job', 'oc-owned',
                          '--run-id', run['run_id'], '--target', str(self.base / 'restored'),
                          '--apply', '--approved-window', '--approve-compatibility', challenge)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(json.loads(result.stdout)['jobs'][0]['compatibility_approval_sha256'], challenge)
        self.config = original
        for category in ('remote', 'key'):
            config = copy.deepcopy(original)
            if category == 'remote': config['jobs']['oc-owned']['publication']['remote'] = str(self.base / 'other.git')
            else: config['secret_refs']['fixture-key'] = str(self.base / 'other-key')
            failed = ops.execute(config, ['oc-owned'], action='verify', run_id=run['run_id'])
            self.assertFalse(failed['ok'])
            self.assertEqual(failed['jobs'][0]['failure_stage'], 'identity')

    def test_job_unit_recipe_entry_and_keyref_binding(self):
        run = self.captured()
        for field, value in (('job_id', 'notebook-dr'), ('unit', 'other-unit'),
                             ('recipe_sha256', 'a'*64), ('owner_entry_sha256', 'a'*64)):
            altered = copy.deepcopy(run)
            altered['jobs'][0][field] = value
            ops.save(self.state, altered)
            failed = self.restore(run)
            self.assertFalse(failed['ok'], field)
            self.assertEqual(failed['jobs'][0]['failure_stage'], 'identity')
        ops.save(self.state, run)
        self.settings['publication']['key_ref'] = 'other-key'
        self.config['secret_refs']['other-key'] = str(self.key)
        failed = self.restore(run)
        self.assertFalse(failed['ok'])
        self.assertEqual(failed['jobs'][0]['failure_stage'], 'identity')

    def test_current_entry_digest_requires_compatibility_without_receipt_commands(self):
        run = self.captured()
        # A real copied/changed trusted entry file, not a mocked digest/assertion.
        entry = self.base / 'owner.py'
        entry.write_bytes(ops.OWNER_CLI.read_bytes() + b'\n# new reviewed entry version\n')
        old = copy.deepcopy(run)
        current = dict(old['jobs'][0]['identity'], owner_entry_sha256=payload.digest(entry))
        with self.assertRaisesRegex(ops.RecoveryError, 'compatibility-approval-required') as caught:
            ops.previous_job(old, 'oc-owned', current)
        challenge = caught.exception.approval_sha256
        self.assertEqual(ops.previous_job(old, 'oc-owned', current, approval=challenge)['job_id'], 'oc-owned')
        old['jobs'][0]['command'] = ['touch', str(self.base / 'must-not-run')]
        ops.previous_job(old, 'oc-owned', current, approval=challenge)
        self.assertFalse((self.base / 'must-not-run').exists())

    def test_real_remote_ciphertext_tamper_and_failed_previous_state(self):
        run = self.captured()
        altered = copy.deepcopy(run)
        altered['jobs'][0]['publication']['sha256'] = '0' * 64
        ops.save(self.state, altered)
        failed = self.restore(run)
        self.assertFalse(failed['ok'])
        self.assertEqual(failed['jobs'][0]['reason'], 'remote-payload-digest-mismatch')
        self.assertFalse(failed['jobs'][0]['verified'])
        for status in ('running', 'failed'):
            altered = copy.deepcopy(run); altered['status'] = status
            ops.save(self.state, altered)
            failed = self.restore(run)
            self.assertEqual(failed['jobs'][0]['failure_stage'], 'identity')
        altered = copy.deepcopy(run); altered['jobs'][0]['status'] = 'failed'
        ops.save(self.state, altered)
        self.assertEqual(self.restore(run)['jobs'][0]['reason'], 'previous-job-not-verified')

    def test_manifest_evidence_mismatch_and_actual_decrypted_owner_validation(self):
        run = self.captured()
        altered = copy.deepcopy(run)
        altered['jobs'][0]['owner_evidence']['manifest_sha256'] = 'a' * 64
        ops.save(self.state, altered)
        self.assertEqual(self.restore(run)['jobs'][0]['reason'], 'publication-owner-binding-mismatch')
        altered['jobs'][0]['publication']['manifest_sha256'] = 'a' * 64
        ops.save(self.state, altered)
        failed = self.restore(run)
        self.assertFalse(failed['ok'])
        self.assertEqual(failed['jobs'][0]['failure_stage'], 'decrypted-verify')
        self.assertTrue(failed['jobs'][0]['verified'])  # only remote ciphertext
        self.assertFalse(failed['jobs'][0]['decrypted_verified'])
        self.assertFalse(failed['jobs'][0]['restored'])
        self.assertFalse((self.base / 'restored').exists())

    def test_real_bundle_changed_after_verify_before_archive_not_published(self):
        archive = payload.archive
        def changed(bundle, destination, quota):
            # Fault injection writes real bytes; owner checksum verifier is real.
            (bundle / 'materials/vault/tree/payload/note.md').write_text('tampered-after-verify')
            return archive(bundle, destination, quota)
        with patch.object(payload, 'archive', side_effect=changed):
            failed = self.run_job()
        self.assertFalse(failed['ok'])
        self.assertTrue(failed['jobs'][0]['exported'])
        self.assertFalse(failed['jobs'][0]['published'])
        self.assertEqual(failed['jobs'][0]['failure_stage'], 'publish')
        self.assertEqual(payload.git(self.commands, self.remote, 'for-each-ref'), '')

    def test_plain_input_tamper_during_real_encryption_denied_before_git(self):
        encrypt = payload.crypt
        def changed(commands, source, target, key_file, **kwargs):
            encrypt(commands, source, target, key_file, **kwargs)
            with source.open('ab') as stream: stream.write(b'tampered')
        with patch.object(payload, 'crypt', side_effect=changed):
            failed = self.run_job()
        self.assertFalse(failed['ok'])
        self.assertEqual(failed['jobs'][0]['reason'], 'publication-input-changed')
        self.assertFalse(failed['jobs'][0]['published'])
        self.assertEqual(payload.git(self.commands, self.remote, 'for-each-ref'), '')

    def test_actual_ciphertext_mutation_not_decrypted_success(self):
        import hashlib
        run = self.captured()
        pub = run['jobs'][0]['publication']
        checkout = self.base / 'tamper-work'
        self.commands.run(['git', 'clone', '-q', '--no-local', '--branch',
            pub['ref'].removeprefix('refs/heads/'), str(self.remote), str(checkout)])
        path = checkout / 'payload.gpg'
        data = bytearray(path.read_bytes()); data[len(data)//2] ^= 0xff
        path.write_bytes(data)
        payload.git(self.commands, checkout, 'add', '--', 'payload.gpg')
        payload.git(self.commands, checkout, '-c', 'user.name=cartarshi', '-c',
                'user.email=cartarshi@users.noreply.github.com', 'commit', '-q', '-m', 'Local tamper fixture')
        payload.git(self.commands, checkout, 'push', '-q', str(self.remote), 'HEAD:' + pub['ref'])
        pub['head'] = payload.git(self.commands, checkout, 'rev-parse', 'HEAD')
        pub['sha256'] = hashlib.sha256(data).hexdigest()
        ops.save(self.state, run)
        failed = self.restore(run)
        self.assertFalse(failed['ok'])
        row = failed['jobs'][0]
        self.assertTrue(row['verified'])  # ciphertext matches the deliberately altered receipt
        self.assertEqual(row['failure_stage'], 'decrypt')
        self.assertFalse(row['decrypted_verified']); self.assertFalse(row['restored'])
        self.assertFalse((self.base / 'restored').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)