"""Process entry point for the isolated Architecture/Brain MCP service."""

from __future__ import annotations

import os

from contexture.server import ContextureOptions, configure_logging

from oc_app.bootstrap.authentication import configured_auth

from .service import build_architecture_host


def _csv(name: str) -> tuple[str, ...]:
    return tuple(value.strip() for value in os.environ.get(name, "").split(",") if value.strip())


def options_from_environment(*, storage_catalog=None, sql_runtime=None) -> ContextureOptions:
    host = os.environ.get("OC_ARCHITECTURE_HOST", "127.0.0.1")
    port = int(os.environ.get("OC_ARCHITECTURE_PORT", "8933"))
    issuer = os.environ.get("OC_ARCHITECTURE_AUTH_ISSUER", "").strip()
    resource = os.environ.get("OC_ARCHITECTURE_AUTH_RESOURCE", "").strip()
    auth = configured_auth(issuer=issuer, resource=resource,
                           storage_catalog=storage_catalog, sql_runtime=sql_runtime)
    return ContextureOptions(
        transport="streamable-http",
        host=host,
        port=port,
        path="/architecture/mcp",
        auth=auth,
        allowed_hosts=_csv("OC_ARCHITECTURE_ALLOWED_HOSTS"),
        allowed_origins=_csv("OC_ARCHITECTURE_ALLOWED_ORIGINS"),
        allow_anonymous=os.environ.get("OC_ARCHITECTURE_ALLOW_ANONYMOUS") == "1",
    )


def main() -> None:
    from oc_app.bootstrap.storage import configure_storage
    catalog, runtime = configure_storage()
    runtime.check()  # read-only check, never init/upgrade on the Architecture mount
    options = options_from_environment(storage_catalog=catalog, sql_runtime=runtime)
    configure_logging(options.log_level)
    application = build_architecture_host(
        options,
        locale=os.environ.get(
            "OC_ARCHITECTURE_MCP_LOCALE",
            os.environ.get("OC_MCP_LOCALE", "zh-CN"),
        ),
    )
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


__all__ = ["main", "options_from_environment"]
