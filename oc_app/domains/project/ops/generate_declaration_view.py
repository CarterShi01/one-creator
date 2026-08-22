#!/usr/bin/env python3
"""Generate the OC App Project declaration view from Project declarations.
layer.

Every downstream consumer reads this one file instead of parsing declaration data
itself, so the normalization rules (board defaulting to the slug, exposure
defaulting to private) are written once.

The fields align with the cockpit contract's ProjectRecord, plus `description` for
the routing surface. Whether the snapshot lets description out is the egress
boundary's decision, not this view's — this file stays on the private side.

Usage: python3 oc_app/domains/project/ops/generate_declaration_view.py [--check]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
OUT = os.path.join(REPO, ".gen", "oc-app-project-declarations.v1.json")
if REPO not in sys.path:
    sys.path.insert(0, REPO)
from oc_app.domains.project.infrastructure import declarations as pres  # noqa: E402


def build():
    views = pres.load_projects()
    out = {
        "schema_version": 1,
        "source": "oc_app/domains/project/infrastructure/declaration_data/<slug>.yaml",
        "projects": views,
    }
    return out


def canonical(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    out = build()
    expected = canonical(out)
    if args.check:
        actual = open(OUT, encoding="utf-8").read() if os.path.isfile(OUT) else ""
        if actual.replace("\r\n", "\n") != expected:
            print("ERROR generated Project view drift: %s" % OUT)
            return 1
        print("PASS Project view is current")
        return 0
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(expected)
    pub = sum(1 for p in out["projects"] if p.get("exposure") == "public")
    print(f"✓ wrote {os.path.relpath(OUT, REPO)} — {len(out['projects'])} projects ({pub} public)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
