#!/usr/bin/env python3
"""Generate the agentgateway config from its static routes.

Team's external-tool bindings (``/bindings/<id>`` routes) were removed in
2026-11 together with OC's gateway channel, so only the static routes in
``static-routes.yaml`` (such as ``/cto``) remain.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import yaml


ROOT = Path(__file__).resolve().parents[2]
GATEWAY = ROOT / "substrate" / "tool_access" / "gateway"


def build_config(*, admin_addr: str = "0.0.0.0:15000", port: int = 3000) -> dict:
    routes = []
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
    checks = {
        "没有 Team binding 路由": not any(path.startswith("/bindings/") for path in by_path),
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
            print(f"✓ {args.check} 与静态路由同步")
            return 0
        print(f"✗ {args.check} 与静态路由漂移")
        return 1
    if args.out:
        args.out.write_text(rendered, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
