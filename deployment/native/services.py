"""The native services and their exact process environments.

One loopback OS process over SQLite makes one OC: ``oc-app``.  A
private-cloud placement adds the bundled HTTPS ``edge`` (Caddy), which is the
only process that listens on a public interface.  Nothing here
reads the caller's ambient environment except the small, explicit host
allowlist below, so a person's shell variables can never reconfigure a
service.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from deployment.native.bundle import RuntimeBundle
from deployment.native.state import PUBLIC_PORT, Placement, host_is_ip

#: Host variables a child process genuinely needs to function.
_HOST_PASSTHROUGH = (
    "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP",
    "USERPROFILE", "LOCALAPPDATA", "APPDATA", "PROGRAMDATA", "USERNAME",
    "TMPDIR", "LANG", "LC_ALL", "TZ", "SSL_CERT_FILE", "SSL_CERT_DIR",
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy",
)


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
    # Children find system tools (git, the OS shell) on PATH but
    # never a developer's virtualenv activation or Python overrides.
    environment["PATH"] = os.environ.get("PATH", os.defpath)
    environment["HOME"] = str(home)
    if os.name == "nt":
        environment.setdefault("USERPROFILE", os.environ.get("USERPROFILE", str(home)))
    return environment


def build_services(
    root: Path,
    bundle: RuntimeBundle,
    placement: Placement,
    secrets: dict[str, str],
) -> tuple[ServiceSpec, ...]:
    """Render the services for one start of the Instance."""
    data = root / "data"
    storage = data / "oc"
    # ``origin`` is what people and Agents use; ``oc_internal`` is the
    # loopback listener.
    origin = placement.origin
    oc_internal = placement.local_origin
    core_cwd = bundle.core_paths[0] if bundle.packaged else Path(__file__).resolve().parents[2]
    allowed_hosts = f"127.0.0.1:{placement.oc_port},localhost:{placement.oc_port}"
    if placement.public:
        if bundle.edge_binary is None:
            raise RuntimeError("this runtime has no HTTPS edge; a public address needs the Linux server bundle")
        allowed_hosts += f",{placement.public_host},{placement.public_host}:{PUBLIC_PORT}"
    # A Linux server installation gives the product a write-only request
    # channel to its root-owned updater.  It is deliberately explicit rather
    # than part of the general host passthrough: desktop/local runtimes do not
    # gain this capability, and the App cannot choose another directory.
    server_update_root = os.environ.get("OC_SERVER_UPDATE_ROOT", "").strip()

    shared_core = {
        **bundle.core_environment(),
        "OC_RUNTIME_PROFILE": "personal",
        "OC_STORAGE_ROOT": str(storage),
        "OC_CONTENT_PROVIDER": "local",
        "OC_LOCAL_CONTENT_ROOT": str(storage / "content"),
        "OC_MESSAGE_RECIPIENT_REF": "principal://owner",
        "DO_NOT_TRACK": "1",
    }

    oc_app = ServiceSpec(
        name="oc-app",
        argv=(str(bundle.python), "-m", "oc_app.hosts.service.main"),
        cwd=core_cwd,
        health_url=f"{oc_internal}/health/live",
        depends_on=(),
        environment={
            **_host_environment(data / "oc"),
            **shared_core,
            "OC_TENANT_ID": placement.instance_id,
            "OC_ACCOUNT_SESSION_SECRET": secrets["OC_ACCOUNT_SESSION_SECRET"],
            "OC_IDENTITY_ISSUER": "https://api.workos.com",
            "OC_ACCOUNT_SESSION_TTL_SECONDS": "43200",
            # The browser only sends Secure cookies over HTTPS; a local
            # placement is plain loopback HTTP.
            "OC_COOKIE_SECURE": "1" if placement.public else "0",
            # Only a local placement may show people where the space folder is.
            "OC_SPACE_FOLDER_LOCAL": "0" if placement.public else "1",
            "OC_IDENTITY_PROVIDER": "home_handoff",
            "OC_OFFICIAL_HOME_ORIGIN": placement.official_home,
            "OC_PRIVATE_PUBLIC_ORIGIN": origin,
            "CONTEXTOCTOPUS_INSTANCE_ID": placement.instance_id,
            "CONTEXTOCTOPUS_INSTANCE_KEY_THUMBPRINT": _thumbprint(root),
            "CONTEXTOCTOPUS_RELEASE_VERSION": bundle.release_id,
            "OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64": placement.handoff_public_key_b64,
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
            **({"OC_SERVER_UPDATE_ROOT": server_update_root} if server_update_root else {}),
            "OC_PLAN_ENFORCED": "1",
            # The Edge responsibility now lives inside OC App.
            **({"OC_WEB_ROOT": str(bundle.web_root)} if bundle.web_root else {}),
            # Behind the edge the peer is always loopback; the edge supplies
            # the real client address for sign-in rate limiting.
            **({"OC_WEB_TRUSTED_PROXY": "1"} if placement.public else {}),
        },
    )

    # Storage Health is a safe asynchronous receipt.  The cockpit reads that
    # receipt and must never run an integrity/backup probe on a request thread.
    # Keep its producer in the same supervised product lifecycle as OC App so
    # every installed Instance has a current receipt without host cron.
    storage_health = ServiceSpec(
        name="storage-health",
        argv=(str(bundle.python), str(core_cwd / "storage" / "storage-ops" / "refresh_health.py"),
              "--storage-root", str(storage), "--watch-seconds", "900"),
        cwd=core_cwd,
        health_url=None,
        depends_on=("oc-app",),
        environment={
            **_host_environment(data / "oc"),
            **bundle.core_environment(),
            "OC_STORAGE_ROOT": str(storage),
            "PYTHONUNBUFFERED": "1",
        },
    )

    if not placement.public:
        return (oc_app, storage_health)
    edge = ServiceSpec(
        name="edge",
        argv=(str(bundle.edge_binary), "run", "--adapter", "caddyfile",
              "--config", str(edge_config_path(root))),
        cwd=data / "edge",
        health_url=None,
        depends_on=("oc-app",),
        environment={
            **_host_environment(data / "edge"),
            "XDG_DATA_HOME": str(data / "edge"),
            "XDG_CONFIG_HOME": str(data / "edge"),
        },
    )
    return (oc_app, storage_health, edge)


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

    def site(site_host: str, upstream_port: int) -> str:
        tls = ("\ttls {\n\t\tissuer acme {\n\t\t\tprofile shortlived\n\t\t}\n\t}\n"
               if host_is_ip(site_host) else "")
        bind = f"\tbind {placement.edge_bind_address}\n" if placement.edge_bind_address else ""
        return (
            f"https://{site_host} {{\n{bind}{tls}"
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
        + site(host, placement.oc_port)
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
