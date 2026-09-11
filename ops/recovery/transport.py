"""Explicit file OR SSH publication policy; no discovery or ambient credentials."""
import base64
import hashlib
from pathlib import Path
import re

from ops.recovery.process import RecoveryError


REFERENCE = re.compile(r'[a-z0-9][a-z0-9-]{0,63}')
# Deliberately narrow SSH URL grammar. No percent escapes, credentials, queries,
# fragments, IPv6/scp shorthand or shell metacharacters. Add formats only with tests.
URL = re.compile(r'ssh://(?P<user>[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,63})@'
                 r'(?P<host>[a-zA-Z0-9][a-zA-Z0-9.-]{0,252})'
                 r'(?::(?P<port>[1-9][0-9]{0,4}))?'
                 r'(?P<repo>/[a-zA-Z0-9_./-]+)')


def ssh_address(value):
    match = URL.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise RecoveryError('invalid-ssh-remote')
    result = match.groupdict()
    result['host'] = result['host'].lower()
    result['port'] = int(result['port'] or 22)
    if (result['port'] > 65535 or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]*[a-z0-9])?', label)
                                    for label in result['host'].split('.'))
            or any(part in ('', '.', '..') for part in result['repo'][1:].split('/'))):
        raise RecoveryError('invalid-ssh-remote')
    return result


def validate(config):
    kind = config.get('transport', 'file')
    if kind not in ('file', 'ssh'):
        raise RecoveryError('transport-unsupported')
    if set(config) - {'transport', 'remote', 'key_ref', 'lfs', 'max_bytes', 'ssh'}:
        raise RecoveryError('invalid-publication-config')
    if kind == 'file':
        if 'ssh' in config:
            raise RecoveryError('invalid-publication-config')
        path = Path(config['remote'])
        if not path.is_absolute() or '..' in path.parts:
            raise RecoveryError('local-bare-remote-required')
        return None
    address = ssh_address(config['remote'])
    ssh = config.get('ssh', {})
    if (set(ssh) != {'identity_ref', 'known_hosts_ref'}
            or any(not isinstance(v, str) or not REFERENCE.fullmatch(v) for v in ssh.values())):
        raise RecoveryError('invalid-ssh-config')
    return address


def pin_digest(data, address):
    """Exactly one pinned host/key, no wildcard, CA, include or discovery."""
    try:
        fields = data.decode('ascii').strip().split()
        host = address['host'] if address['port'] == 22 else f"[{address['host']}]:{address['port']}"
        if (len(fields) != 3 or fields[0] != host or fields[1] not in (
                'ssh-ed25519', 'ssh-rsa', 'ecdsa-sha2-nistp256',
                'ecdsa-sha2-nistp384', 'ecdsa-sha2-nistp521')):
            raise ValueError()
        if not base64.b64decode(fields[2], validate=True):
            raise ValueError()
    except (ValueError, UnicodeError):
        raise RecoveryError('invalid-pinned-known-hosts') from None
    return hashlib.sha256(data).hexdigest()