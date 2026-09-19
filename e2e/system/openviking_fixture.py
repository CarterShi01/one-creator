"""Shared HTTP protocol double for isolated E2E, NOT real/live OV evidence.

All bodies live in the existing FakeOV's memory; no retired local body backend,
real credentials, model calls, environment discovery or production endpoints.
The supervisor owns this process and shares its endpoint with all OC writers.
"""

import json
import signal
import threading

from storage.providers.openviking.test_openviking import FAKE_KEY, ROOT, FakeOV


def main() -> None:
    stopped = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stopped.set())
    fixture = FakeOV()
    try:
        print(json.dumps({
            "fixture": "fake-openviking-http-contract-not-live",
            "endpoint": fixture.endpoint,
            "root_uri": ROOT,
            "api_key": FAKE_KEY,
        }), flush=True)
        stopped.wait()
    finally:
        fixture.close()


if __name__ == "__main__":
    main()