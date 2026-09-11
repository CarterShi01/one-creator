#!/usr/bin/python3 -I
"""Private GIT_SSH trampoline: strict Git argv -> execve OpenSSH, never a shell.

Copied beside a frozen private policy by the trusted orchestrator. Standalone
stdlib only so neither PYTHONPATH nor repository imports control SSH execution.
"""
import json
import os
from pathlib import Path
import sys


def main():
    home = Path(__file__).absolute().parent
    with (home / 'ssh-policy.json').open() as stream:
        policy = json.load(stream)
    args = sys.argv[1:]
    port = '22'
    while args and args[0].startswith('-'):
        flag = args.pop(0)
        if not args:
            return 126
        value = args.pop(0)
        if flag == '-p' and value == str(policy['port']):
            port = value
        elif flag == '-o' and value == 'SendEnv=GIT_PROTOCOL':
            pass  # Do not forward environment; protocol v0 is sufficient.
        else:
            return 126
    if (len(args) != 2 or args[0] != policy['user'] + '@' + policy['host']
            or port != str(policy['port']) or args[1] not in (
                "git-upload-pack '" + policy['repo'] + "'",
                "git-receive-pack '" + policy['repo'] + "'")):
        return 126
    options = [
        'StrictHostKeyChecking=yes', 'BatchMode=yes', 'IdentitiesOnly=yes',
        'IdentityAgent=none', 'CertificateFile=none', 'AddKeysToAgent=no',
        'PreferredAuthentications=publickey', 'PasswordAuthentication=no',
        'KbdInteractiveAuthentication=no', 'GSSAPIAuthentication=no',
        'HostbasedAuthentication=no', 'NumberOfPasswordPrompts=0',
        'GlobalKnownHostsFile=/dev/null', 'VerifyHostKeyDNS=no', 'UpdateHostKeys=no',
        'UserKnownHostsFile=' + str(home / 'ssh-known-hosts'),
        'IdentityFile=' + str(home / 'ssh-identity'),
        'ForwardAgent=no', 'ForwardX11=no', 'ClearAllForwardings=yes', 'Tunnel=no',
        'ProxyCommand=none', 'ProxyJump=none', 'PermitLocalCommand=no',
        'ControlMaster=no', 'ControlPath=none', 'ControlPersist=no',
        'RequestTTY=no', 'RemoteCommand=none', 'CanonicalizeHostname=no',
        'ConnectionAttempts=1', 'ConnectTimeout=15', 'LogLevel=ERROR',
    ]
    argv = ['/usr/bin/ssh', '-F', '/dev/null', '-T', '-p', port]
    for option in options:
        argv.extend(('-o', option))
    argv.extend(('--', *args))
    os.execve(argv[0], argv, {'PATH': '/usr/bin:/bin', 'HOME': str(home), 'LANG': 'C.UTF-8'})


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception:
        raise SystemExit(126) from None