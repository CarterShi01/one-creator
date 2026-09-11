"""Encrypted OC bundles in a separate private Git worktree; never live durable Git.

Reuses backup_git's one-way/no-force + remote-ref-equality contract, not its
live-tree add -A, scanner exceptions, ambient config or unredacted subprocesses.
Private local bare or explicitly configured pinned SSH remotes; HTTPS/LFS unsupported.
"""
import hashlib
import os
from pathlib import Path
import re
import shutil
import tarfile

from ops.recovery.process import RecoveryError
from ops.recovery import transport
from storage.adapters.filesystem import DirectoryBoundary


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def git(commands, root, *args, output=None, network='file'):
    return commands.run(['git', '--no-pager', '-c', 'core.hooksPath=/dev/null',
                         '-c', 'commit.gpgsign=false', '-c', 'protocol.allow=never',
                         '-c', 'protocol.' + network + '.allow=always',
                         '-C', str(root), *args], output=output, transport=network).decode().strip()


def check_publication(config):
    if config.get('lfs', False):
        raise RecoveryError('lfs-unsupported')
    address = transport.validate(config)
    if address:
        return f"ssh://{address['user']}@{address['host']}:{address['port']}{address['repo']}"
    remote = Path(config['remote'])
    if not remote.is_absolute() or not remote.is_dir() or remote.is_symlink():
        raise RecoveryError('local-bare-remote-required')
    with DirectoryBoundary(remote).open_dir() as fd:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise RecoveryError('private-bare-remote-required')
    # Default local adapter never enables SSH or remote helpers.
    return remote


def crypt(commands, source, target, key_file, *, decrypt=False):
    if shutil.which('gpg', path='/usr/bin:/bin') is None:
        raise RecoveryError('gpg-not-configured')
    home = commands.home / 'gnupg'
    home.mkdir(mode=0o700, exist_ok=True)
    commands.run(['gpg', '--no-options', '--homedir', str(home), '--batch', '--yes', '--no-autostart',
                  '--no-symkey-cache', '--pinentry-mode', 'loopback',
                  '--passphrase-file', str(key_file), '--output', str(target),
                  *(['--decrypt'] if decrypt else ['--symmetric', '--cipher-algo', 'AES256',
                                                   '--s2k-count', '65011712']),
                  str(source)])
    if not target.is_file() or target.stat().st_size == 0:
        raise RecoveryError('missing-encrypted-payload')
    target.chmod(0o600)


def archive(bundle, destination, quota):
    # Bundle was owner-verified. No links/devices or implicit traversal outside it.
    total = 0
    with tarfile.open(destination, 'w') as tar:
        for path in sorted(bundle.rglob('*')):
            if path.is_symlink() or not (path.is_file() or path.is_dir()):
                raise RecoveryError('unsafe-bundle-member')
            if path.is_file():
                total += path.stat().st_size
                if total > quota:
                    raise RecoveryError('quota-exceeded')
            tar.add(path, arcname=path.relative_to(bundle).as_posix(), recursive=False)


def unpack(source, target, quota):
    total = 0
    with tarfile.open(source, 'r') as tar:
        members = []
        names = set()
        for member in tar:
            path = Path(member.name)
            if (not (member.isfile() or member.isdir()) or path.is_absolute()
                    or '..' in path.parts or member.name in names):
                raise RecoveryError('unsafe-archive')
            names.add(member.name)
            total += member.size
            if total > quota or len(names) > 100000:
                raise RecoveryError('quota-exceeded')
            members.append(member)
        target.mkdir(mode=0o700)
        def owner_modes(member, destination):
            # data_filter prevents traversal/links but discards directory modes;
            # OC manifests authenticate those modes. Preserve only POSIX rwx.
            filtered = tarfile.data_filter(member, destination)
            return filtered.replace(mode=member.mode & 0o777)
        tar.extractall(target, members=members, filter=owner_modes)


def create_ref(commands, work, remote, ref, *, network):
    if git(commands, work, 'ls-remote', str(remote), ref, network=network):
        raise RecoveryError('remote-ref-already-exists')
    # Empty expected old OID is a create-only CAS, NOT unconditional force.
    # A racing existing ref (even a fast-forward ancestor) must never be replaced.
    result = git(commands, work, 'push', '--porcelain', '--force-with-lease=' + ref + ':',
                 str(remote), 'HEAD:' + ref, network=network)
    if not any(line.startswith('*\t') for line in result.splitlines()):
        # Git treats a same-OID race as "up to date" even with an empty lease;
        # that is not a newly created ref and must not be reported as publication.
        raise RecoveryError('remote-ref-not-created')


