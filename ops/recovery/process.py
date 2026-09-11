"""No shell, no inherited credentials/config, bounded output and process groups."""
from contextlib import suppress
import ctypes
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time


class RecoveryError(RuntimeError):
    """Only static reason codes may cross the CLI boundary."""


def environment(home):
    return {"PATH": "/usr/bin:/bin", "HOME": str(home), "LANG": "C.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1", "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0",
            "GIT_PAGER": "cat", "GIT_LFS_SKIP_SMUDGE": "1",
            "GIT_ALLOW_PROTOCOL": "file", "GIT_CONFIG_COUNT": "0"}


class Commands:
    def __init__(self, home, timeout):
        self.home = Path(home)
        self.deadline = time.monotonic() + timeout
        self.ssh_client = None

    def run(self, argv, *, cwd=None, output=None, transport='file'):
        if (not isinstance(argv, (list, tuple)) or not argv
                or not all(isinstance(x, str) and '\0' not in x for x in argv)):
            raise RecoveryError("invalid-trusted-argv")
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise RecoveryError("timeout")
        env = environment(self.home)
        if transport == 'ssh':
            if self.ssh_client is None or argv[0] != 'git':
                raise RecoveryError('ssh-not-configured')
            env.update(GIT_ALLOW_PROTOCOL='ssh', GIT_SSH=str(self.ssh_client), GIT_SSH_VARIANT='ssh')
        elif transport != 'file':
            raise RecoveryError('transport-unsupported')
        # Adopt grandchildren so killing the group also reaps orphaned wrappers.
        # Trusted owners must not daemonize/setsid; production escapees need cgroups.
        if ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) != 0:
            raise RecoveryError("subreaper-unavailable")
        with tempfile.TemporaryFile(dir=self.home) as capture:
            proc = subprocess.Popen(argv, cwd=cwd, env=env,
                                    stdin=subprocess.DEVNULL, stdout=output or capture,
                                    stderr=subprocess.DEVNULL, start_new_session=True,
                                    umask=0o077)
            try:
                code = proc.wait(timeout=remaining)
                if code:
                    raise RecoveryError("command-failed")
                if output is None:
                    if capture.tell() > 1024 * 1024:
                        raise RecoveryError("owner-output-too-large")
                    capture.seek(0)
                    return capture.read()
                return b""
            except subprocess.TimeoutExpired:
                raise RecoveryError("timeout") from None
            finally:
                # Always kill residual children, including on success or SIGINT.
                with suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
                while True:
                    try:
                        os.waitpid(-proc.pid, 0)
                    except ChildProcessError:
                        break


def interrupted(signum, frame):
    raise RecoveryError("interrupted")