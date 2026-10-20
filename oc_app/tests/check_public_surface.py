"""The public gateway forwards exactly what the OC App declares public.

Three drift paths are closed here, each of which once shipped a Client call
the gateway answered with 404:

1. the generated gateway module equals the App declaration;
2. every HTTP path a Client or the ``oc`` CLI calls is declared public, or
   declared direct-only with a reason;
3. every public entry is backed by an App handler, so the allowlist cannot
   grow dead entries.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from oc_app.http_api.application import path_owner
from oc_app.http_api.public_surface import (
    DIRECT_ONLY_CLIENT_PATHS, NON_ROUTE_PUBLIC_PATHS, PublicPath, public_surface,
    render_gateway_module,
)
from oc_app.http_api.routes import HANDS_CONTROL_ROUTES, HUMAN_ROUTES


REPO = Path(__file__).resolve().parents[2]
GENERATED = REPO / "cockpit" / "gateway" / "src" / "public-surface.generated.ts"

#: Everything that runs on a user's machine and talks to the OC App endpoint.
#: Hand providers talk to their own private Provider endpoints and are out of
#: scope.
CLIENT_SOURCES = (
    *sorted((REPO / "distribution" / "client").rglob("*.py")),
    REPO / "distribution" / "cli" / "oc",
)
_CALLED_PATH = re.compile(r"(?<![A-Za-z0-9_.-]/)(/(?:v1|bundle|mcp)(?:/[A-Za-z0-9_.-]+)*/?)")



def _covered(path: str, surface: tuple[PublicPath, ...]) -> bool:
    return any(entry.covers(path) or (entry.match == "prefix" and path + "/" == entry.path)
               for entry in surface)


def _client_calls() -> dict[str, set[str]]:
    calls: dict[str, set[str]] = {}
    for source in CLIENT_SOURCES:
        text = source.read_text(encoding="utf-8")
        for match in _CALLED_PATH.finditer(text):
            calls.setdefault(match.group(1), set()).add(str(source.relative_to(REPO)))
    return calls


def _generated_is_current() -> None:
    assert GENERATED.read_text(encoding="utf-8") == render_gateway_module(), (
        "cockpit/gateway/src/public-surface.generated.ts is stale; run "
        "tools/gateway/generate_public_surface.py"
    )


def _client_calls_are_declared() -> None:
    surface = public_surface()
    calls = _client_calls()
    assert "/v1/project-binding" in calls, "the scan no longer sees Client call sites"
    missing = {
        path: sorted(sources) for path, sources in calls.items()
        if not _covered(path, surface) and path not in DIRECT_ONLY_CLIENT_PATHS
    }
    assert not missing, (
        "Client calls paths the public gateway will not forward. Mark the route "
        f"ApiRoute(public=True), declare it in public_surface.py, or declare it "
        f"direct-only with a reason: {missing}"
    )
    stale = sorted(path for path in DIRECT_ONLY_CLIENT_PATHS if path not in calls)
    assert not stale, f"direct-only declarations no Client calls any more: {stale}"
    leaked = sorted(path for path in DIRECT_ONLY_CLIENT_PATHS if _covered(path, surface))
    assert not leaked, f"direct-only paths are also public: {leaked}"


def _entries_have_handlers() -> None:
    routed = {route.path for route in (*HUMAN_ROUTES, *HANDS_CONTROL_ROUTES)}
    for route in (*HUMAN_ROUTES, *HANDS_CONTROL_ROUTES):
        assert not route.public or route.path in routed
    for entry in NON_ROUTE_PUBLIC_PATHS:
        if entry.path == "/mcp":
            continue  # served by the Contexture host itself
        probe = entry.path + "x" if entry.match == "prefix" else entry.path
        assert path_owner(probe) is not None, (
            f"public path {entry.path} reaches no App application and would 404 upstream"
        )
    anonymous = [entry.path for entry in public_surface() if entry.auth == "anonymous"]
    assert all(path not in routed for path in anonymous), (
        "an ApiRoute may never be anonymous on the public gateway"
    )


def check() -> None:
    _generated_is_current()
    _client_calls_are_declared()
    _entries_have_handlers()


def main() -> int:
    check()
    print(f"public surface: {len(public_surface())} gateway entries match App declarations "
          f"and every Client call site")
    return 0


if __name__ == "__main__":
    sys.exit(main())
