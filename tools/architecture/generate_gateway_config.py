#!/usr/bin/env python3
"""Generate agentgateway routes from Team bindings and deployment targets.

Team owns stable binding identity, route and frozen tool contract. Substrate
owns endpoints and backend credentials. Joining those declarations here keeps
deployment facts out of Team and makes gateway drift mechanically checkable.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import sys

import yaml


ROOT = Path(__file__).resolve().parents[2]
GATEWAY = ROOT / "substrate" / "tool_access" / "gateway"
sys.path.insert(0, str(ROOT))

from oc_app.capabilities.team.external_mcp.catalog import declared_bindings  # noqa: E402


def _targets() -> dict[str, dict]:
    payload = yaml.safe_load((GATEWAY / "targets.yaml").read_text(encoding="utf-8")) or {}
    targets = payload.get("targets") or {}
    if not isinstance(targets, dict):
        raise ValueError("gateway targets.yaml must contain a targets mapping")
    return targets


def _authz(target: str, names: list[str]) -> list[str]:
    return [
        f'mcp.tool.target == "{target}" && mcp.tool.name == "{name}"'
        for name in sorted(names)
    ]


def _binding_route(binding, target: dict) -> dict:
    contract = binding.load_contract()
    route = {
        "matches": [{"path": {"pathPrefix": binding.route}}],
        "backends": [{"mcp": {"targets": [{
            "name": binding.target,
            "mcp": {"host": str(target["host"])},
        }]}}],
        "policies": {
            # OC App is the sole runtime client of these stable routes. The
            # default location is Authorization: Bearer <key>.
            "apiKey": {"keys": [{"key": "$OC_GATEWAY_TOKEN"}], "mode": "strict"},
            "mcpAuthorization": {
                "rules": _authz(binding.target, [str(tool["name"]) for tool in contract["tools"]]),
            },
        },
    }
    backend_policies = deepcopy(target.get("policies") or {})
    if backend_policies:
        route["backends"][0]["mcp"]["targets"][0]["policies"] = backend_policies
    return route


def build_config(*, admin_addr: str = "0.0.0.0:15000", port: int = 3000) -> dict:
    targets = _targets()
    routes = []
    for binding in declared_bindings():
        target = targets.get(binding.target)
        if not target or not target.get("host"):
            raise ValueError(f"binding {binding.binding_id!r} has no deployment target")
        routes.append(_binding_route(binding, target))

    static_path = GATEWAY / "static-routes.yaml"
    if static_path.is_file():
        routes.extend((yaml.safe_load(static_path.read_text(encoding="utf-8")) or {}).get("routes", []))
    paths = [row["matches"][0]["path"]["pathPrefix"] for row in routes]
    if len(paths) != len(set(paths)):
        raise ValueError("gateway route paths must be unique")
    return {
        "config": {"adminAddr": admin_addr},
        "binds": [{"port": port, "listeners": [{"protocol": "HTTP", "routes": routes}]}],
    }


def _normalized(config: dict) -> str:
    return yaml.safe_dump(config, allow_unicode=True, sort_keys=False)


def _selftest() -> int:
    config = build_config()
    routes = config["binds"][0]["listeners"][0]["routes"]
    by_path = {route["matches"][0]["path"]["pathPrefix"]: route for route in routes}
    binding_routes = {
        path: route for path, route in by_path.items() if path.startswith("/bindings/")
    }
    checks = {
        "Windows 三个 binding 均进入 gateway": all(
            f"/bindings/{name}" in by_path for name in ("a-browser", "a-win", "a-cu")
        ),
        "共享 curated binding 进入 gateway": all(
            f"/bindings/{name}" in by_path
            for name in ("context7", "github-mcp", "playwright")
        ),
        "Lark binding 经 Information Officer 进入 gateway": "/bindings/lark" in by_path,
        "Lark 上游不继承 gateway Authorization": (
            by_path.get("/bindings/lark", {})
            .get("backends", [{}])[0]
            .get("mcp", {})
            .get("targets", [{}])[0]
            .get("policies", {})
            .get("requestHeaderModifier", {})
            .get("remove") == ["authorization"]
        ),
        "Cointent binding 进入 gateway": "/bindings/cointent" in by_path,
        "每条 binding route 都是单 target": all(
            len(route["backends"][0]["mcp"]["targets"]) == 1
            for route in binding_routes.values()
        ),
        "每条 binding route 都启用认证与精确工具授权": all(
            route.get("policies", {}).get("apiKey", {}).get("mode") == "strict"
            and bool(route.get("policies", {}).get("mcpAuthorization", {}).get("rules"))
            for route in binding_routes.values()
        ),
        "静态 /cto 路由保留": "/cto" in by_path,
        "路径全局唯一": len(by_path) == len(routes),
    }
    for name, passed in checks.items():
        print(("✓" if passed else "✗"), name)
    return 0 if all(checks.values()) else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    parser.add_argument("--check", nargs="?", const=GATEWAY / "config.yaml", type=Path)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return _selftest()
    rendered = _normalized(build_config())
    if args.check is not None:
        have = args.check.read_text(encoding="utf-8") if args.check.is_file() else ""
        if yaml.safe_load(have) == yaml.safe_load(rendered):
            print(f"✓ {args.check} 与 Team McpBinding 同步")
            return 0
        print(f"✗ {args.check} 与 Team McpBinding 漂移")
        return 1
    if args.out:
        args.out.write_text(rendered, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
