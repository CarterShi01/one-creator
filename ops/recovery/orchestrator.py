"""Small trusted owner dispatcher, not a service registry or plugin loader."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import uuid

import yaml

from storage.adapters.filesystem import DirectoryBoundary
from storage.files import atomic_replace_at, open_file_at
from storage.owned_backup import load_sources
from storage.recovery_locks import maintenance_locks
from ops.recovery import payload, transport
from ops.recovery.process import Commands, RecoveryError


ROOT = Path(__file__).resolve().parents[2]
# Code-reviewed allowlist of OWNER RECIPES, not services or arbitrary executables.
TRUSTED = {
    'storage/storage-ops/recovery.json': ('oc-owned', 'oc-app'),
    'storage/providers/kanboard/recovery.json': ('kanboard-owned', 'automation/work'),
    'oc_app/modules/notebook/operations/recovery.json':
        ('notebook-tree', 'oc-app/notebook/silverbullet'),
    'storage/providers/openviking/recovery.json': ('openviking-content', 'openviking'),
}
OWNER_CLI = ROOT / 'storage/storage-ops/backup_oc_owned.py'
ID = re.compile(r'[a-z0-9][a-z0-9-]{0,63}')


def load_openviking_sources(path):
    # Lazy, static import: cold plan never imports the provider or opens its
    # source declaration. This loader must validate shape only, not live paths,
    # endpoint credentials or connectivity (including after source loss).
    from storage.providers.openviking.recovery import load_sources as provider_load_sources
    return provider_load_sources(path)


def load_openviking_destination(path):
    # Private shape-only declaration: never open the referenced API key or probe
    # the destination. Lazy imports also allow cold planning without the provider.
    from storage.providers.openviking.recovery import load_destination
    return load_destination(path)


def openviking_destination_challenge(sources, manifest_sha256, destination):
    from storage.providers.openviking.recovery import destination_challenge
    return destination_challenge(sources, manifest_sha256, destination)


# Reviewed code owns BOTH executable and loader selection. Neither configs nor
# receipts supply a program/module name. Keep OWNER_CLI and load_sources public
# for existing OC/Notebook callers; the wrapper preserves that loader API too.
HANDLERS = {
    'oc-owned': (OWNER_CLI, lambda path: load_sources(path)),
    'kanboard-owned': (OWNER_CLI, lambda path: load_sources(path)),
    'notebook-tree': (OWNER_CLI, lambda path: load_sources(path)),
    'openviking-content': (ROOT / 'storage/providers/openviking/recovery.py',
                          load_openviking_sources),
}
OWNER_IDENTITIES = {
    'oc-owned': ('oc-owned', 'storage'),
    'kanboard-owned': ('kanboard-owned', 'storage/providers/kanboard'),
    'notebook-tree': ('notebook-dr', 'oc_app/modules/notebook'),
    'openviking-content': ('openviking-content', 'storage/providers/openviking'),
}


def trusted_handler(handler):
    if not isinstance(handler, str) or handler not in HANDLERS:
        raise RecoveryError('untrusted-owner-handler')
    return HANDLERS[handler]


def now():
    return datetime.now(timezone.utc).isoformat()


def absolute(value):
    path = Path(value)
    if not path.is_absolute() or '..' in path.parts:
        raise RecoveryError('absolute-path-required')
    return path


def private_directory(path):
    path = absolute(path)
    with DirectoryBoundary(path).open_dir() as fd:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise RecoveryError('private-directory-required')
    return path


def private_file(path):
    path = absolute(path)
    with DirectoryBoundary(path.parent).open_dir() as parent:
        info = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise RecoveryError('private-file-required')
    return path


def read_json(path, *, private=False):
    path = private_file(path) if private else absolute(path)
    with DirectoryBoundary(path.parent).open_dir() as fd:
        with open_file_at(fd, path.name) as stream:
            data = stream.read(1024 * 1024 + 1)
            if len(data) > 1024 * 1024:
                raise RecoveryError('document-too-large')
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise RecoveryError('duplicate-json-key')
            result[key] = value
        return result
    return json.loads(data, object_pairs_hook=unique)


def load_config(path):
    if path is None:
        return {'jobs': {}}
    config = read_json(path, private=True)
    if set(config) - {'schema', 'state_root', 'jobs', 'secret_refs'}:
        raise RecoveryError('unknown-config-fields')
    if config['schema'] != 'oc.ops-recovery-config/1':
        raise RecoveryError('unsupported-config')
    # No paths/secret references get interpolated into executable commands.
    for job_id, job in config['jobs'].items():
        if not ID.fullmatch(job_id) or set(job) - {'root', 'sources', 'timeout', 'publication'}:
            raise RecoveryError('invalid-job-config')
        absolute(job['root'])
        absolute(job['sources'])
        timeout = job.get('timeout', 300)
        if type(timeout) not in (int, float) or not 0 < timeout <= 86400:
            raise RecoveryError('invalid-timeout')
        pub = job.get('publication')
        if pub is not None:
            transport.validate(pub)
            if not ID.fullmatch(pub['key_ref']):
                raise RecoveryError('invalid-key-reference')
            if type(pub['max_bytes']) is not int or pub['max_bytes'] <= 0:
                raise RecoveryError('invalid-quota')
    return config


def plan(config, selected=(), *, environment=None):
    # Cold read: only source declarations/configuration; no tool execution, data
    # tree enumeration, FileStore locks, mkdir, env-file or default HOME access.
    env = environment or yaml.safe_load((ROOT / 'ops/environments/core.yaml').read_text())
    rows = []
    known = set()
    # Independent deployment projects remain outside the generated core stack.
    # Read their owner recipes from the existing declaration, not duplicate units.
    independent = [project for project in env.get('deployment', {}).get('required_projects', [])
                   if project.get('recovery')]
    for unit in [*env['units'], *independent]:
        declaration = unit.get('recovery', {})
        recipe_path = declaration.get('recipe')
        if recipe_path:
            if recipe_path not in TRUSTED:
                raise RecoveryError('untrusted-owner-recipe')
            recipe = read_json(ROOT / recipe_path)
            handler, expected_unit = TRUSTED[recipe_path]
            owner_cli, _ = trusted_handler(handler)
            if ((recipe['handler'], unit['id']) != TRUSTED[recipe_path]
                    or recipe['unit'] != expected_unit
                    or (recipe['job_id'], recipe['owner']) != OWNER_IDENTITIES[handler]
                    or recipe['entrypoint'] != owner_cli.relative_to(ROOT).as_posix()
                    or recipe.get('verify') != 'verify' or recipe.get('restore') != 'restore'
                    or recipe['schema'] != 'oc.ops-owner-recovery/1'):
                raise RecoveryError('owner-recipe-mismatch')
            job_id = recipe['job_id']
            if job_id in known or not ID.fullmatch(job_id):
                raise RecoveryError('duplicate-job')
            known.add(job_id)
            enabled = declaration.get('enabled', True)
            settings = config['jobs'].get(job_id)
            state = 'skipped' if not enabled else ('ready' if settings else 'not-configured')
            if state == 'ready' and not settings.get('publication'):
                state = 'partial'
            if state == 'ready' and settings['publication'].get('lfs'):
                state = 'unsupported'
            if (state == 'ready' and settings['publication']['key_ref']
                    not in config.get('secret_refs', {})):
                state = 'not-configured'
            if state == 'ready':
                pub = settings['publication']
                transport.validate(pub)
                if any(ref not in config.get('secret_refs', {}) for ref in pub.get('ssh', {}).values()):
                    state = 'not-configured'
            row = {**recipe, 'required': declaration.get('required', False),
                     'enabled': enabled, 'status': state,
                     'owner_entry_sha256': payload.digest(owner_cli),
                     'recipe_sha256': payload.digest(ROOT / recipe_path)}
        else:
            row = {'unit': unit['id'], 'required': declaration.get('required', False),
                   'status': 'manual' if declaration.get('manual') else 'not-configured',
                   'coverage': declaration.get('coverage', 'no-owner-recovery-contract')}
            if declaration.get('manual'):
                row['public_wrapper'] = declaration['manual']
        if not selected or row.get('job_id') in selected:
            rows.append(row)
    if set(selected) - known or set(config['jobs']) - known:
        raise RecoveryError('unknown-job-selection')
    return {'schema': 'oc.ops-recovery-plan/1', 'jobs': rows,
            'ok': all(not r['required'] or r['status'] == 'ready' for r in rows),
            'production_gate': 'blocked', 'checkpoint': False, 'cron': 'not-installed'}


def save(state, receipt):
    with DirectoryBoundary(state).open_dir() as fd:
        atomic_replace_at(fd, receipt['run_id'] + '.json',
                          json.dumps(receipt, sort_keys=True).encode(), mode=0o600)


def status(config, run_id):
    if not re.fullmatch(r'[0-9a-f]{32}', run_id):
        raise RecoveryError('invalid-run-id')
    receipt = read_json(private_directory(config['state_root']) / (run_id + '.json'), private=True)
    if receipt.get('run_id') != run_id:
        raise RecoveryError('receipt-run-id-mismatch')
    return receipt


def key_file(config, pub):
    reference = pub['key_ref']
    value = config.get('secret_refs', {}).get(reference)
    if value is None:
        raise RecoveryError('key-not-configured')
    path = private_file(value)
    if not path.stat().st_size:
        raise RecoveryError('empty-key-file')
    return path


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':')).encode()).hexdigest()


def private_material(config, reference):
    """No ambient home discovery; validate the very FD whose bytes are frozen."""
    value = config.get('secret_refs', {}).get(reference)
    if value is None:
        raise RecoveryError('ssh-reference-not-configured')
    path = private_file(value)
    private_directory(path.parent)
    with DirectoryBoundary(path.parent).open_dir() as parent:
        with open_file_at(parent, path.name) as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o777 != 0o600 or info.st_nlink != 1):
                raise RecoveryError('private-file-required')
            data = stream.read(65537)
            if not data or len(data) > 65536:
                raise RecoveryError('invalid-ssh-material-size')
    return data


def ssh_pin(config, pub):
    address = transport.validate(pub)
    data = private_material(config, pub['ssh']['known_hosts_ref'])
    return data, transport.pin_digest(data, address)


def prepare_ssh(commands, config, pub, pin):
    # Freeze explicit credentials into the private job directory. Never serialize
    # key bytes into receipts/logs/config. No -cert.pub adjacent-file auto loading.
    if not re.fullmatch(r'/[a-zA-Z0-9_./-]+', str(commands.home)):
        raise RecoveryError('ssh-staging-path-unsupported')
    key = private_material(config, pub['ssh']['identity_ref'])
    with DirectoryBoundary(commands.home).open_dir() as fd:
        atomic_replace_at(fd, 'ssh-identity', key, mode=0o600)
        atomic_replace_at(fd, 'ssh-known-hosts', pin, mode=0o600)
        atomic_replace_at(fd, 'ssh-policy.json', json.dumps(transport.validate(pub)).encode(), mode=0o600)
        atomic_replace_at(fd, 'ssh-client', (ROOT / 'ops/recovery/ssh_client.py').read_bytes().replace(b'\r\n', b'\n'), mode=0o700)
    commands.ssh_client = commands.home / 'ssh-client'


def identity(config, settings, recipe, sources):
    """Content-sensitive declaration identity; no source data or key content read.

    Paths/key locators are hashed, never stored in receipts. Lost live sources
    need not exist for verify/restore; only the saved declaration is required.
    """
    pub = settings.get('publication')
    binding = {**{k: recipe[k] for k in ('job_id', 'unit', 'handler', 'owner',
                                     'owner_entry_sha256', 'recipe_sha256')},
            'sources_sha256': fingerprint(sources), 'owner_version': sources['code_version'],
            'key_ref': pub['key_ref'] if pub else None,
            'config_sha256': fingerprint({k: settings.get(k) for k in ('root', 'sources', 'publication')}),
            'key_locator_sha256': fingerprint(config.get('secret_refs', {}).get(pub['key_ref'])) if pub else None}
    if pub and pub.get('transport') == 'ssh':
        binding['ssh_binding_sha256'] = fingerprint({
            'transport': 'ssh', 'address': transport.validate(pub),
            'locators': {k: config.get('secret_refs', {}).get(v) for k, v in pub['ssh'].items()},
            'client_sha256': payload.digest(ROOT / 'ops/recovery/ssh_client.py')})
    return binding


def previous_job(previous, job_id, current, *, approval=None):
    if (previous.get('schema') != 'oc.ops-recovery-receipt/1'
            or previous.get('status') not in ('success', 'partial') or not previous.get('ended_at')):
        raise RecoveryError('previous-receipt-not-completed')
    rows = [r for r in previous['jobs'] if r.get('job_id') == job_id]
    if len(rows) != 1:
        raise RecoveryError('previous-job-mismatch')
    old = rows[0]
    binding = old.get('identity')
    if (not binding or old.get('status') not in ('verified', 'partial')
            or not all(old.get(k) is True for k in ('exported', 'published', 'verified'))):
        raise RecoveryError('previous-job-not-verified')
    # Compatibility cannot cross owners, source selection/format versions,
    # receiver key IDs, jobs or manifests. No executable comes from a receipt.
    fixed = ('job_id', 'unit', 'handler', 'owner', 'sources_sha256', 'owner_version', 'key_ref')
    if any(binding.get(k) != current.get(k) for k in fixed):
        raise RecoveryError('owner-selection-identity-mismatch')
    if any(old.get(k) != binding.get(k) for k in ('job_id', 'unit', 'owner', 'owner_entry_sha256', 'recipe_sha256')):
        raise RecoveryError('receipt-identity-mismatch')
    publication = old['publication']
    origin = old.get('capture_run_id')
    if (not isinstance(origin, str) or not re.fullmatch(r'[0-9a-f]{32}', origin)
            or publication.get('ref') != f'refs/heads/recovery/{origin}/{job_id}'
            or publication.get('manifest_sha256') != old['owner_evidence']['manifest_sha256']
            or publication.get('key_ref') != binding['key_ref']
            or not re.fullmatch(r'[0-9a-f]{64}', publication.get('plain_sha256', ''))):
        raise RecoveryError('publication-owner-binding-mismatch')
    challenge = fingerprint({'previous_run': previous['run_id'], 'old': binding, 'current': current})
    if binding != current and approval != challenge:
        error = RecoveryError('compatibility-approval-required')
        error.approval_sha256 = challenge
        raise error
    return old


def owner(commands, action, settings, bundle, *, manifest=None, target=None):
    # Only execute() injects this internal selector after validating the recipe;
    # load_config rejects it as a user job field. Default retains the old API.
    owner_cli, _ = trusted_handler(settings.get('_trusted_handler', 'oc-owned'))
    argv = [sys.executable, '-B', str(owner_cli), action, '--root',
            str(settings['root'] if action == 'backup' else bundle),
            '--sources', str(settings['sources'])]
    if manifest:
        if not re.fullmatch(r'[0-9a-f]{64}', manifest):
            raise RecoveryError('invalid-manifest-evidence')
        argv += ['--expected-manifest-sha256', manifest]
    if action == 'backup':
        argv += ['--target', str(bundle), '--apply', '--source-stopped']
    if action == 'restore':
        argv += ['--target', str(target), '--apply']
        if settings.get('_restore_destination') is not None:
            if settings.get('_trusted_handler') != 'openviking-content':
                raise RecoveryError('destination-requires-openviking-restore')
            argv += ['--restore-destination', str(settings['_restore_destination']),
                     '--approve-destination', settings['_destination_approval']]
    try:
        result = json.loads(commands.run(argv))
    except (ValueError, UnicodeError):
        raise RecoveryError('invalid-owner-receipt') from None
    if not isinstance(result, dict) or result.get('ok') is not True or result.get('action') != action:
        raise RecoveryError('invalid-owner-receipt')
    # Never persist arbitrary stdout, owner errors, paths or executable argv.
    if (not isinstance(result.get('manifest_sha256'), str)
            or not re.fullmatch(r'[0-9a-f]{64}', result['manifest_sha256'])
            or type(result.get('payload_bytes')) is not int or result['payload_bytes'] < 0
            or not isinstance(result.get('backup_id'), str)
            or not re.fullmatch(r'[0-9a-f]{32}', result['backup_id'])
            or (manifest is not None and result['manifest_sha256'] != manifest)):
        raise RecoveryError('invalid-owner-evidence')
    return {k: result[k] for k in ('manifest_sha256', 'payload_bytes', 'backup_id')}


def resources(settings, recipe, state):
    root = absolute(settings['root'])
    _, sources_loader = trusted_handler(recipe['handler'])
    sources = sources_loader(settings['sources'])
    if state == root or state.is_relative_to(root) or root.is_relative_to(state):
        raise RecoveryError('state-source-overlap')
    if recipe['handler'] == 'openviking-content':
        # Remote content is NOT a local tree resource. The owner backup checks
        # root/providers/openviking/coordination and holds its shared FileStore
        # lock itself. Taking that lock here would deadlock the subprocess.
        # Ops still holds its job lock and the isolated restore-parent lock.
        return [], sources
    if recipe['handler'] == 'notebook-tree' and any(r['kind'] != 'tree' for r in sources['resources']):
        raise RecoveryError('notebook-tree-only')
    locks = []
    for resource in sources['resources']:
        path = root / resource['path']
        if resource['kind'] == 'sqlite':
            locks.append(Path(str(path) + '.migration.lock'))
        else:
            # Match FileStore/Desk/Context cutover's exact physical lock. Owner
            # selection must name the owner lock root, not an arbitrary subtree.
            boundary = DirectoryBoundary(path)
            with boundary.open_dir(('.oc-storage',), create=True):
                pass
            locks.append(path / '.oc-storage/write.lock')
            for exclusion in resource['exclusions']:
                if exclusion['path'] == '.oc-storage':
                    raise RecoveryError('exclude-lock-file-not-owner-metadata')
    return locks, sources


@contextmanager
def private_work(state):
    with tempfile.TemporaryDirectory(prefix='.recovery-', dir=state) as raw:
        directory = Path(raw)
        directory.chmod(0o700)
        yield directory


def execute(config, selected=(), *, action='run', run_id=None, target=None,
            apply=False, source_stopped=False, approved_window=False,
            approve_compatibility=None, verification_level='remote-payload',
            restore_destination=None, approve_destination=None):
    if action not in ('run', 'verify', 'restore'):
        raise RecoveryError('invalid-action')
    if verification_level not in ('remote-payload', 'decrypted-owner-verify'):
        raise RecoveryError('invalid-verification-level')
    if approve_compatibility and (action != 'restore' or not apply or not approved_window
                                  or not re.fullmatch(r'[0-9a-f]{64}', approve_compatibility)):
        raise RecoveryError('compatibility-requires-approved-restore')
    relocating = restore_destination is not None or approve_destination is not None
    if relocating and (action != 'restore' or not apply or not approved_window
                       or restore_destination is None):
        raise RecoveryError('destination-requires-approved-restore')
    if relocating and (len(selected) != 1 or selected[0] != 'openviking-content'):
        raise RecoveryError('destination-requires-openviking-restore')
    declaration = plan(config, selected)
    if relocating and (len(declaration['jobs']) != 1
                       or declaration['jobs'][0].get('job_id') != 'openviking-content'
                       or declaration['jobs'][0].get('handler') != 'openviking-content'):
        raise RecoveryError('destination-requires-openviking-restore')
    if action in ('run', 'restore') and not (apply and approved_window):
        raise RecoveryError('apply-and-approved-window-required')
    if action == 'run' and not source_stopped:
        raise RecoveryError('source-stopped-required')
    if action in ('verify', 'restore') and (not run_id or len(selected) != 1):
        raise RecoveryError('one-job-and-run-id-required')
    if action == 'restore':
        target = absolute(target)
        # Owner requires a NONEXISTENT target, including rejecting empty dirs.
        if os.path.lexists(target):
            raise RecoveryError('restore-target-must-not-exist')
        private_directory(target.parent)
    state = private_directory(config['state_root'])
    if state == ROOT or state.is_relative_to(ROOT):
        raise RecoveryError('state-must-be-outside-source-checkout')
    previous = status(config, run_id) if action != 'run' else None
    receipt = {'schema': 'oc.ops-recovery-receipt/1', 'run_id': uuid.uuid4().hex,
               'source_run_id': run_id, 'action': action, 'started_at': now(),
               'ended_at': None, 'jobs': [], 'ok': False, 'status': 'running',
               'checkpoint': False, 'production_gate': 'blocked',
               'writers': 'paused-operator-assertion-manual-resume-required'
               if action == 'run' else 'not-managed-isolated-operation'}
    save(state, receipt)
    for recipe in declaration['jobs']:
        job_id = recipe.get('job_id')
        row = {k: recipe[k] for k in ('unit', 'required', 'coverage', 'exclusions') if k in recipe}
        for key in ('owner_entry_sha256', 'recipe_sha256'):
            if key in recipe:
                row[key] = recipe[key]
        row.update(job_id=job_id, status=recipe['status'], started_at=now(), ended_at=None,
                   owner=recipe.get('owner'),
                   restore_instruction='CLI restore --job --run-id --target (new isolated root); apply + approved-window',
                   exported=False, published=False, verified=False,
                   decrypted_verified=False, restored=False,
                   verification_level='none', failure_stage=None)
        receipt['jobs'].append(row)
        if recipe['status'] not in ('ready', 'partial'):
            row['ended_at'] = now()
            save(state, receipt)
            continue
        settings = config['jobs'][job_id]
        stage = 'preflight'
        try:
            with private_work(state) as work:
                commands = Commands(work, settings.get('timeout', 300))
                pub = settings.get('publication')
                if pub and pub.get('transport', 'file') == 'file':
                    remote = absolute(pub['remote'])
                    live = absolute(settings['root'])
                    if (remote == live or remote.is_relative_to(live) or live.is_relative_to(remote)
                            or remote == state or remote.is_relative_to(state) or state.is_relative_to(remote)):
                        raise RecoveryError('backup-remote-must-be-independent')
                if action == 'run':
                    lock_paths, sources = resources(settings, recipe, state)
                else:
                    # Do not touch live paths to validate/restore remote material.
                    _, sources_loader = trusted_handler(recipe['handler'])
                    sources = sources_loader(settings['sources'])
                    lock_paths = []
                current_identity = identity(config, settings, recipe, sources)
                pin = None
                if pub and pub.get('transport') == 'ssh':
                    pin, pin_hash = ssh_pin(config, pub)
                    current_identity['ssh_hostkey_sha256'] = pin_hash
                row['identity'] = current_identity
                # Freeze the validated declaration for every owner subprocess;
                # editing the original JSON cannot change selection mid-run.
                frozen_sources = work / 'sources.json'
                frozen_sources.write_text(json.dumps(sources))
                frozen_sources.chmod(0o600)
                owner_settings = {**settings, 'sources': str(frozen_sources),
                                  '_trusted_handler': recipe['handler']}
                # Internal relocation selectors can only originate below, even
                # for direct API callers that did not go through load_config().
                owner_settings.pop('_restore_destination', None)
                owner_settings.pop('_destination_approval', None)
                if action != 'run':
                    stage = 'identity'
                    old = previous_job(previous, job_id, current_identity, approval=approve_compatibility)
                    evidence, publication = old['owner_evidence'], old['publication']
                    row.update(owner_evidence=evidence, publication=publication,
                               capture_run_id=old['capture_run_id'], exported=True, published=True)
                    if approve_compatibility:
                        row['compatibility_approval_sha256'] = approve_compatibility
                    if relocating:
                        # Validate the old immutable sources/publication FIRST.
                        # Relocation is independent of compatibility approval and
                        # uses precisely the challenge enforced by the owner.
                        stage = 'destination-approval'
                        destination = load_openviking_destination(restore_destination)
                        challenge = openviking_destination_challenge(
                            sources, evidence['manifest_sha256'], destination)
                        row['restore_destination_sha256'] = fingerprint(destination)
                        if approve_destination != challenge:
                            error = RecoveryError('destination-approval-required')
                            error.destination_approval_sha256 = challenge
                            raise error
                        # Freeze the validated object, never forward the mutable
                        # operator path or rewrite the original source identity.
                        with DirectoryBoundary(work).open_dir() as fd:
                            atomic_replace_at(fd, 'destination.json',
                                              json.dumps(destination).encode(), mode=0o600)
                        owner_settings['_restore_destination'] = str(work / 'destination.json')
                        owner_settings['_destination_approval'] = challenge
                        row['destination_approval_sha256'] = challenge
                if pin is not None:
                    stage = 'ssh-preflight'
                    prepare_ssh(commands, config, pub, pin)
                lock_paths.append(state / (job_id + '.job.lock'))
                if action == 'restore':
                    lock_paths.append(target.parent / '.oc-recovery-restore.lock')
                    live = absolute(settings['root'])
                    if target == live or target.is_relative_to(live) or live.is_relative_to(target):
                        raise RecoveryError('restore-live-overlap')
                    if target.is_relative_to(state) or state.is_relative_to(target):
                        raise RecoveryError('restore-state-overlap')
                stage = 'lock'
                with maintenance_locks(lock_paths, timeout=min(5, settings.get('timeout', 300))):
                    bundle = work / 'bundle'
                    if action == 'run':
                        stage = 'export'
                        row['capture_started_at'] = now()
                        evidence = owner(commands, 'backup', owner_settings, bundle)
                        # Exit zero with no artifact is NEVER an export success.
                        if not (bundle / 'manifest.json').is_file():
                            raise RecoveryError('missing-owner-artifact')
                        stage = 'local-verify'
                        owner(commands, 'verify', owner_settings, bundle, manifest=evidence['manifest_sha256'])
                        row.update(exported=True, status='exported', owner_evidence=evidence,
                                   capture_run_id=receipt['run_id'],
                                   verification_level='local-checksum', capture_finished_at=now(),
                                   code_version=sources['code_version'],
                                   consistency='source-stopped-operator-assertion',
                                   uncovered=sources['uncovered'])
                        save(state, receipt)
                        # Retain private local bundle even when encryption/push fails.
                        retained = state / receipt['run_id']
                        retained.mkdir(mode=0o700, exist_ok=True)
                        os.rename(bundle, retained / job_id)
                        bundle = retained / job_id
                        if not pub:
                            row.update(status='partial', reason='publication-not-configured')
                            continue
                        stage = 'publish'
                        publication = payload.publish(commands, bundle, work, pub, key_file(config, pub),
                            receipt['run_id'] + '/' + job_id, manifest=evidence['manifest_sha256'],
                            verify_bundle=lambda frozen: owner(commands, 'verify', owner_settings, frozen,
                                                               manifest=evidence['manifest_sha256']))
                        row.update(published=True, status='published', publication=publication)
                        save(state, receipt)
                    stage = 'remote-retrieval'
                    downloaded = payload.retrieve(commands, work, pub, publication)
                    row.update(verified=True, status='verified', verification_level='remote-payload')
                    save(state, receipt)
                    if action == 'restore' or verification_level == 'decrypted-owner-verify':
                        stage = 'decrypt'
                        plain = work / 'restored.tar'
                        payload.crypt(commands, downloaded, plain, key_file(config, pub), decrypt=True)
                        if payload.digest(plain) != publication['plain_sha256']:
                            raise RecoveryError('decrypted-input-digest-mismatch')
                        stage = 'unpack'
                        bundle = work / 'decrypted-bundle'
                        payload.unpack(plain, bundle, pub['max_bytes'])
                        stage = 'decrypted-verify'
                        owner(commands, 'verify', owner_settings, bundle, manifest=evidence['manifest_sha256'])
                        row.update(decrypted_verified=True, verification_level='decrypted-owner-verify')
                    if action == 'restore':
                        stage = 'restore'
                        owner(commands, 'restore', owner_settings, bundle,
                              manifest=evidence['manifest_sha256'], target=target)
                        row.update(verification_level='isolated-owner-restore', restored=True,
                                   business_probes='owner-required-not-run')
                    if sources['uncovered']:
                        row.update(status='partial', reason='owner-uncovered-datasets')
        except (Exception, KeyboardInterrupt) as exc:
            row.update(status='failed', failure_stage=stage,
                       reason=str(exc) if isinstance(exc, RecoveryError) else 'operation-rejected',
                       error_type=type(exc).__name__)
            if getattr(exc, 'approval_sha256', None):
                row['required_compatibility_approval_sha256'] = exc.approval_sha256
            if getattr(exc, 'destination_approval_sha256', None):
                row['required_destination_approval_sha256'] = exc.destination_approval_sha256
            if isinstance(exc, KeyboardInterrupt) or (isinstance(exc, RecoveryError) and str(exc) == 'interrupted'):
                receipt['status'] = 'interrupted'
                break
        finally:
            row['ended_at'] = now()
            save(state, receipt)
    rows = receipt['jobs']
    failures = any(r['status'] in ('failed', 'partial', 'unsupported') or
                   (r['required'] and r['status'] != 'verified') for r in rows)
    receipt['ok'] = not failures and any(r['status'] == 'verified' for r in rows) and receipt['status'] != 'interrupted'
    if receipt['status'] != 'interrupted':
        receipt['status'] = 'success' if receipt['ok'] else ('partial' if any(r['exported'] for r in rows) else 'failed')
    receipt['ended_at'] = now()
    save(state, receipt)
    return receipt
