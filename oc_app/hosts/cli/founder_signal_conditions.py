"""Narrow host entry points for deterministic FounderSignal conditions."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from oc_app.modules.founder_communication.adapters import (
    BoundFounderSignalSink, ObjectDbFounderSignalRepository,
)
from oc_app.modules.founder_communication.api import FounderCommunicationActor
from oc_app.modules.founder_communication.application import FounderCommunicationApplication
from oc_app.modules.operations.learning_founder_signals import LearningObservabilityFounderSignals


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _sink() -> BoundFounderSignalSink:
    application = FounderCommunicationApplication(
        ObjectDbFounderSignalRepository(),
        actor=lambda: FounderCommunicationActor("host-watchdog", False),
        clock=_now,
    )
    return BoundFounderSignalSink(application, "operations.host-watchdog", _now)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("condition", choices=("learning",))
    state = parser.add_mutually_exclusive_group(required=True)
    state.add_argument("--stale", action="store_true")
    state.add_argument("--healthy", action="store_true")
    options = parser.parse_args(argv)
    result = LearningObservabilityFounderSignals(_sink()).reconcile(
        stale=options.stale, observed_at=_now(),
    )
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
