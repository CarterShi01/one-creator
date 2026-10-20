#!/usr/bin/env python3
"""Generate the public gateway allowlist from the OC App's public surface.

The gateway must never keep its own copy of which App paths are public; it
imports the module written here. Edit ``oc_app/http_api/public_surface.py`` or
``ApiRoute(public=True)`` and regenerate.

Usage: python3 tools/gateway/generate_public_surface.py [--check]
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(REPO, "cockpit", "gateway", "src", "public-surface.generated.ts")
if REPO not in sys.path:
    sys.path.insert(0, REPO)
from oc_app.http_api.public_surface import render_gateway_module  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="fail instead of writing when the module is stale")
    args = parser.parse_args(argv)
    body = render_gateway_module()
    try:
        with open(OUT, encoding="utf-8") as stream:
            current = stream.read()
    except FileNotFoundError:
        current = None
    if args.check:
        if current != body:
            print(f"stale: {os.path.relpath(OUT, REPO)}; run {os.path.relpath(__file__, REPO)}",
                  file=sys.stderr)
            return 1
        print("public gateway surface is current")
        return 0
    if current != body:
        with open(OUT, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(body)
        print(f"wrote {os.path.relpath(OUT, REPO)}")
    else:
        print("public gateway surface is current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
