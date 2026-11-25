"""This OC's own public address: one answer for every route that names it.

People and Agents reach an OC at one origin. ``/v1/server-info`` reports it as
``public_origin`` and the Agent setup contract (``/v1/distribution/setup``,
``/api/setup``, ``/setup``) builds every copyable line from it, so both must
come from the same place. Before this module each route read the environment
on its own and in a different order, and a request behind a proxy that did not
pass ``X-Forwarded-Proto`` produced ``http://<public host>`` — an address the
setup contract rejects, which left the Agent page with nothing to copy.

Order: ``OC_PRIVATE_PUBLIC_ORIGIN`` (the native deployment's placement origin),
then ``OC_APP_PUBLIC_URL``, then the address the request itself used. A request
to a loopback host keeps plain HTTP (the local form); any other host is served
over HTTPS only (the private-cloud form), so a missing proxy header never turns
it into ``http://``.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping

LOGGER = logging.getLogger(__name__)

#: Hosts a local OC answers on; only these keep plain HTTP.
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]", "::1"})
#: Environment names in the order they win.
ORIGIN_VARIABLES = ("OC_PRIVATE_PUBLIC_ORIGIN", "OC_APP_PUBLIC_URL")


def _clean(value: object) -> str | None:
    text = str(value or "").strip().rstrip("/")
    return text or None


def configured_origin(environ: Mapping[str, str] | None = None) -> str | None:
    """The origin the deployment configured, or ``None`` when it set none."""

    env = os.environ if environ is None else environ
    for name in ORIGIN_VARIABLES:
        value = _clean(env.get(name))
        if value:
            return value
    return None


def origin_conflict(environ: Mapping[str, str] | None = None) -> str | None:
    """A one-line warning when both variables are set and disagree, else ``None``."""

    env = os.environ if environ is None else environ
    private, app = (_clean(env.get(name)) for name in ORIGIN_VARIABLES)
    if private and app and private != app:
        return (f"OC_PRIVATE_PUBLIC_ORIGIN ({private}) and OC_APP_PUBLIC_URL ({app}) differ; "
                f"this OC reports {private} as its address everywhere")
    return None


def _headers(scope: Mapping[str, object]) -> dict[str, str]:
    raw = scope.get("headers") or ()
    headers: dict[str, str] = {}
    for item in raw:  # type: ignore[union-attr]
        try:
            key, value = item  # type: ignore[misc]
            headers[bytes(key).decode("latin-1").lower()] = bytes(value).decode("latin-1")
        except (TypeError, ValueError):
            continue
    return headers


def _hostname(host: str) -> str:
    """The host part of a ``Host`` header value, brackets kept for IPv6."""

    if host.startswith("["):
        end = host.find("]")
        return host[: end + 1] if end > 0 else host
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def request_origin(scope: Mapping[str, object]) -> str | None:
    """The origin the request used, HTTPS for every host that is not loopback."""

    headers = _headers(scope)
    host = headers.get("x-forwarded-host", "").split(",", 1)[0].strip() or headers.get("host", "").strip()
    if not host or any(ch in host for ch in "/\\@ \t"):
        return None
    forwarded = headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().lower()
    loopback = _hostname(host).lower() in LOOPBACK_HOSTS
    if forwarded == "https" or not loopback:
        scheme = "https"
    else:
        scheme = "http"
    return f"{scheme}://{host}"


def instance_origin(scope: Mapping[str, object] | None = None,
                    environ: Mapping[str, str] | None = None) -> str | None:
    """This OC's public origin: configured first, else the request's own."""

    configured = configured_origin(environ)
    if configured:
        return configured
    return request_origin(scope) if scope is not None else None


def warn_on_origin_conflict(environ: Mapping[str, str] | None = None) -> None:
    """Log once at start-up when the two variables disagree."""

    message = origin_conflict(environ)
    if message:
        LOGGER.warning(message)


__all__ = [
    "LOOPBACK_HOSTS", "ORIGIN_VARIABLES", "configured_origin", "instance_origin", "origin_conflict",
    "request_origin", "warn_on_origin_conflict",
]
