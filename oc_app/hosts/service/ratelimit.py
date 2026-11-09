"""Per-client rate limit for the sign-in and token surfaces of a public OC.

A private-cloud placement is reachable from the internet, and its sign-in,
device-authorization and OAuth endpoints are the whole front door.  This is a
small in-memory token bucket per client address: generous for a person and an
Agent, tight for guessing.  It is enabled only behind the bundled edge
(``OC_WEB_TRUSTED_PROXY=1``), whose loopback connection carries the real
client address in the last ``X-Forwarded-For`` element; a local placement is
only reachable from its own computer and is not limited.
"""

from __future__ import annotations

import os
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Callable

LIMITED_PREFIXES = (
    "/v1/auth/", "/v1/account/device-authorizations", "/oauth/token", "/oauth/register",
    "/oauth/authorize", "/v1/oidc/token",
)
CAPACITY = 30.0
REFILL_PER_SECOND = 0.5
MAX_CLIENTS = 20_000


def client_address(scope: dict) -> str:
    """The address the edge observed; never a header a remote client chose."""
    peer = (scope.get("client") or ("", 0))[0]
    if peer not in {"127.0.0.1", "::1"}:
        return str(peer)
    for name, value in scope.get("headers", []):
        if name.lower() == b"x-forwarded-for":
            return value.decode("latin-1").split(",")[-1].strip() or str(peer)
    return str(peer)


@dataclass(slots=True)
class SignInRateLimit:
    clock: Callable[[], float] = time.monotonic
    capacity: float = CAPACITY
    refill: float = REFILL_PER_SECOND
    _buckets: "OrderedDict[str, tuple[float, float]]" = field(default_factory=OrderedDict)

    @classmethod
    def from_environment(cls, environ: dict[str, str] | None = None) -> "SignInRateLimit | None":
        env = os.environ if environ is None else environ
        return cls() if str(env.get("OC_WEB_TRUSTED_PROXY", "")).strip() == "1" else None

    def retry_after(self, scope: dict) -> int | None:
        """Consume one request; return seconds to wait when the client is over."""
        path = str(scope.get("path") or "/")
        if not path.startswith(LIMITED_PREFIXES):
            return None
        client = client_address(scope)
        now = self.clock()
        tokens, stamp = self._buckets.pop(client, (self.capacity, now))
        tokens = min(self.capacity, tokens + (now - stamp) * self.refill)
        allowed = tokens >= 1.0
        self._buckets[client] = (tokens - 1.0 if allowed else tokens, now)
        while len(self._buckets) > MAX_CLIENTS:
            self._buckets.popitem(last=False)
        return None if allowed else max(1, int((1.0 - tokens) / self.refill) + 1)

    async def reject(self, send: Any, seconds: int) -> None:
        body = b'{"error":"too_many_requests"}'
        await send({"type": "http.response.start", "status": 429, "headers": [
            (b"content-type", b"application/json"), (b"cache-control", b"no-store"),
            (b"retry-after", str(seconds).encode()), (b"content-length", str(len(body)).encode()),
        ]})
        await send({"type": "http.response.body", "body": body})


__all__ = ["SignInRateLimit", "client_address"]
