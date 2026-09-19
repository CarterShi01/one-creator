#!/usr/bin/env python3
"""Offline dispatcher contracts, not crypto/OVPack/remote recovery acceptance.

Only synthetic temporary declarations/material and mocked owner/publication
boundaries; no subprocesses, sockets, endpoint credentials or live data.
Existing real GPG/Git/SSH and provider suites remain separate required gates.
"""
from contextlib import contextmanager, ExitStack
import copy
import hashlib
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from ops.recovery import orchestrator as ops
from ops.recovery import cli


JOB = 'openviking-content'
RECIPE = 'storage/providers/openviking/recovery.json'
ENTRY = ROOT / 'storage/providers/openviking/recovery.py'
MANIFEST = 'a' * 64
BACKUP_ID = 'b' * 32


def evidence(action, **changes):
    return dict(ok=True, action=action, manifest_sha256=MANIFEST,
                payload_bytes=17, backup_id=BACKUP_ID, **changes)


def environment(*, enabled=True, required=True):
    return {'units': [{'id': 'openviking', 'recovery': {
        'recipe': RECIPE, 'enabled': enabled, 'required': required}}]}


class DispatchTests(unittest.TestCase):
    """Plan/argv tests deliberately use paths that need never exist."""

    def setUp(self):
        self.settings = {'root': str(ROOT / 'fixture-missing-live'),
                         'sources': str(ROOT / 'fixture-missing-sources.json'),
                         'timeout': 45,
                         'publication': {'remote': str(ROOT / 'fixture-remote.git'),
                                         'key_ref': 'fixture-key', 'lfs': False,
                                         'max_bytes': 1048576}}
        self.config = {'schema': 'oc.ops-recovery-config/1',
                       'jobs': {JOB: self.settings},
                       'secret_refs': {'fixture-key': str(ROOT / 'fixture-missing-key')}}

    def test_cold_plan_only_reads_reviewed_code_not_sources_keys_or_data(self):
        recipe = json.loads((ROOT / RECIPE).read_text())
        with ExitStack() as stack:
            read = stack.enter_context(patch.object(ops, 'read_json', return_value=recipe))
            digest = stack.enter_context(patch.object(ops.payload, 'digest', return_value='c' * 64))
            for module, name in ((ops, 'load_sources'), (ops, 'load_openviking_sources'),
                                 (ops, 'private_file'), (ops, 'key_file'),
                                 (ops, 'maintenance_locks'), (ops.Commands, 'run'),
                                 (Path, 'mkdir'), (Path, 'iterdir')):
                stack.enter_context(patch.object(module, name, side_effect=AssertionError('cold access')))
            stack.enter_context(patch('socket.socket', side_effect=AssertionError('network')))
            stack.enter_context(patch('socket.getaddrinfo', side_effect=AssertionError('DNS')))
            report = ops.plan(self.config, [JOB], environment=environment())
        self.assertTrue(report['ok'])
        self.assertEqual(report['production_gate'], 'blocked')
        self.assertEqual(report['jobs'][0]['owner_entry_sha256'], 'c' * 64)
        read.assert_called_once_with(ROOT / RECIPE)
        self.assertEqual([c.args[0] for c in digest.call_args_list], [ENTRY, ROOT / RECIPE])

    def test_required_missing_disabled_partial_and_unsupported_are_not_success(self):
        with patch.object(ops.payload, 'digest', return_value='c' * 64):
            self.assertFalse(ops.plan({'jobs': {}}, environment=environment())['ok'])
            report = ops.plan(self.config, environment=environment(enabled=False))
            self.assertFalse(report['ok'])
            self.assertEqual(report['jobs'][0]['status'], 'skipped')
            for publication in (None, {**self.settings['publication'], 'lfs': True}):
                config = copy.deepcopy(self.config)
                config['jobs'][JOB]['publication'] = publication
                self.assertFalse(ops.plan(config, environment=environment())['ok'])
            env = yaml.safe_load((ROOT / 'ops/environments/core.yaml').read_text())
            units = [u for u in env['deployment']['required_projects'] if u['id'] == 'openviking']
            self.assertEqual(len(units), 1)
            self.assertEqual(units[0]['recovery'], environment()['units'][0]['recovery'])
            self.assertFalse(any(u['id'] == 'openviking' for u in env['units']))
            self.assertFalse(ops.plan({'jobs': {}})['ok'])

    def test_unknown_and_spoofed_recipes_rejected_before_program_hash(self):
        env = environment()
        env['units'][0]['recovery']['recipe'] = 'fixture-arbitrary.py'
        with patch.object(ops, 'read_json', side_effect=AssertionError('untrusted read')):
            with self.assertRaisesRegex(ops.RecoveryError, 'untrusted-owner-recipe'):
                ops.plan(self.config, environment=env)
        recipe = json.loads((ROOT / RECIPE).read_text())
        for field, value in (('entrypoint', 'fixture-arbitrary.py'), ('handler', 'oc-owned'),
                             ('owner', 'storage'), ('unit', 'oc-app'), ('job_id', 'oc-owned'),
                             ('verify', 'arbitrary'), ('restore', 'arbitrary')):
            with self.subTest(field=field), patch.object(ops, 'read_json', return_value={**recipe, field: value}), \
                    patch.object(ops.payload, 'digest', side_effect=AssertionError('spoof executed')):
                with self.assertRaisesRegex(ops.RecoveryError, 'owner-recipe-mismatch'):
                    ops.plan(self.config, environment=environment())
        with patch.object(ops.payload, 'digest', return_value='c' * 64):
            for config, selected in ((self.config, ['unknown']), ({'jobs': {'unknown': {}}}, [])):
                with self.assertRaisesRegex(ops.RecoveryError, 'unknown-job-selection'):
                    ops.plan(config, selected, environment=environment())

    def test_config_cannot_supply_handler_program_or_loader(self):
        for field in ('_trusted_handler', 'handler', 'entrypoint', 'sources_loader',
                      'program', '_restore_destination', '_destination_approval',
                      'restore_destination', 'approve_destination'):
            config = copy.deepcopy(self.config)
            config['jobs'][JOB][field] = JOB
            with patch.object(ops, 'read_json', return_value=config):
                with self.assertRaisesRegex(ops.RecoveryError, 'invalid-job-config'):
                    ops.load_config(ROOT / 'fixture-config.json')

    def test_exact_argv_and_legacy_owner_api(self):
        bundle, target = ROOT / 'fixture-bundle', ROOT / 'fixture-target'
        for handler, cli in ((None, ops.OWNER_CLI), ('oc-owned', ops.OWNER_CLI),
                             ('notebook-tree', ops.OWNER_CLI), (JOB, ENTRY)):
            settings = dict(self.settings)
            if handler is not None:
                settings['_trusted_handler'] = handler
            for action in ('backup', 'verify', 'restore'):
                commands = Mock()
                commands.run.return_value = json.dumps(evidence(action, ignored='not-persisted'))
                result = ops.owner(commands, action, settings, bundle, manifest=MANIFEST, target=target)
                argv = [sys.executable, '-B', str(cli), action, '--root',
                        str(settings['root'] if action == 'backup' else bundle),
                        '--sources', settings['sources'], '--expected-manifest-sha256', MANIFEST]
                if action == 'backup':
                    argv += ['--target', str(bundle), '--apply', '--source-stopped']
                if action == 'restore':
                    argv += ['--target', str(target), '--apply']
                commands.run.assert_called_once_with(argv)
                self.assertEqual(result, {'manifest_sha256': MANIFEST, 'payload_bytes': 17,
                                          'backup_id': BACKUP_ID})
        commands = Mock()
        with self.assertRaisesRegex(ops.RecoveryError, 'untrusted-owner-handler'):
            ops.owner(commands, 'backup', {**self.settings, '_trusted_handler': 'arbitrary'}, bundle)
        commands.run.assert_not_called()

    def test_destination_flags_only_reach_openviking_restore(self):
        settings = {**self.settings, '_trusted_handler': JOB,
                    '_restore_destination': str(ROOT / 'fixture-private-destination.json'),
                    '_destination_approval': 'e' * 64}
        for action in ('backup', 'verify', 'restore'):
            commands = Mock()
            commands.run.return_value = json.dumps(evidence(action))
            ops.owner(commands, action, settings, ROOT / 'fixture-bundle',
                      manifest=MANIFEST, target=ROOT / 'fixture-target')
            argv = commands.run.call_args.args[0]
            if action == 'restore':
                self.assertEqual(argv[-4:], ['--restore-destination', settings['_restore_destination'],
                                             '--approve-destination', 'e' * 64])
            else:
                self.assertNotIn('--restore-destination', argv)
                self.assertNotIn('--approve-destination', argv)
        for handler in ('oc-owned', 'notebook-tree'):
            commands = Mock()
            with self.assertRaisesRegex(ops.RecoveryError, 'destination-requires-openviking-restore'):
                ops.owner(commands, 'restore', {**settings, '_trusted_handler': handler},
                          ROOT / 'fixture-bundle', target=ROOT / 'fixture-target')
            commands.run.assert_not_called()

    def test_invalid_stdout_and_manifest_never_become_owner_evidence(self):
        bad = ['not-json', '[]', 'null']
        for field, values in {'ok': [False, 1], 'action': ['restore'],
                              'manifest_sha256': [None, 12, 'A' * 64, 'c' * 64],
                              'payload_bytes': [True, -1, '17'],
                              'backup_id': [None, 12, 'bad']}.items():
            bad.extend(json.dumps({**evidence('verify'), field: value}) for value in values)
        for output in bad:
            with self.subTest(output=output):
                commands = Mock()
                commands.run.return_value = output
                with self.assertRaises(ops.RecoveryError):
                    ops.owner(commands, 'verify', {**self.settings, '_trusted_handler': JOB},
                              ROOT / 'fixture-bundle', manifest=MANIFEST)
        commands = Mock()
        with self.assertRaisesRegex(ops.RecoveryError, 'invalid-manifest-evidence'):
            ops.owner(commands, 'verify', self.settings, ROOT / 'fixture-bundle', manifest='bad')
        commands.run.assert_not_called()


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.real_save = ops.save
        temporary = tempfile.TemporaryDirectory(prefix='oc-ov-dispatch-')
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.state = self.base / 'state'
        self.state.mkdir(mode=0o700)
        self.work = self.base / 'work'
        self.work.mkdir()
        self.live = self.base / 'absent-live'
        self.target = self.base / 'isolated-local'
        self.sources = {
            'schema': 'oc.openviking-recovery-sources/1', 'code_version': 'fixture-1',
            'source': {'endpoint': 'http://127.0.0.1:1933',
                       'root_uri': 'viking://resources/fixture-source',
                       'coordination_dir': str(self.live / 'providers/openviking/coordination'),
                       'api_key_file': str(self.base / 'absent-source-key')},
            'restore': {'endpoint': 'http://127.0.0.1:1934',
                        'root_uri': 'viking://resources/isolated/fixture-source',
                        'api_key_file': str(self.base / 'absent-restore-key')},
            'max_pack_bytes': 1048576, 'max_entries': 100,
            'max_unpacked_bytes': 1048576, 'uncovered': []}
        self.settings = {'root': str(self.live), 'sources': str(self.base / 'sources.json'),
                         'timeout': 45, 'publication': {
                             'remote': str(self.base / 'remote.git'), 'key_ref': 'fixture-key',
                             'lfs': False, 'max_bytes': 1048576}}
        self.config = {'schema': 'oc.ops-recovery-config/1', 'state_root': str(self.state),
                       'jobs': {JOB: self.settings},
                       'secret_refs': {'fixture-key': str(self.base / 'absent-encryption-key')}}
        self.recipe = {**json.loads((ROOT / RECIPE).read_text()), 'required': True,
                       'status': 'ready', 'owner_entry_sha256': 'c' * 64,
                       'recipe_sha256': 'd' * 64}

    def test_shape_loader_works_without_endpoint_keys_or_live_paths(self):
        # A real provider-loader contract, NOT a fallback mock or skip. Only the
        # synthetic private declaration exists; endpoints/keys/live root do not.
        path = Path(self.settings['sources'])
        path.write_text(json.dumps(self.sources))
        path.chmod(0o600)
        with patch('socket.socket', side_effect=AssertionError('network')), \
                patch('socket.getaddrinfo', side_effect=AssertionError('DNS')), \
                patch.object(ops.Commands, 'run', side_effect=AssertionError('process')):
            _, loader = ops.trusted_handler(JOB)
            self.assertEqual(loader(path), self.sources)
        self.assertFalse(self.live.exists())
        self.assertFalse(Path(self.sources['source']['api_key_file']).exists())
        self.assertFalse(Path(self.sources['restore']['api_key_file']).exists())

    def test_resources_do_not_create_live_paths_or_take_provider_locks(self):
        loader = Mock(return_value=self.sources)
        with patch.dict(ops.HANDLERS, {JOB: (ENTRY, loader)}), \
                patch.object(ops, 'DirectoryBoundary', side_effect=AssertionError('live filesystem')), \
                patch.object(ops, 'maintenance_locks', side_effect=AssertionError('provider lock')):
            locks, sources = ops.resources(self.settings, self.recipe, self.state)
            self.assertEqual(locks, [])
            self.assertEqual(sources, self.sources)
            loader.assert_called_once_with(self.settings['sources'])
            for state in (self.live, self.live / 'state', self.live.parent):
                with self.assertRaisesRegex(ops.RecoveryError, 'state-source-overlap'):
                    ops.resources(self.settings, self.recipe, state)
        self.assertFalse(self.live.exists())

    def test_old_handlers_keep_cli_loader_and_exact_identity_fields(self):
        for path, (handler, unit) in ops.TRUSTED.items():
            if handler == JOB:
                continue
            recipe = json.loads((ROOT / path).read_text())
            recipe.update(owner_entry_sha256='c' * 64, recipe_sha256='d' * 64)
            cli, loader = ops.trusted_handler(handler)
            self.assertEqual(cli, ops.OWNER_CLI)
            with patch.object(ops, 'load_sources', return_value={'legacy': True}) as old:
                self.assertEqual(loader(self.settings['sources']), {'legacy': True})
                old.assert_called_once_with(self.settings['sources'])
            sources = {'code_version': 'legacy-1', 'resources': [], 'uncovered': []}
            actual = ops.identity(self.config, self.settings, recipe, sources)
            expected = {k: recipe[k] for k in ('job_id', 'unit', 'handler', 'owner',
                                              'owner_entry_sha256', 'recipe_sha256')}
            expected.update(sources_sha256=ops.fingerprint(sources), owner_version='legacy-1',
                            key_ref='fixture-key', config_sha256=ops.fingerprint({
                                k: self.settings.get(k) for k in ('root', 'sources', 'publication')}),
                            key_locator_sha256=ops.fingerprint(self.config['secret_refs']['fixture-key']))
            self.assertEqual(actual, expected)
            env = {'units': [{'id': unit, 'recovery': {'recipe': path, 'required': True}}]}
            config = {**self.config, 'jobs': {recipe['job_id']: self.settings}}
            with patch.object(ops.payload, 'digest', return_value='c' * 64):
                self.assertTrue(ops.plan(config, environment=env)['ok'])

    def previous(self):
        identity = ops.identity(self.config, self.settings, self.recipe, self.sources)
        row = {k: self.recipe[k] for k in ('job_id', 'unit', 'owner',
                                          'owner_entry_sha256', 'recipe_sha256')}
        row.update(identity=identity, status='verified', exported=True, published=True, verified=True,
                   capture_run_id=BACKUP_ID,
                   owner_evidence={'manifest_sha256': MANIFEST, 'payload_bytes': 17, 'backup_id': BACKUP_ID},
                   publication={'ref': f'refs/heads/recovery/{BACKUP_ID}/{JOB}',
                                'manifest_sha256': MANIFEST, 'key_ref': 'fixture-key',
                                'plain_sha256': hashlib.sha256(b'fixture-plain').hexdigest()},
                   command=['never-execute-receipt-command'])
        return {'schema': 'oc.ops-recovery-receipt/1', 'run_id': BACKUP_ID,
                'status': 'success', 'ended_at': 'fixture-ended', 'jobs': [row]}

    def destination(self):
        return {'schema': 'oc.openviking-restore-destination/1',
                'endpoint': 'http://127.0.0.1:2934',
                'root_uri': 'viking://resources/isolated/relocated',
                'api_key_file': str(self.base / 'absent-relocated-key')}

    def relocate(self, **changes):
        options = dict(action='restore', run_id=BACKUP_ID, target=self.target,
                       apply=True, approved_window=True,
                       restore_destination=self.base / 'operator-destination.json')
        options.update(changes)
        return ops.execute(self.config, [JOB], **options)

    def test_destination_challenge_is_offline_persisted_and_keeps_old_evidence(self):
        previous = self.previous()
        before = copy.deepcopy((self.config, self.sources, previous))
        for approval in (None, '', 'wrong', 'f' * 64):
            with self.subTest(approval=approval), self.harness(previous=previous) as (captured, held), \
                    ExitStack() as stack:
                loader = stack.enter_context(patch.object(
                    ops, 'load_openviking_destination', return_value=self.destination()))
                challenge = stack.enter_context(patch.object(
                    ops, 'openviking_destination_challenge', return_value='e' * 64))
                # Save real sanitized receipts, but keep all owner/transport
                # execution mocked. No key access, remote read or lock permitted.
                stack.enter_context(patch.object(ops, 'save', self.real_save))
                for module, name in ((ops, 'key_file'), (ops, 'prepare_ssh'),
                                     (ops, 'maintenance_locks'), (ops.payload, 'retrieve'),
                                     (ops.payload, 'crypt')):
                    stack.enter_context(patch.object(module, name, side_effect=AssertionError(name)))
                receipt = self.relocate(approve_destination=approval)
                row = receipt['jobs'][0]
                self.assertFalse(receipt['ok'])
                self.assertEqual(row['reason'], 'destination-approval-required')
                self.assertEqual(row['failure_stage'], 'destination-approval')
                self.assertEqual(row['required_destination_approval_sha256'], 'e' * 64)
                self.assertEqual(row['restore_destination_sha256'], ops.fingerprint(self.destination()))
                self.assertNotIn('destination_approval_sha256', row)
                self.assertNotIn('required_compatibility_approval_sha256', row)
                self.assertEqual(row['identity'], previous['jobs'][0]['identity'])
                for key in ('owner_evidence', 'publication', 'capture_run_id'):
                    self.assertEqual(row[key], previous['jobs'][0][key])
                self.assertTrue(row['exported'] and row['published'])
                self.assertFalse(row['verified'] or row['restored'])
                loader.assert_called_once_with(self.base / 'operator-destination.json')
                challenge.assert_called_once_with(self.sources, MANIFEST, self.destination())
                stored = json.loads((self.state / (receipt['run_id'] + '.json')).read_text())
                self.assertEqual(stored, receipt)
                self.assertEqual(captured, [])
                self.assertEqual(held, [])
                self.assertFalse((self.work / 'destination.json').exists())
                for raw in (*self.destination().values(), str(self.base / 'operator-destination.json')):
                    self.assertNotIn(raw, json.dumps(stored))
        self.assertEqual((self.config, self.sources, previous), before)

    def test_approved_destination_is_frozen_without_rebinding_sources_or_config(self):
        previous = self.previous()
        before = copy.deepcopy((self.config, self.sources, previous))
        destination = self.destination()
        with self.harness(previous=previous) as (captured, held), \
                patch.object(ops, 'load_openviking_destination', return_value=destination), \
                patch.object(ops, 'openviking_destination_challenge', return_value='e' * 64), \
                patch.object(ops.payload, 'retrieve') as retrieve:
            def retrieve_after_freeze(*args):
                frozen = self.work / 'destination.json'
                self.assertEqual(json.loads(frozen.read_text()), self.destination())
                self.assertEqual(stat.S_IMODE(frozen.stat().st_mode), 0o600)
                # Subsequent edits cannot alter the object supplied to the owner.
                destination['endpoint'] = 'http://127.0.0.1:9999'
                return self.work / 'download'
            retrieve.side_effect = retrieve_after_freeze
            receipt = self.relocate(approve_destination='e' * 64)
        self.assertTrue(receipt['ok'])
        self.assertEqual([argv[3] for argv in captured], ['verify', 'restore'])
        self.assertNotIn('--restore-destination', captured[0])
        self.assertNotIn('--approve-destination', captured[0])
        self.assertEqual(captured[1][-4:], ['--restore-destination', str(self.work / 'destination.json'),
                                          '--approve-destination', 'e' * 64])
        self.assertEqual(json.loads((self.work / 'destination.json').read_text()), self.destination())
        row = receipt['jobs'][0]
        self.assertTrue(row['restored'])
        self.assertEqual(row['destination_approval_sha256'], 'e' * 64)
        self.assertEqual(row['restore_destination_sha256'], ops.fingerprint(self.destination()))
        self.assertEqual(row['identity'], previous['jobs'][0]['identity'])
        self.assertNotIn('compatibility_approval_sha256', row)
        self.assertEqual((self.config, self.sources, previous), before)
        for raw in (*self.destination().values(), str(self.work), str(self.base / 'operator-destination.json')):
            self.assertNotIn(raw, json.dumps(receipt))

    def test_relocation_cannot_bypass_sources_or_publication_binding(self):
        previous = self.previous()
        for mutation in ('sources', 'publication', 'compatibility'):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(previous)
                if mutation == 'sources':
                    # Even an otherwise approved new destination cannot replace
                    # the immutable original restore declaration after loss.
                    changed['jobs'][0]['identity']['sources_sha256'] = 'f' * 64
                    reason = 'owner-selection-identity-mismatch'
                elif mutation == 'publication':
                    changed['jobs'][0]['publication']['manifest_sha256'] = 'f' * 64
                    reason = 'publication-owner-binding-mismatch'
                else:
                    changed['jobs'][0]['owner_entry_sha256'] = 'f' * 64
                    changed['jobs'][0]['identity']['owner_entry_sha256'] = 'f' * 64
                    reason = 'compatibility-approval-required'
                with self.harness(previous=changed), \
                        patch.object(ops, 'load_openviking_destination') as loader, \
                        patch.object(ops, 'openviking_destination_challenge') as challenge, \
                        patch.object(ops.payload, 'retrieve') as retrieve:
                    receipt = self.relocate(approve_destination='e' * 64)
                self.assertEqual(receipt['jobs'][0]['reason'], reason)
                self.assertEqual(receipt['jobs'][0]['failure_stage'], 'identity')
                loader.assert_not_called()
                challenge.assert_not_called()
                retrieve.assert_not_called()

    def test_changed_destination_needs_its_own_approval(self):
        def challenge(sources, manifest, destination):
            # Stand-in for the provider's canonical binding, not a second Ops
            # implementation: production MUST call the provider helper.
            return ops.fingerprint([sources, manifest, destination])
        approval = challenge(self.sources, MANIFEST, self.destination())
        for field in ('endpoint', 'root_uri', 'api_key_file'):
            changed = {**self.destination(), field: self.destination()[field] + '-changed'}
            with self.subTest(field=field), self.harness(previous=self.previous()), \
                    patch.object(ops, 'load_openviking_destination', return_value=changed), \
                    patch.object(ops, 'openviking_destination_challenge', side_effect=challenge), \
                    patch.object(ops.payload, 'retrieve') as retrieve:
                receipt = self.relocate(approve_destination=approval)
            row = receipt['jobs'][0]
            self.assertEqual(row['reason'], 'destination-approval-required')
            self.assertEqual(row['required_destination_approval_sha256'],
                             challenge(self.sources, MANIFEST, changed))
            self.assertNotEqual(row['required_destination_approval_sha256'], approval)
            retrieve.assert_not_called()

    def test_destination_shape_failure_stops_before_retrieval_without_leaking_error(self):
        with self.harness(previous=self.previous()), \
                patch.object(ops, 'load_openviking_destination',
                             side_effect=ValueError('private endpoint/key/path')), \
                patch.object(ops, 'openviking_destination_challenge') as challenge, \
                patch.object(ops.payload, 'retrieve') as retrieve:
            receipt = self.relocate(approve_destination='e' * 64)
        self.assertEqual(receipt['jobs'][0]['failure_stage'], 'destination-approval')
        self.assertEqual(receipt['jobs'][0]['reason'], 'operation-rejected')
        self.assertNotIn('private endpoint/key/path', json.dumps(receipt))
        challenge.assert_not_called()
        retrieve.assert_not_called()

    def test_unsupported_override_rejected_before_plan_or_side_effects(self):
        valid = dict(action='restore', run_id=BACKUP_ID, target=self.target,
                     apply=True, approved_window=True,
                     restore_destination=self.base / 'destination.json')
        cases = [(self.config, [JOB], {**valid, **change}) for change in (
            {'action': 'run'}, {'action': 'verify'}, {'apply': False},
            {'approved_window': False}, {'restore_destination': None, 'approve_destination': 'e' * 64})]
        cases += [(self.config, selected, valid) for selected in (
            [], ['oc-owned'], ['notebook-dr'], ['unknown'], [JOB, 'oc-owned'], [JOB, JOB])]
        with ExitStack() as stack:
            for name in ('plan', 'private_directory', 'private_work', 'save',
                         'load_openviking_destination', 'Commands'):
                stack.enter_context(patch.object(ops, name, side_effect=AssertionError(name)))
            for config, selected, options in cases:
                with self.subTest(selected=selected, options=options), self.assertRaises(ops.RecoveryError):
                    ops.execute(config, selected, **options)
        for recipe in ({**self.recipe, 'handler': 'oc-owned'},
                       {**self.recipe, 'job_id': 'oc-owned'}):
            with patch.object(ops, 'plan', return_value={'jobs': [recipe]}), \
                    patch.object(ops, 'save', side_effect=AssertionError('save')), \
                    patch.object(ops, 'private_directory', side_effect=AssertionError('filesystem')):
                with self.assertRaisesRegex(ops.RecoveryError, 'destination-requires-openviking-restore'):
                    ops.execute(self.config, [JOB], **valid)

    def test_direct_config_cannot_inject_internal_destination_selectors(self):
        self.settings.update(_restore_destination='/untrusted/operator.json',
                             _destination_approval='e' * 64,
                             _trusted_handler='arbitrary', program='/untrusted/program')
        with self.harness(previous=self.previous()) as (captured, held):
            receipt = ops.execute(self.config, [JOB], action='restore', run_id=BACKUP_ID,
                                  target=self.target, apply=True, approved_window=True)
        self.assertTrue(receipt['ok'])
        for argv in captured:
            self.assertEqual(argv[2], str(ENTRY))
            self.assertNotIn('--restore-destination', argv)
            self.assertNotIn('--approve-destination', argv)
            self.assertNotIn('/untrusted/program', argv)
        self.assertNotIn('destination_approval_sha256', receipt['jobs'][0])

    def test_provider_identity_and_publication_bindings_cannot_be_spoofed(self):
        previous = self.previous()
        current = previous['jobs'][0]['identity']
        for field in ('job_id', 'unit', 'handler', 'owner', 'sources_sha256', 'owner_version', 'key_ref'):
            with self.subTest(field=field), self.assertRaisesRegex(
                    ops.RecoveryError, 'owner-selection-identity-mismatch'):
                ops.previous_job(previous, JOB, {**current, field: 'different'})
        for field, value in (('ref', 'refs/heads/untrusted'), ('manifest_sha256', 'c' * 64),
                             ('key_ref', 'other-key'), ('plain_sha256', 'bad')):
            changed = copy.deepcopy(previous)
            changed['jobs'][0]['publication'][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(
                    ops.RecoveryError, 'publication-owner-binding-mismatch'):
                ops.previous_job(changed, JOB, current)
        changed_entry = {**current, 'owner_entry_sha256': 'e' * 64}
        with self.assertRaisesRegex(ops.RecoveryError, 'compatibility-approval-required') as caught:
            ops.previous_job(previous, JOB, changed_entry)
        self.assertEqual(ops.previous_job(previous, JOB, changed_entry,
                         approval=caught.exception.approval_sha256)['job_id'], JOB)

    @contextmanager
    def harness(self, *, previous=None, fail_restore=False):
        """Only tests wiring/state flags; cannot establish real recovery success."""
        captured, held = [], []
        @contextmanager
        def private_work(state):
            yield self.work
        @contextmanager
        def locks(paths, **kwargs):
            held.append(list(paths))
            yield
        def run(argv):
            self.assertEqual(argv[:3], [sys.executable, '-B', str(ENTRY)])
            action = argv[3]
            captured.append(argv)
            frozen = Path(argv[argv.index('--sources') + 1])
            self.assertEqual(json.loads(frozen.read_text()), self.sources)
            if action == 'backup':
                bundle = Path(argv[argv.index('--target') + 1])
                bundle.mkdir()
                (bundle / 'manifest.json').write_text('{}')
            if action == 'restore' and fail_restore:
                raise ValueError('synthetic sensitive provider failure')
            return json.dumps(evidence(action, extra='never-record-stdout-extra'))
        commands = Mock()
        commands.run.side_effect = run
        with ExitStack() as stack:
            stack.enter_context(patch.dict(ops.HANDLERS, {JOB: (ENTRY, Mock(return_value=self.sources))}))
            for name, value in {'plan': {'jobs': [self.recipe]}, 'private_directory': self.state,
                                'status': previous, 'save': None, 'Commands': commands,
                                'key_file': self.base / 'absent-encryption-key'}.items():
                stack.enter_context(patch.object(ops, name, return_value=value))
            stack.enter_context(patch.object(ops, 'private_work', private_work))
            stack.enter_context(patch.object(ops, 'maintenance_locks', locks))
            stack.enter_context(patch.object(ops, 'load_sources', side_effect=AssertionError('legacy loader')))
            stack.enter_context(patch.object(ops.payload, 'retrieve', return_value=self.work / 'download'))
            stack.enter_context(patch.object(ops.payload, 'unpack', return_value=None))
            def crypt(commands, downloaded, plain, key, **kwargs):
                plain.write_bytes(b'fixture-plain')
            stack.enter_context(patch.object(ops.payload, 'crypt', crypt))
            stack.enter_context(patch('socket.socket', side_effect=AssertionError('network')))
            yield captured, held

    def test_backup_dispatch_freezes_sources_and_holds_only_ops_job_lock(self):
        self.settings['publication'] = None
        with self.harness() as (captured, held):
            receipt = ops.execute(self.config, [JOB], apply=True, approved_window=True,
                                  source_stopped=True)
        self.assertEqual([argv[3] for argv in captured], ['backup', 'verify'])
        self.assertEqual(held, [[self.state / (JOB + '.job.lock')]])
        row = receipt['jobs'][0]
        self.assertTrue(row['exported'])
        self.assertEqual(row['reason'], 'publication-not-configured')
        self.assertFalse(receipt['ok'])
        self.assertEqual(row['identity']['sources_sha256'], ops.fingerprint(self.sources))
        self.assertEqual(row['code_version'], self.sources['code_version'])
        self.assertNotIn('_trusted_handler', self.settings)
        self.assertFalse(self.live.exists())

    def test_offline_verify_restore_dispatch_and_restore_failure_has_no_retry(self):
        for action, fail_restore in (('verify', False), ('restore', False), ('restore', True)):
            with self.subTest(action=action, fail_restore=fail_restore), \
                    self.harness(previous=self.previous(), fail_restore=fail_restore) as (captured, held):
                receipt = ops.execute(self.config, [JOB], action=action, run_id=BACKUP_ID,
                                      target=self.target, apply=True, approved_window=True,
                                      verification_level='decrypted-owner-verify')
            expected_actions = ['verify'] if action == 'verify' else ['verify', 'restore']
            self.assertEqual([argv[3] for argv in captured], expected_actions)
            expected_locks = [self.state / (JOB + '.job.lock')]
            if action == 'restore':
                expected_locks.append(self.target.parent / '.oc-recovery-restore.lock')
            self.assertEqual(held, [expected_locks])
            row = receipt['jobs'][0]
            self.assertTrue(row['decrypted_verified'])
            self.assertEqual(row['restored'], action == 'restore' and not fail_restore)
            self.assertEqual(receipt['ok'], not fail_restore)
            if fail_restore:
                self.assertEqual(row['failure_stage'], 'restore')
                self.assertEqual(row['reason'], 'invalid-owner-receipt')
            for argv in captured:
                self.assertIn('--expected-manifest-sha256', argv)
                self.assertIn(MANIFEST, argv)
            self.assertNotIn('synthetic sensitive', json.dumps(receipt))
            self.assertNotIn('never-record-stdout-extra', json.dumps(receipt))
            self.assertFalse(self.live.exists())


class CliTests(unittest.TestCase):
    def invoke(self, argv):
        output = io.StringIO()
        with patch.object(cli.signal, 'signal'), patch('sys.stdout', output):
            result = cli.main(argv)
        return result, json.loads(output.getvalue())

    def test_default_execute_call_is_exactly_legacy_api(self):
        config = {'jobs': {}}
        with patch.object(cli, 'load_config', return_value=config), \
                patch.object(cli, 'execute', return_value={'ok': True}) as execute:
            result, report = self.invoke(['verify', '--job', JOB, '--run-id', BACKUP_ID])
        self.assertEqual((result, report), (0, {'ok': True}))
        execute.assert_called_once_with(
            config, [JOB], action='verify', run_id=BACKUP_ID, target=None, apply=False,
            source_stopped=False, approved_window=False, approve_compatibility=None,
            verification_level='remote-payload')

    def test_cli_two_step_challenge_and_explicit_approval_forwarding(self):
        args = ['restore', '--config', str(ROOT / 'fixture-config.json'), '--job', JOB,
                '--run-id', BACKUP_ID, '--target', str(ROOT / 'fixture-target'),
                '--apply', '--approved-window', '--restore-destination',
                str(ROOT / 'fixture-destination.json')]
        for approval in (None, 'e' * 64):
            expected = {'ok': approval is not None, 'jobs': [
                {'required_destination_approval_sha256': 'e' * 64} if approval is None else
                {'destination_approval_sha256': approval}]}
            with self.subTest(approval=approval), \
                    patch.object(cli, 'load_config', return_value={'jobs': {}}), \
                    patch.object(cli, 'execute', return_value=expected) as execute:
                result, report = self.invoke(args + (
                    ['--approve-destination', approval] if approval is not None else []))
            self.assertEqual(result, int(approval is None))
            self.assertEqual(report, expected)
            self.assertEqual(execute.call_args.kwargs['restore_destination'],
                             ROOT / 'fixture-destination.json')
            self.assertEqual(execute.call_args.kwargs['approve_destination'], approval)
            self.assertEqual(execute.call_args.kwargs['run_id'], BACKUP_ID)

    def test_cli_invalid_overrides_rejected_before_loading_config(self):
        destination = ['--restore-destination', str(ROOT / 'fixture-destination.json')]
        cases = [[action, *destination] for action in ('plan', 'status', 'verify', 'run')]
        cases += [
            ['restore', '--job', JOB, *destination],
            ['restore', '--job', JOB, '--apply', *destination],
            ['restore', '--job', JOB, '--approved-window', *destination],
            ['restore', '--job', JOB, '--apply', '--approved-window', '--approve-destination', 'e' * 64],
            ['restore', '--job', 'oc-owned', '--apply', '--approved-window', *destination],
            ['restore', '--job', JOB, '--job', 'notebook-dr', '--apply', '--approved-window', *destination],
        ]
        with patch.object(cli, 'load_config') as load, patch.object(cli, 'execute') as execute:
            for argv in cases:
                with self.subTest(argv=argv):
                    result, report = self.invoke(argv)
                    self.assertEqual(result, 1)
                    self.assertEqual(report['reason'], 'recovery-rejected')
            load.assert_not_called()
            execute.assert_not_called()


if __name__ == '__main__':
    unittest.main(verbosity=2)