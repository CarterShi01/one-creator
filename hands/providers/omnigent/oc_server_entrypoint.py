"""Wait for OC App's OIDC backchannel before starting the Omnigent server."""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable


def discovery_url(environment: dict[str, str] | os._Environ[str] = os.environ) -> str:
    base = str(environment.get("OMNIGENT_OIDC_INTERNAL_BASE_URL") or "").strip().rstrip("/")
    return base + "/v1/oidc/.well-known/openid-configuration" if base else ""


def wait_for_oidc(
    url: str,
    *,
    timeout: float,
    interval: float = 1.0,
    open_url: Callable[..., object] = urllib.request.urlopen,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Wait a bounded time for a valid OIDC discovery document."""

    if not url:
        return
    deadline = clock() + timeout
    while True:
        try:
            with open_url(url, timeout=min(5.0, max(interval, 0.1))) as response:  # type: ignore[attr-defined]
                body = response.read(1024 * 1024)  # type: ignore[attr-defined]
                value = json.loads(body)
                if (
                    getattr(response, "status", 200) == 200
                    and isinstance(value, dict)
                    and isinstance(value.get("issuer"), str)
                    and value["issuer"]
                ):
                    return
        except (OSError, TimeoutError, ValueError, urllib.error.URLError, json.JSONDecodeError):
            pass
        if clock() >= deadline:
            raise TimeoutError("OC App OIDC discovery did not become ready before the startup deadline")
        sleep(interval)


def main() -> None:
    url = discovery_url()
    timeout = float(os.environ.get("OC_OMNIGENT_OIDC_STARTUP_TIMEOUT", "180"))
    if not 1 <= timeout <= 900:
        raise SystemExit("OC_OMNIGENT_OIDC_STARTUP_TIMEOUT must be between 1 and 900 seconds")
    if url:
        print("Waiting for OC App OIDC discovery before starting Omnigent", flush=True)
        try:
            wait_for_oidc(url, timeout=timeout)
        except TimeoutError as error:
            print(str(error), file=sys.stderr, flush=True)
            raise SystemExit(1) from error
    os.execvp("python", ("python", "/app/entrypoint.py"))


if __name__ == "__main__":
    main()
