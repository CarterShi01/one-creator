"""Asking OC only when it may have something (ADR 0173): wake signals, listener, cadence."""

from __future__ import annotations

import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from oc_hosting.config import Config
from oc_hosting.driver import FALLBACK_CLAIM, OC_UNREACHABLE, Driver
from oc_hosting.http import HttpError
from oc_hosting.wake import WakeListener, WakeSignals

from fakes import Clock, FakeEngine, FakeLeases


class FakeStream:
    def __init__(self, lines: list[str]) -> None:
        self.lines = [line.encode("utf-8") + b"\n" for line in lines]
        self.closed = False

    def __iter__(self):
        return iter(self.lines)

    def close(self) -> None:
        self.closed = True


class Opener:
    """Answers each connection attempt from a script: a stream or an HttpError."""

    def __init__(self, *outcomes) -> None:
        self.outcomes, self.urls = list(outcomes), []

    def __call__(self, url, *, headers, timeout):
        self.urls.append((url, headers))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def wake(reason: str, identity: str, sequence: int = 1) -> list[str]:
    return ["event: wake", f'data: {{"reason":"{reason}","id":"{identity}","sequence":{sequence}}}', ""]


READY = ["event: ready", 'data: {"sequence":0}', ""]


class DriverFixture(unittest.TestCase):
    def setUp(self) -> None:
        disk = patch("oc_hosting.driver.shutil.disk_usage",
                     return_value=SimpleNamespace(free=20 * 1024**3))
        disk.start()
        self.addCleanup(disk.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = Path(self.tmp.name) / "demo"
        folder.mkdir()
        self.config = Config(oc_url="https://oc.example.test", machine_label="box", agents=[],
                             projects={"demo": str(folder)})
        self.oc, self.engine, self.clock = FakeLeases(), FakeEngine(), Clock()
        self.signals = WakeSignals()
        self.states: list[tuple] = []
        self.driver = Driver(
            self.config, self.engine, {"claude": self.oc.client("claude")}, clock=self.clock,
            wall_clock=self.clock, worktree_root=Path(self.tmp.name) / "worktrees",
            on_state=lambda state, reason: self.states.append((state, reason)),
            wake=self.signals,
        )

    def tick(self, seconds: float = 5) -> None:
        self.clock.advance(seconds)
        self.driver.tick()

    def calls(self, kind: str) -> int:
        found = sum(1 for call in self.oc.calls if call[0] == kind)
        self.oc.calls.clear()
        return found


class DriverCadenceTest(DriverFixture):
    def test_live_stream_asks_for_work_only_when_woken_or_at_the_fallback(self) -> None:
        self.signals.connected()  # a (re)opened stream fetches once
        self.tick()
        self.assertEqual(self.calls("next"), 1)
        for _ in range(120):  # ten idle minutes
            self.tick()
        self.assertEqual(self.calls("next"), 0)
        self.clock.advance(FALLBACK_CLAIM)
        self.tick()
        self.assertEqual(self.calls("next"), 1)  # the fallback ask
        self.oc.add_task()
        self.signals.wake("work", "1")
        self.tick()
        self.assertEqual(self.calls("next"), 1)
        self.assertEqual(len(self.driver.state.holds), 1)

    def test_without_a_live_stream_hosting_polls_as_before(self) -> None:
        self.signals.absent()
        for _ in range(12):  # one minute at the 5 s tick, 10 s claim interval
            self.tick()
        self.assertEqual(self.calls("next"), 6)
        self.assertNotIn(("degraded", OC_UNREACHABLE), self.states)

    def test_a_freed_slot_asks_again_at_once(self) -> None:
        self.signals.connected()
        self.oc.add_task()
        self.tick()
        hold = self.driver.state.holds[0]
        self.calls("next")
        self.oc.lease(hold.token)["state"] = "released"  # e.g. the person stopped it
        self.signals.wake("lease", hold.task_id)
        self.tick()  # sees the end, frees the slot
        self.tick()
        self.assertEqual(self.calls("next"), 1)

    def test_lease_is_read_at_the_renewal_pace_or_when_woken(self) -> None:
        self.signals.connected()
        self.oc.add_task()
        self.tick()
        hold = self.driver.state.holds[0]
        self.engine.work(hold.session)
        self.tick()  # the first read after claiming
        self.calls("check")
        for _ in range(20):  # 100 s while the session works
            self.engine.work(hold.session)
            self.tick()
        self.assertEqual(self.calls("check"), 0)
        self.tick(60)  # past half the 300 s report interval
        self.assertEqual(self.calls("check"), 1)
        self.oc.lease(hold.token)["control"] = {"desired": "stop", "note": "", "revision": 1}
        self.signals.wake("lease", hold.task_id)
        self.tick()
        self.assertEqual(self.calls("check"), 1)

    def test_a_turn_end_is_decided_on_fresh_lease_facts(self) -> None:
        self.signals.connected()
        self.oc.add_task()
        self.tick()
        hold = self.driver.state.holds[0]
        self.tick()
        self.calls("check")
        self.engine.finish_turn(hold.session)
        self.tick(20)
        self.assertGreaterEqual(self.calls("check"), 1)

    def test_the_next_schedule_time_is_kept_locally(self) -> None:
        self.signals.connected()
        due = datetime.fromtimestamp(self.clock.now + 600, timezone.utc).isoformat()
        client = self.driver.clients["claude"]
        original = client.next_task
        client.next_task = lambda slot: {**original(slot), "next_due_at": due}
        self.tick()
        self.calls("next")
        self.tick(590)
        self.assertEqual(self.calls("next"), 0)
        self.tick(15)
        self.assertEqual(self.calls("next"), 1)


class ListenerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.signals = WakeSignals()
        self.stop = threading.Event()

    def listener(self, opener: Opener) -> WakeListener:
        return WakeListener("https://oc.example.test", "machine-token", "machine://box",
                            self.signals, opener=opener)

    def test_frames_become_signals_and_the_url_names_the_machine(self) -> None:
        opener = Opener(FakeStream(READY + wake("work", "7") + wake("lease", "9", 2)))
        self.assertEqual(self.listener(opener).listen_once(self.stop), "dropped")
        url, headers = opener.urls[0]
        self.assertEqual(url, "https://oc.example.test/v1/work/hosting/wake?machine=machine%3A%2F%2Fbox")
        self.assertEqual(headers["Authorization"], "Bearer machine-token")
        self.assertTrue(self.signals.take_work())
        self.assertEqual(self.signals.take_leases(), ({"9"}, True))
        self.assertFalse(self.signals.live)  # the stream ended

    def test_an_absent_endpoint_means_polling_not_trouble(self) -> None:
        for status in (404, 405):
            self.assertEqual(self.listener(Opener(HttpError("x", status=status))).listen_once(self.stop),
                             "absent")
            self.assertFalse(self.signals.live)
            self.assertFalse(self.signals.unreachable)

    def test_a_server_error_retries_without_claiming_unreachable(self) -> None:
        self.assertEqual(self.listener(Opener(HttpError("x", status=503))).listen_once(self.stop),
                         "retry")
        self.assertFalse(self.signals.unreachable)


class PauseTest(unittest.TestCase):
    def test_a_wake_or_stop_ends_the_pause_between_ticks(self) -> None:
        import time
        signals, stop = WakeSignals(), threading.Event()
        threading.Timer(0.05, lambda: signals.wake("work", "1")).start()
        started = time.monotonic()
        signals.wait(5, stop)
        self.assertLess(time.monotonic() - started, 1)
        threading.Timer(0.05, stop.set).start()
        started = time.monotonic()
        signals.wait(5, stop)
        self.assertLess(time.monotonic() - started, 1)


class UnreachableTest(DriverFixture):
    """The 这台电脑 card learns of an unreachable OC from the stream, promptly."""

    def test_a_drop_shows_unreachable_after_one_failed_reconnect_and_reconnecting_clears_it(self) -> None:
        opener = Opener(FakeStream(READY), HttpError("unreachable (ConnectionRefusedError)"),
                        FakeStream(READY))
        listener = WakeListener("https://oc.example.test", "t", "machine://box", self.signals,
                                opener=opener)
        stop = threading.Event()
        self.assertEqual(listener.listen_once(stop), "dropped")  # a transient drop ...
        self.tick()
        self.assertNotIn(("degraded", OC_UNREACHABLE), self.states)  # ... is not shown
        self.assertEqual(listener.listen_once(stop), "failed")  # the first reconnect fails
        self.tick()
        self.assertEqual(self.driver.condition(), ("degraded", OC_UNREACHABLE))
        self.assertEqual(listener.listen_once(stop), "dropped")  # reconnected (then ended)
        self.assertFalse(self.signals.unreachable)
        self.assertNotEqual(self.driver.condition(), ("degraded", OC_UNREACHABLE))

    def test_any_successful_call_clears_unreachable(self) -> None:
        self.tick()  # registered, ready
        self.signals.failed()
        self.assertEqual(self.driver.condition(), ("degraded", OC_UNREACHABLE))
        self.tick(10)  # not live: polls, and next-task succeeds
        self.assertFalse(self.signals.unreachable)

    def test_an_old_server_shows_no_degraded_state_and_keeps_polling(self) -> None:
        listener = WakeListener("https://oc.example.test", "t", "machine://box", self.signals,
                                opener=Opener(HttpError("HTTP 404", status=404)))
        self.assertEqual(listener.listen_once(threading.Event()), "absent")
        for _ in range(4):
            self.tick()
        self.assertEqual(self.calls("next"), 2)
        self.assertNotIn(("degraded", OC_UNREACHABLE), self.states)
        self.assertEqual(self.driver.condition(), ("ready", None))


if __name__ == "__main__":
    unittest.main()
