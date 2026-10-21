"""Observe only the development root explicitly used by ``oc agent``."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

from .connection import ConnectionRegistry
from .omnigent_host import HostLifecycle, load_server
from .project_root import ProjectRoot, resolve_project_root


_MACHINE_REF = re.compile(r"^machine://[a-z0-9][a-z0-9._-]{0,127}$")
_MAX_RESPONSE_BYTES = 256 * 1024
Transport = Callable[[urllib.request.Request, float], tuple[int, bytes]]
RuntimeHostResolver = Callable[[ConnectionRegistry], str | None]


def _transport(request: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        return int(response.status), response.read(_MAX_RESPONSE_BYTES + 1)


def _runtime_host(registry: ConnectionRegistry) -> str | None:
    root = registry.layout.root
    lifecycle = HostLifecycle(
        state_path=root / "installations" / "omnigent-host" / "user.json",
        config_path=root / "components" / "omnigent-host" / "config.json",
    )
    try:
        server = load_server(lifecycle.config_path)
    except ValueError:
        # A development machine without the Omnigent Host still owns its
        # roots; OC App then attributes the Workspace to this Client Machine.
        return None
    return lifecycle.current_host_ref(server)


def _git_root(cwd: Path) -> Path | None:
    for directory in (cwd, *cwd.parents):
        marker = directory / ".git"
        if marker.is_dir() or marker.is_file():
            return directory
    return None


def resolve_workspace(cwd: str | Path | None = None) -> ProjectRoot:
    """Prefer an OC binding, otherwise the nearest Git root, then exact cwd."""
    resolved = resolve_project_root(cwd)
    if resolved.anchor_state != "unbound":
        return resolved
    git = _git_root(resolved.cwd)
    if git is None:
        return resolved
    return ProjectRoot(resolved.cwd, git.resolve(), None, None, "unbound")


def observe_current_workspace(
    cwd: str | Path | None = None, *, client_root: str | Path | None = None,
    transport: Transport = _transport,
    runtime_host_resolver: RuntimeHostResolver = _runtime_host,
) -> dict:
    root = resolve_workspace(cwd)
    registry = ConnectionRegistry.resolve(client_root)
    machine_path = registry.layout.root / "machine-ref"
    try:
        if machine_path.stat().st_mode & 0o077:
            raise PermissionError("OC Machine identity has unsafe permissions")
        machine_ref = machine_path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as error:
        raise RuntimeError("this development machine is not connected; run `oc connect`") from error
    if not _MACHINE_REF.fullmatch(machine_ref):
        raise RuntimeError("OC Machine identity is invalid; run `oc doctor`")
    provider_host_ref = runtime_host_resolver(registry)
    body = json.dumps({
        "machine_ref": machine_ref, "workspace": str(root.root),
        "root_fingerprint": root.fingerprint, "project": root.slug,
        "observed_by": "oc-agent", "provider_host_ref": provider_host_ref,
    }, ensure_ascii=False, separators=(",", ":")).encode()
    request = urllib.request.Request(
        registry.endpoint() + "/v1/workspaces/observe", method="POST", data=body,
        headers={
            "Authorization": "Bearer " + registry.token(
                "client-device", allow_legacy=False, allow_environment=False,
            ),
            "Accept": "application/json", "Content-Type": "application/json",
            "User-Agent": "one-creator-agent-launch/1",
        },
    )
    try:
        status, raw = transport(request, 10.0)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"OC rejected this workspace (HTTP {error.code})") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RuntimeError(f"OC workspace registration is unavailable ({type(error).__name__})") from error
    if not 200 <= status < 300 or len(raw) > _MAX_RESPONSE_BYTES:
        raise RuntimeError(f"OC rejected this workspace (HTTP {status})")
    try:
        result = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError("OC returned an invalid workspace acknowledgement") from error
    observed = result.get("workspace") if isinstance(result, dict) else None
    if not isinstance(observed, dict) \
            or observed.get("workspace") != str(root.root) \
            or observed.get("root_fingerprint") != root.fingerprint:
        raise RuntimeError("OC workspace acknowledgement did not match this development root")
    return {"root": str(root.root), "project": root.slug, "observation": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Observe the current OC Agent workspace")
    parser.add_argument("--cwd", default=os.getcwd())
    parser.add_argument("--client-root")
    args = parser.parse_args(argv)
    try:
        result = observe_current_workspace(args.cwd, client_root=args.client_root)
    except Exception as error:  # Agent launch remains usable during a control-plane outage.
        fallback = resolve_workspace(args.cwd)
        print(f"⚠ 工作目录暂未登记到 Cockpit：{error}", file=sys.stderr)
        print(str(fallback.root))
        return 0
    relation = f"，Project {result['project']}" if result.get("project") else ""
    print(f"· 已识别工作目录 {Path(result['root']).name}{relation}", file=sys.stderr)
    print(result["root"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["observe_current_workspace", "resolve_workspace"]