def publish(commands, bundle, directory, config, key_file, run_id, *, manifest, verify_bundle):
    remote = check_publication(config)
    network = config.get('transport', 'file')
    quota = config['max_bytes']
    if not re.fullmatch(r'[0-9a-f]{32}/[a-z0-9-]+', run_id):
        raise RecoveryError('invalid-publication-id')
    plain = directory / 'bundle.tar'
    encrypted = directory / 'payload.gpg'
    archive(bundle, plain, quota)
    # Authenticate the EXACT tar input, not a mutable tree verified earlier.
    # The owner verifies an isolated unpack, using its existing trusted manifest.
    plain_hash = digest(plain)
    try:
        frozen = directory / 'frozen-bundle'
        unpack(plain, frozen, quota)
        verify_bundle(frozen)
        if digest(plain) != plain_hash:
            raise RecoveryError('publication-input-changed')
        crypt(commands, plain, encrypted, key_file)
        if digest(plain) != plain_hash:
            raise RecoveryError('publication-input-changed')
    finally:
        plain.unlink(missing_ok=True)
    if encrypted.stat().st_size > quota:
        raise RecoveryError('quota-exceeded')
    work = directory / 'publish'
    work.mkdir(mode=0o700)
    git(commands, work, 'init', '-q', '--template=')
    if network == 'file' and git(commands, remote, 'rev-parse', '--is-bare-repository') != 'true':
        raise RecoveryError('local-bare-remote-required')
    shutil.copyfile(encrypted, work / 'payload.gpg')
    (work / 'payload.gpg').chmod(0o600)
    git(commands, work, 'add', '--', 'payload.gpg')
    git(commands, work, '-c', 'user.name=cartarshi', '-c',
        'user.email=cartarshi@users.noreply.github.com', 'commit', '-q', '-m',
        'Encrypted recovery payload ' + run_id)
    head = git(commands, work, 'rev-parse', 'HEAD')
    ref = 'refs/heads/recovery/' + run_id
    create_ref(commands, work, remote, ref, network=network)
    remote_head = git(commands, work, 'ls-remote', str(remote), ref, network=network).split()
    if not remote_head or remote_head[0] != head:
        raise RecoveryError('remote-ref-mismatch')
    return {'head': head, 'ref': ref, 'sha256': digest(encrypted),
            'bytes': encrypted.stat().st_size, 'key_ref': config['key_ref'],
            'manifest_sha256': manifest, 'plain_sha256': plain_hash,
            'format': 'gpg-symmetric-aes256', 'git_objects': 'ordinary'}


def retrieve(commands, directory, config, evidence):
    remote = check_publication(config)
    network = config.get('transport', 'file')
    if (not re.fullmatch(r'[0-9a-f]{40}', evidence['head'])
            or not re.fullmatch(r'[0-9a-f]{64}', evidence['sha256'])
            or not re.fullmatch(r'refs/heads/recovery/[0-9a-f]{32}/[a-z0-9-]+', evidence['ref'])):
        raise RecoveryError('invalid-payload-evidence')
    clone = directory / 'fetched'
    # --no-local deliberately transfers objects; no hardlinks/shared object store.
    git(commands, directory, 'clone', '-q', '--template=', '--no-local', '--no-checkout',
        '--single-branch', '--branch', evidence['ref'].removeprefix('refs/heads/'),
        '--', str(remote), str(clone), network=network)
    if git(commands, clone, 'rev-parse', 'HEAD') != evidence['head']:
        raise RecoveryError('remote-ref-mismatch')
    size = int(git(commands, clone, 'cat-file', '-s', evidence['head'] + ':payload.gpg'))
    if size != evidence['bytes'] or size > config['max_bytes']:
        raise RecoveryError('payload-size-mismatch')
    target = directory / 'retrieved.gpg'
    with target.open('xb') as stream:
        git(commands, clone, 'show', evidence['head'] + ':payload.gpg', output=stream)
    target.chmod(0o600)
    if digest(target) != evidence['sha256']:
        raise RecoveryError('remote-payload-digest-mismatch')
    return target