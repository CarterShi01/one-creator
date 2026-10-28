"""Lightweight health probe for the automatic work runner.

This module deliberately does not import Prefect.  Importing the Prefect SDK can
take tens of seconds on a busy deployment host; making that import part of the
container health command caused a healthy runner to exceed Docker's timeout.
"""

from __future__ import annotations

import os


def _prefect_health_status(url: str, timeout: float) -> int:
    from urllib.request import urlopen

    with urlopen(url, timeout=timeout) as response:
        return int(response.status)


def worker_healthcheck(*, provider=None, prefect_probe=None) -> dict:
    """Verify the worker's two external authorities without loading Prefect."""

    from hands.providers.omnigent import configured_hands_provider

    api = os.environ.get("PREFECT_API_URL", "http://127.0.0.1:4200/api").rstrip("/")
    probe = prefect_probe or _prefect_health_status
    if probe(f"{api}/health", 3.0) != 200:
        raise RuntimeError("Prefect API health probe failed")
    selected = provider or configured_hands_provider()
    if getattr(selected, "name", None) != "omnigent":
        raise RuntimeError("automation worker requires the Omnigent Hands provider")
    hosts = selected.list_hosts()
    return {"status": "ready", "provider": "omnigent", "hosts": len(hosts)}


def main() -> int:
    print(worker_healthcheck())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["worker_healthcheck"]
