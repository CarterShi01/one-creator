"""The native services and their exact process environments.

Four loopback OS processes over SQLite make one OC: ``oc-app``,
``omnigent-server``, ``prefect-server`` and ``work-automation``.  A
private-cloud placement adds a fifth, the bundled HTTPS ``edge`` (Caddy),
which is the only process that listens on a public interface.  Nothing here
reads the caller's ambient environment except the small, explicit host
allowlist below, so a person's shell variables can never reconfigure a
service.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from deployment.native.bundle import RuntimeBundle
from deployment.native.state import (
    PUBLIC_PORT, PUBLIC_WORKBENCH_PORT, Placement, host_is_ip,
)

#: Host variables a child process genuinely needs to function.
_HOST_PASSTHROUGH = (
    "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP",
    "USERPROFILE", "LOCALAPPDATA", "APPDATA", "PROGRAMDATA", "USERNAME",
    "TMPDIR", "LANG", "LC_ALL", "TZ", "SSL_CERT_FILE", "SSL_CERT_DIR",
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy",
)
OIDC_IDENTITY_DOMAIN = "accounts.one-creator.local"
OMNIGENT_MACHINE_CLIENT_ID = "contextoctopus-runtime"
OMNIGENT_OIDC_CLIENT_ID = "contextoctopus-personal"


@dataclass(frozen=True, slots=True)
class ServiceSpec:
    """One supervised process."""

    name: str
    argv: tuple[str, ...]
    environment: dict[str, str]
    cwd: Path
    health_url: str | None
    depends_on: tuple[str, ...] = ()
    #: Seconds a fresh start may take before health is required.
    start_timeout: float = 300.0
    stop_timeout: float = 30.0
    restart: bool = True
    log_name: str = field(default="")

    @property
    def log_file(self) -> str:
        return self.log_name or f"{self.name}.log"


def _host_environment(home: Path) -> dict[str, str]:
    environment = {name: os.environ[name] for name in _HOST_PASSTHROUGH if name in os.environ}
    # Children find system tools (git for Prefect, the OS shell) on PATH but
    # never a developer's virtualenv activation or Python overrides.
    environment["PATH"] = os.environ.get("PATH", os.defpath)
    environment["HOME"] = str(home)
    if os.name == "nt":
        environment.setdefault("USERPROFILE", os.environ.get("USERPROFILE", str(home)))
    return environment


def _sqlite_uri(path: Path, *, driver: str = "sqlite") -> str:
    # SQLAlchemy wants forward slashes: ``sqlite:////abs/posix`` and
    # ``sqlite:///C:/abs/windows`` are both "three slashes + absolute path".
    return f"{driver}:///{path.resolve().as_posix()}"


def build_services(
    root: Path,
    bundle: RuntimeBundle,
    placement: Placement,
    secrets: dict[str, str],
    *,
    prefect_port: int,
) -> tuple[ServiceSpec, ...]:
    """Render the four services for one start of the Instance."""
    data = root / "data"
    storage = data / "oc"
    # ``origin``/``workbench`` are what people and Agents use; the ``*_internal``
    # addresses are the loopback listeners the services use among themselves.
    origin = placement.origin
    workbench = placement.workbench_origin
    oc_internal = placement.local_origin
    workbench_internal = placement.local_workbench_origin
    prefect_api = f"http://127.0.0.1:{prefect_port}/api"
    core_cwd = bundle.core_paths[0] if bundle.packaged else Path(__file__).resolve().parents[2]
    allowed_hosts = f"127.0.0.1:{placement.oc_port},localhost:{placement.oc_port}"
    if placement.public:
        if bundle.edge_binary is None:
            raise RuntimeError("this runtime has no HTTPS edge; a public address needs the Linux server bundle")
        allowed_hosts += f",{placement.public_host},{placement.public_host}:{PUBLIC_PORT}"

    shared_core = {
        **bundle.core_environment(),
        "OC_RUNTIME_PROFILE": "personal",
        "OC_STORAGE_ROOT": str(storage),
        "OC_CONTENT_PROVIDER": "local",
        "OC_LOCAL_CONTENT_ROOT": str(storage / "content"),
        "OC_MESSAGE_RECIPIENT_REF": "principal://owner",
        "OC_HANDS_PROVIDER": "omnigent",
        "OC_OMNIGENT_INTERNAL_URL": workbench_internal,
        "OC_OMNIGENT_MACHINE_CLIENT_ID": OMNIGENT_MACHINE_CLIENT_ID,
        "OC_OMNIGENT_MACHINE_CLIENT_SECRET": secrets["OC_OMNIGENT_MACHINE_CLIENT_SECRET"],
        "PREFECT_API_URL": prefect_api,
        "PREFECT_SERVER_ANALYTICS_ENABLED": "false",
        "DO_NOT_TRACK": "1",
    }

    oc_app = ServiceSpec(
        name="oc-app",
        argv=(str(bundle.python), "-m", "oc_app.hosts.service.main"),
        cwd=core_cwd,
        health_url=f"{oc_internal}/health/live",
        # OC App starts first: Omnigent fetches OC App's OIDC discovery
        # document during its own boot and exits when it is unreachable.
        depends_on=(),
        environment={
            **_host_environment(data / "oc"),
            **shared_core,
            "OC_TENANT_ID": placement.instance_id,
            "OC_ACCOUNT_SESSION_SECRET": secrets["OC_ACCOUNT_SESSION_SECRET"],
            "OC_IDENTITY_ASSERTION_SECRET": secrets["OC_IDENTITY_ASSERTION_SECRET"],
            # Product-owned workload authentication, not a user Account: it can
            # only read the managed Team projection used by Automation.
            "OC_AUTOMATION_TEAM_TOKEN": secrets["OC_AUTOMATION_TEAM_TOKEN"],
            "OC_APP_TOKEN_VERIFIER": "oc_app.bootstrap.authentication:AutomationTeamTokenVerifier",
            "OC_IDENTITY_ISSUER": "https://api.workos.com/",
            "OC_ACCOUNT_SESSION_TTL_SECONDS": "43200",
            # The browser only sends Secure cookies over HTTPS; a local
            # placement is plain loopback HTTP.
            "OC_COOKIE_SECURE": "1" if placement.public else "0",
            "OC_IDENTITY_PROVIDER": "home_handoff",
            "OC_OFFICIAL_HOME_ORIGIN": placement.official_home,
            "OC_PRIVATE_PUBLIC_ORIGIN": origin,
            "CONTEXTOCTOPUS_INSTANCE_ID": placement.instance_id,
            "CONTEXTOCTOPUS_INSTANCE_KEY_THUMBPRINT": _thumbprint(root),
            "CONTEXTOCTOPUS_RELEASE_VERSION": bundle.release_id,
            "OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64": placement.handoff_public_key_b64,
            "OC_OIDC_PROVIDER_ENABLED": "1",
            "OC_OIDC_ISSUER": f"{origin}/v1/oidc",
            "OC_OIDC_IDENTITY_DOMAIN": OIDC_IDENTITY_DOMAIN,
            "OC_OIDC_SIGNING_PRIVATE_KEY_B64": secrets["OC_OIDC_SIGNING_PRIVATE_KEY_B64"],
            "OC_OMNIGENT_WORKBENCH_URL": workbench,
            "OC_OMNIGENT_OIDC_CLIENT_ID": OMNIGENT_OIDC_CLIENT_ID,
            "OC_OMNIGENT_OIDC_CLIENT_SECRET": secrets["OC_OMNIGENT_OIDC_CLIENT_SECRET"],
            "OC_OMNIGENT_OIDC_REDIRECT_URI": f"{workbench}/auth/callback",
            "OC_APP_HOST": "127.0.0.1",
            "OC_APP_PORT": str(placement.oc_port),
            "OC_APP_AUTH_ISSUER": origin,
            "OC_APP_AUTH_RESOURCE": f"{origin}/mcp",
            "OC_APP_PUBLIC_URL": origin,
            "OC_APP_ALLOWED_HOSTS": allowed_hosts,
            "OC_APP_ALLOWED_ORIGINS": origin,
            "OC_DEVICE_VERIFICATION_URL": f"{origin}/link",
            "CONTEXTOCTOPUS_INSTANCE_ROOT": str(root),
            "CONTEXTOCTOPUS_CONFIG_ROOT": str(root / "config"),
            "OC_PLAN_ENFORCED": "1",
            # The Edge responsibility now lives inside OC App.
            **({"OC_WEB_ROOT": str(bundle.web_root)} if bundle.web_root else {}),
            "OC_WEB_WORKBENCH_ORIGIN": workbench,
            # Behind the edge the peer is always loopback; the edge supplies
            # the real client address for sign-in rate limiting.
            **({"OC_WEB_TRUSTED_PROXY": "1"} if placement.public else {}),
        },
    )

    omnigent_data = data / "omnigent" / "data"
    omnigent = ServiceSpec(
        name="omnigent-server",
        argv=(str(bundle.omnigent_python), "-m", "omnigent", "server",
              "--host", "127.0.0.1", "--port", str(placement.workbench_port),
              "--database-uri", _sqlite_uri(data / "omnigent" / "omnigent.db"),
              "--artifact-location", str(omnigent_data / "artifacts"),
              "--no-open"),
        cwd=data / "omnigent",
        health_url=f"{workbench_internal}/health",
        depends_on=("oc-app",),
        environment={
            **_host_environment(data / "omnigent" / "home"),
            **bundle.omnigent_environment(),
            "OMNIGENT_NO_UPDATE_CHECK": "1",
            "OMNIGENT_AUTH_ENABLED": "1",
            "OMNIGENT_AUTH_PROVIDER": "oidc",
            "OMNIGENT_OIDC_ISSUER": f"{origin}/v1/oidc",
            "OMNIGENT_OIDC_INTERNAL_BASE_URL": oc_internal,
            "OMNIGENT_OIDC_CLIENT_ID": OMNIGENT_OIDC_CLIENT_ID,
            "OMNIGENT_OIDC_CLIENT_SECRET": secrets["OC_OMNIGENT_OIDC_CLIENT_SECRET"],
            "OMNIGENT_OIDC_REDIRECT_URI": f"{workbench}/auth/callback",
            "OMNIGENT_OIDC_COOKIE_SECRET": secrets["OC_OMNIGENT_OIDC_COOKIE_SECRET"],
            "OMNIGENT_OIDC_ALLOWED_DOMAINS": OIDC_IDENTITY_DOMAIN,
            "OMNIGENT_OIDC_LOGOUT_REDIRECT_URI": f"{origin}/cockpit",
            "OMNIGENT_OIDC_SESSION_TTL_HOURS": "1",
            "OMNIGENT_MACHINE_CLIENT_ID": OMNIGENT_MACHINE_CLIENT_ID,
            "OMNIGENT_MACHINE_CLIENT_SECRET_HASH": secrets["OC_OMNIGENT_MACHINE_CLIENT_SECRET_HASH"],
            "OMNIGENT_MACHINE_SUB": f"oc-runtime@{OIDC_IDENTITY_DOMAIN}",
            "OMNIGENT_MACHINE_TOKEN_TTL": "900",
            "OMNIGENT_DEVICE_GRANT_ENABLED": "0",
            "OMNIGENT_PRODUCT_PROFILE": "contextoctopus-personal",
            "OMNIGENT_ADMIN_CREDENTIALS_PATH": str(omnigent_data / "admin-credentials"),
            "OMNIGENT_ADMIN_LIST_PATH": str(omnigent_data / "admins"),
            "OMNIGENT_FEATURES": "usage_page",
            "OC_AGENT_MCP_URL": f"{oc_internal}/mcp",
            **({"OMNIGENT_WEB_UI_DIST": str(bundle.omnigent_web_root)}
               if bundle.omnigent_web_root else {}),
        },
    )

    prefect_home = data / "prefect" / "server"
    prefect = ServiceSpec(
        name="prefect-server",
        argv=(str(bundle.python), "-m", "deployment.native.prefect_server", "server", "start",
              "--host", "127.0.0.1", "--port", str(prefect_port)),
        cwd=prefect_home,
        health_url=f"{prefect_api}/health",
        start_timeout=600.0,
        environment={
            **_host_environment(prefect_home),
            **bundle.core_environment(),
            "PREFECT_HOME": str(prefect_home),
            "PREFECT_API_DATABASE_CONNECTION_URL": _sqlite_uri(
                prefect_home / "prefect.db", driver="sqlite+aiosqlite"),
            # MarkLateRuns is a dashboard annotation, not an execution
            # prerequisite. On the embedded SQLite edition it races the
            # scheduler/runner for the sole writer slot every few seconds and
            # can repeatedly fail while inserting a synthetic Late state.
            # The runner still picks up overdue SCHEDULED runs normally.
            "PREFECT_SERVER_SERVICES_LATE_RUNS_ENABLED": "false",
            "PREFECT_SERVER_ANALYTICS_ENABLED": "false",
            "PREFECT_UI_ENABLED": "false",
            "DO_NOT_TRACK": "1",
        },
    )

    worker_home = data / "prefect" / "worker"
    worker = ServiceSpec(
        name="work-automation",
        argv=(str(bundle.python), "-m", "automation.prefect_flows", "serve"),
        cwd=core_cwd,
        health_url=None,
        depends_on=("oc-app", "omnigent-server", "prefect-server"),
        stop_timeout=45.0,
        environment={
            **_host_environment(worker_home),
            **shared_core,
            "PREFECT_HOME": str(worker_home),
            "PREFECT_RESULTS_LOCAL_STORAGE_PATH": str(worker_home / "results"),
            # The Personal native runtime deliberately embeds Prefect on
            # SQLite. Serial execution avoids competing maintenance writes
            # while still preserving Prefect's durable queue; higher parallel
            # throughput belongs to a future external-database edition.
            "OC_AUTOMATION_CONCURRENCY": "1",
            # The worker has no Team of its own: it reads the served one.
            "OC_AUTOMATION_TEAM_URL": oc_internal,
            "OC_AUTOMATION_TEAM_TOKEN": secrets["OC_AUTOMATION_TEAM_TOKEN"],
        },
    )
    if not placement.public:
        return (oc_app, prefect, omnigent, worker)
    edge = ServiceSpec(
        name="edge",
        argv=(str(bundle.edge_binary), "run", "--adapter", "caddyfile",
              "--config", str(edge_config_path(root))),
        cwd=data / "edge",
        health_url=None,
        depends_on=("oc-app", "omnigent-server"),
        environment={
            **_host_environment(data / "edge"),
            "XDG_DATA_HOME": str(data / "edge"),
            "XDG_CONFIG_HOME": str(data / "edge"),
        },
    )
    return (oc_app, prefect, omnigent, worker, edge)


def edge_config_path(root: Path) -> Path:
    return root / "config" / "Caddyfile"


def render_edge_config(root: Path, placement: Placement) -> str:
    """The complete Caddyfile of a private-cloud placement.

    Caddy terminates HTTPS for the one public host and forwards to the
    loopback services; it obtains and renews the certificate itself, directly
    with the certificate authority.  A DNS name uses Caddy's default automatic
    HTTPS.  A bare IP address needs an explicit ACME issuer with the
    short-lived profile (IP-address certificates are short-lived only).
    """
    if not placement.public:
        raise ValueError("a local placement has no edge")
    host = placement.public_host
    storage = (root / "data" / "edge" / "certificates").as_posix()

    def site(site_host: str, port: int, upstream_port: int) -> str:
        tls = ("\ttls {\n\t\tissuer acme {\n\t\t\tprofile shortlived\n\t\t}\n\t}\n"
               if host_is_ip(site_host) else "")
        bind = f"\tbind {placement.edge_bind_address}\n" if placement.edge_bind_address else ""
        address = f"https://{site_host}" if port == PUBLIC_PORT else f"https://{site_host}:{port}"
        return (
            f"{address} {{\n{bind}{tls}"
            "\theader Strict-Transport-Security \"max-age=31536000\"\n"
            "\theader -Server\n"
            f"\treverse_proxy 127.0.0.1:{upstream_port}\n"
            "}\n"
        )

    return (
        "# Generated by OC from config/native.json; do not edit.\n"
        "{\n"
        "\tadmin off\n"
        "\tpersist_config off\n"
        "\tstorage file_system {\n"
        f"\t\troot \"{storage}\"\n"
        "\t}\n"
        "}\n\n"
        + site(host, PUBLIC_PORT, placement.oc_port) + "\n"
        + site(placement.public_workbench_host or host,
               PUBLIC_PORT if placement.public_workbench_host else PUBLIC_WORKBENCH_PORT,
               placement.workbench_port)
    )


def write_edge_config(root: Path, placement: Placement) -> Path:
    path = edge_config_path(root)
    path.write_text(render_edge_config(root, placement), encoding="utf-8")
    from deployment import portable
    portable.restrict(path, 0o600)
    return path


def _thumbprint(root: Path) -> str:
    from deployment.pairing import ensure_instance_identity
    return ensure_instance_identity(root)["public_key_thumbprint"]


def maintenance_environment(root: Path, bundle: RuntimeBundle) -> dict[str, str]:
    """Environment for one-shot core commands (schema, owner bootstrap)."""
    storage = root / "data" / "oc"
    return {
        **_host_environment(storage),
        **bundle.core_environment(),
        "OC_RUNTIME_PROFILE": "personal",
        "OC_STORAGE_ROOT": str(storage),
        "OC_CONTENT_PROVIDER": "local",
        "OC_LOCAL_CONTENT_ROOT": str(storage / "content"),
    }


__all__ = ["ServiceSpec", "build_services", "edge_config_path", "maintenance_environment",
           "render_edge_config", "write_edge_config"]
