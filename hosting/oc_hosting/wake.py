"""Hear from OC when there is something to fetch (ADR 0173).

This computer keeps one connection to ``/v1/work/hosting/wake`` that it opened
itself. OC sends only a reason (``work``, ``dispatch``, ``lease``) and an id;
the driver then fetches through the lease Tools as before. The listener knows
nothing about Tasks or sessions: it only turns the stream into :class:`WakeSignals`.

- A dropped stream is reopened at once; only a reconnect that fails at the
  network level marks OC unreachable, and the next success clears it.
- A server without the endpoint (404/405) is not a failure: the driver keeps
  its old polling cadence and the listener looks again much later.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable
from urllib.parse import quote

from .http import HttpError, open_stream

log = logging.getLogger("oc_hosting.wake")
PATH = "/v1/work/hosting/wake"
#: How long an old server is left alone before looking for the endpoint again.
ABSENT_RETRY = 1800.0
#: How soon a refused connection (not registered yet, credential trouble) is tried again.
REFUSED_RETRY = 300.0
#: Backoff between failed reconnects, in seconds.
BACKOFF = (1.0, 2.0, 5.0, 10.0, 30.0, 60.0)
#: The first reconnect after a drop comes this soon.
RECONNECT = 1.0


class WakeSignals:
    """What the listener tells the driver; thread-safe, read and cleared by the driver."""

    CONNECTING, CONNECTED, ABSENT = "connecting", "connected", "absent"

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._mode = self.CONNECTING
        self._unreachable = False
        self._work = False
        self._leases: set[str] = set()
        self._refresh = False
        self._arrived = threading.Event()

    # -------------------------------------------------- listener side
    def connected(self) -> None:
        """A (re)opened stream: anything may have changed meanwhile, so fetch once."""

        with self._lock:
            self._mode, self._unreachable = self.CONNECTED, False
            self._work = self._refresh = True
        self._arrived.set()

    def dropped(self) -> None:
        with self._lock:
            self._mode = self.CONNECTING

    def failed(self) -> None:
        """A reconnect failed at the network level: OC looks unreachable."""

        with self._lock:
            self._mode, self._unreachable = self.CONNECTING, True

    def absent(self) -> None:
        with self._lock:
            self._mode, self._unreachable = self.ABSENT, False

    def wake(self, reason: str, identity: str) -> None:
        with self._lock:
            if reason in {"work", "dispatch"}:
                self._work = True
            elif reason == "lease" and identity:
                self._leases.add(identity)
        self._arrived.set()

    # ---------------------------------------------------- driver side
    def wait(self, timeout: float, stop: threading.Event) -> None:
        """Sleep up to *timeout*, returning early when a wake arrives or *stop* is set."""

        deadline = time.monotonic() + timeout
        while not stop.is_set():
            left = deadline - time.monotonic()
            if left <= 0 or self._arrived.wait(min(left, 0.25)):
                break
        self._arrived.clear()

    @property
    def live(self) -> bool:
        """Whether wakes arrive now; otherwise the driver polls as before."""

        with self._lock:
            return self._mode == self.CONNECTED

    @property
    def unreachable(self) -> bool:
        with self._lock:
            return self._unreachable

    def reachable(self) -> None:
        """Any successful call to OC proves it reachable."""

        with self._lock:
            self._unreachable = False

    def take_work(self) -> bool:
        with self._lock:
            pending, self._work = self._work, False
            return pending

    def take_leases(self) -> tuple[set[str], bool]:
        """Task ids whose lease changed, and whether every held lease should be re-read."""

        with self._lock:
            leases, refresh = self._leases, self._refresh
            self._leases, self._refresh = set(), False
            return leases, refresh


class WakeListener:
    """Keep the wake stream open on a daemon thread until *stop* is set."""

    def __init__(self, oc_url: str, token: str, machine: str, signals: WakeSignals, *,
                 opener: Callable[..., object] = open_stream, read_timeout: float = 45.0) -> None:
        self.url = f"{oc_url.rstrip('/')}{PATH}?machine={quote(machine, safe='')}"
        self.token = token
        self.signals = signals
        self.opener = opener
        self.read_timeout = read_timeout

    def start(self, stop: threading.Event) -> threading.Thread:
        thread = threading.Thread(target=self.run, args=(stop,), name="oc-hosting-wake",
                                  daemon=True)
        thread.start()
        return thread

    def run(self, stop: threading.Event) -> None:
        failures = 0
        while not stop.is_set():
            outcome = self.listen_once(stop)
            if outcome in {"absent", "refused"}:
                failures = 0
                stop.wait(ABSENT_RETRY if outcome == "absent" else REFUSED_RETRY)
            elif outcome == "dropped":
                failures = 0
                stop.wait(RECONNECT)
            else:  # failed or retry
                stop.wait(BACKOFF[min(failures, len(BACKOFF) - 1)])
                failures += 1

    def listen_once(self, stop: threading.Event) -> str:
        """Hold one connection: ``dropped`` after it ended, else ``failed``, ``retry``,
        ``refused`` or ``absent``."""

        try:
            stream = self.opener(self.url, headers={"Authorization": "Bearer " + self.token},
                                 timeout=self.read_timeout)
        except HttpError as error:
            if error.status in {404, 405}:
                log.info("OC 没有唤醒通道，按原来的节奏询问")
                self.signals.absent()
                return "absent"
            if error.status is None:
                log.warning("连不上 OC 的唤醒通道：%s", error)
                self.signals.failed()
                return "failed"
            if error.status >= 500:
                # OC answered but could not serve the stream now: poll meanwhile, retry soon.
                log.warning("OC 的唤醒通道暂不可用：%s", error)
                self.signals.dropped()
                return "retry"
            # Refused (401/403): not a network failure. Poll as before and look again
            # later; the lease Tools report a credential problem themselves.
            log.warning("OC 拒绝了唤醒通道：%s", error)
            self.signals.absent()
            return "refused"
        self.signals.connected()
        try:
            self._read(stream, stop)
        except (OSError, ValueError) as error:
            log.info("唤醒通道断开：%s", type(error).__name__)
        finally:
            try:
                stream.close()
            except Exception:  # noqa: BLE001 - closing a dead socket may fail
                pass
            self.signals.dropped()
        return "dropped"

    def _read(self, stream, stop: threading.Event) -> None:
        event, data = "", ""
        for raw in stream:
            if stop.is_set():
                return
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if not line:
                if event == "wake":
                    self._wake(data)
                elif event == "reset":
                    return
                event, data = "", ""
            elif line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data += line[5:].strip()

    def _wake(self, data: str) -> None:
        try:
            value = json.loads(data)
        except json.JSONDecodeError:
            return
        if isinstance(value, dict):
            self.signals.wake(str(value.get("reason") or ""), str(value.get("id") or ""))


__all__ = ["WakeListener", "WakeSignals"]
