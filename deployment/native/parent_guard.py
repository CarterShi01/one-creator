"""macOS: a service never outlives the supervisor that started it.

Linux ties a service to its supervisor with ``PR_SET_PDEATHSIG`` and Windows
with a Job Object (:mod:`deployment.native.winjob`).  macOS has neither, so the
supervisor starts each service through this module instead::

    python -m deployment.native.parent_guard <supervisor-pid> -- <command> ...

The guard runs the command as its own child, in the session and process group
the supervisor gave it, and watches its parent.  When the supervisor is gone —
however it went — the service is asked to stop, then ended.  A stop requested
by the supervisor reaches the service directly (the supervisor signals the
whole group); the guard only waits and passes the exit status on, so the
supervisor still sees how the service itself ended.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Sequence

POLL_SECONDS = 0.5
GRACE_SECONDS = 20.0


def exit_status(returncode: int) -> int:
    """A shell-style status: 128 + the signal number for a signalled child."""
    return returncode if returncode >= 0 else 128 - returncode


def watch(
    child: subprocess.Popen,
    supervisor: int,
    *,
    parent: Callable[[], int] = os.getppid,
    sleep: Callable[[float], None] = time.sleep,
    poll: float = POLL_SECONDS,
    grace: float = GRACE_SECONDS,
) -> int:
    """Wait for the child; end it if the supervisor disappears first."""
    while child.poll() is None:
        if parent() != supervisor:
            child.terminate()
            try:
                child.wait(timeout=grace)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            break
        sleep(poll)
    return exit_status(child.returncode)


def wrap(argv: Sequence[str], *, python: str | None = None, supervisor: int | None = None) -> tuple[str, ...]:
    """The command that runs ``argv`` under a guard tied to this process."""
    return (python or sys.executable, "-m", "deployment.native.parent_guard",
            str(supervisor if supervisor is not None else os.getpid()), "--", *argv)


def main(argv: Sequence[str]) -> int:
    if len(argv) < 4 or argv[2] != "--" or not argv[1].isdigit() or int(argv[1]) < 1:
        print("usage: python -m deployment.native.parent_guard <supervisor-pid> -- <command> ...", file=sys.stderr)
        return 64
    supervisor = int(argv[1])
    if os.getppid() != supervisor:
        # The supervisor died between starting the guard and this line.
        return 0
    # The supervisor's stop signal goes to the whole group, so the service has
    # it already; the guard must outlast the service to report how it ended.
    for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(number, lambda *_: None)
    child = subprocess.Popen(list(argv[3:]))  # noqa: S603 - the supervisor's own command
    return watch(child, supervisor)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
