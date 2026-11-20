"""The macOS parent guard, exercised for real on any POSIX system.

The guard watches ``os.getppid()``, which behaves the same on Linux and macOS,
so the behaviour is tested here with real processes.  That the supervisor uses
it on macOS only is tested as a decision; nothing here ran on a Mac.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

from deployment.native import parent_guard
from deployment.native.services import ServiceSpec
from deployment.native.supervisor import _command

REPOSITORY = Path(__file__).resolve().parents[2]

# A stand-in supervisor: starts one guarded service in a new session, writes the
# guard's pid, then waits.  The service writes its own pid and stays alive.
SUPERVISOR = textwrap.dedent("""
    import os, subprocess, sys, time
    from deployment.native import parent_guard
    directory, service = sys.argv[1], sys.argv[2:]
    process = subprocess.Popen(list(parent_guard.wrap(service)), start_new_session=True)
    open(os.path.join(directory, "guard.pid"), "w").write(str(process.pid))
    code = process.wait() if os.environ.get("WAIT_FOR_GUARD") else time.sleep(600)
    open(os.path.join(directory, "guard.exit"), "w").write(str(code))
""")
SERVICE = textwrap.dedent("""
    import os, signal, sys, time
    directory, behaviour = sys.argv[1], sys.argv[2]
    if behaviour == "graceful":
        def leave(*_):
            open(os.path.join(directory, "service.stopped"), "w").write("clean")
            sys.exit(0)
        signal.signal(signal.SIGTERM, leave)
    elif behaviour == "stubborn":
        signal.signal(signal.SIGTERM, lambda *_: None)
    elif behaviour.startswith("exit:"):
        sys.exit(int(behaviour[5:]))
    open(os.path.join(directory, "service.pid"), "w").write(str(os.getpid()))
    time.sleep(600)
""")


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # A zombie still answers signal 0; it is not running.
    try:
        return Path(f"/proc/{pid}/stat").read_text().split(") ")[1][0] != "Z"
    except OSError:
        return True


def eventually(condition, seconds: float = 15.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return condition()


@unittest.skipIf(os.name == "nt", "the guard is a POSIX mechanism")
class ParentGuardProcessTest(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.started: list[int] = []
        self.addCleanup(self._end_everything)

    def _end_everything(self) -> None:
        for name in ("service.pid", "guard.pid"):
            try:
                os.kill(int((self.root / name).read_text()), signal.SIGKILL)
            except (OSError, ValueError):
                pass
        for pid in self.started:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass

    def supervise(self, behaviour: str, **environment: str) -> subprocess.Popen:
        process = subprocess.Popen(
            [sys.executable, "-c", SUPERVISOR, str(self.root), sys.executable, "-c", SERVICE, str(self.root), behaviour],
            cwd=REPOSITORY, env={**os.environ, "PYTHONPATH": str(REPOSITORY), **environment})
        self.started.append(process.pid)
        self.addCleanup(process.wait)
        return process

    def pid(self, name: str) -> int:
        path = self.root / name
        self.assertTrue(eventually(lambda: path.exists() and path.read_text().isdigit()), f"{name} never appeared")
        return int(path.read_text())

    def test_a_service_ends_when_its_supervisor_is_killed(self) -> None:
        supervisor = self.supervise("graceful")
        service, guard = self.pid("service.pid"), self.pid("guard.pid")
        self.assertTrue(alive(service) and alive(guard))
        supervisor.kill()
        supervisor.wait()
        self.assertTrue(eventually(lambda: not alive(service)), "the service outlived its supervisor")
        self.assertTrue(eventually(lambda: not alive(guard)), "the guard outlived its supervisor")
        self.assertEqual((self.root / "service.stopped").read_text(), "clean", "the service was not asked to stop first")

    def test_a_stop_from_the_supervisor_reaches_the_service_and_the_guard_reports_its_exit(self) -> None:
        self.supervise("graceful", WAIT_FOR_GUARD="1")
        service, guard = self.pid("service.pid"), self.pid("guard.pid")
        # What supervisor.terminate does on POSIX: one signal to the whole group.
        os.killpg(guard, signal.SIGTERM)
        self.assertTrue(eventually(lambda: (self.root / "guard.exit").exists()))
        self.assertEqual((self.root / "guard.exit").read_text(), "0")
        self.assertEqual((self.root / "service.stopped").read_text(), "clean")
        self.assertFalse(alive(service))

    def test_the_guard_passes_on_how_the_service_ended(self) -> None:
        self.supervise("exit:7", WAIT_FOR_GUARD="1")
        self.assertTrue(eventually(lambda: (self.root / "guard.exit").exists()))
        self.assertEqual((self.root / "guard.exit").read_text(), "7")

    def test_a_guard_outlasts_a_service_that_ignores_the_stop_until_the_group_is_killed(self) -> None:
        self.supervise("stubborn", WAIT_FOR_GUARD="1")
        service, guard = self.pid("service.pid"), self.pid("guard.pid")
        os.killpg(guard, signal.SIGTERM)
        time.sleep(1.0)
        self.assertTrue(alive(service) and alive(guard), "the guard must not report a stop that has not happened")
        os.killpg(guard, signal.SIGKILL)
        self.assertTrue(eventually(lambda: not alive(service) and not alive(guard)))


class ParentGuardDecisionTest(unittest.TestCase):
    def test_only_macos_services_are_started_under_the_guard(self) -> None:
        spec = ServiceSpec(name="oc-app", argv=("/runtime/python/bin/python3", "-m", "oc_app.hosts.service.main"),
                           cwd=Path("/runtime"), health_url="http://127.0.0.1:8787/health/live", depends_on=(), environment={})
        self.assertEqual(_command(spec, "linux"), spec.argv)
        self.assertEqual(_command(spec, "win32"), spec.argv)
        guarded = _command(spec, "darwin")
        self.assertEqual(guarded[:3], (sys.executable, "-m", "deployment.native.parent_guard"))
        self.assertEqual(guarded[3:5], (str(os.getpid()), "--"))
        self.assertEqual(guarded[5:], spec.argv)

    def test_a_stubborn_service_is_ended_after_the_grace_period(self) -> None:
        events: list[str] = []

        class Child:
            returncode = None

            def poll(self):
                return self.returncode

            def terminate(self):
                events.append("terminate")

            def wait(self, timeout=None):
                if timeout is not None:
                    raise subprocess.TimeoutExpired("service", timeout)
                self.returncode = -signal.SIGKILL
                return self.returncode

            def kill(self):
                events.append("kill")

        status = parent_guard.watch(Child(), 100, parent=lambda: 1, sleep=lambda _: None, grace=0.01)
        self.assertEqual(events, ["terminate", "kill"])
        self.assertEqual(status, 128 + signal.SIGKILL)

    def test_malformed_invocations_start_nothing(self) -> None:
        for argv in (["guard"], ["guard", "12", "x", "true"], ["guard", "zero", "--", "true"], ["guard", "0", "--", "true"]):
            self.assertEqual(parent_guard.main(argv), 64)
        # A guard whose supervisor is already gone starts nothing and leaves quietly.
        self.assertEqual(parent_guard.main(["guard", "999999999", "--", sys.executable, "-c", "raise SystemExit(9)"]), 0)


if __name__ == "__main__":
    unittest.main()
