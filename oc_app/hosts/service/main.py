"""Native Contexture runtime entry point for the OC business application.

There is intentionally no business gateway here.  This module only supplies
transport and authentication options to Contexture; Role registration remains
in :mod:`oc_app.bootstrap.application`, and authorization remains in application policies.
"""

from __future__ import annotations

import os

from contexture.server import ContextureOptions, configure_logging

from oc_app.bootstrap.authentication import configured_auth
from oc_app.bootstrap.service import build_service_host


def _csv(name: str) -> tuple[str, ...]:
    return tuple(value.strip() for value in os.environ.get(name, "").split(",") if value.strip())


def options_from_environment() -> ContextureOptions:
    """Create safe serving options without a hidden anonymous/public default."""

    host = os.environ.get("OC_APP_HOST", "127.0.0.1")
    port = int(os.environ.get("OC_APP_PORT", "8932"))
    issuer = os.environ.get("OC_APP_AUTH_ISSUER", "").strip()
    resource = os.environ.get("OC_APP_AUTH_RESOURCE", "").strip()
    auth = configured_auth(issuer=issuer, resource=resource)
    return ContextureOptions(
        transport="streamable-http", host=host, port=port,
        auth=auth, allowed_hosts=_csv("OC_APP_ALLOWED_HOSTS"),
        allowed_origins=_csv("OC_APP_ALLOWED_ORIGINS"),
        allow_anonymous=os.environ.get("OC_APP_ALLOW_ANONYMOUS") == "1",
    )


def main() -> None:
    """Serve the one compiled OC application through MCP and explicit REST."""

    options = options_from_environment()
    configure_logging(options.log_level)
    application = build_service_host(options)
    import uvicorn
    uvicorn.run(
        application,
        host=options.resolved_host,
        port=options.resolved_port,
        log_level="warning",
        access_log=False,
    )


if __name__ == "__main__":
    main()
