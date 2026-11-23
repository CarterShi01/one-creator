#!/usr/bin/env python3
"""Compile the native OC App capability manifest used by Distribution."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from oc_app.modules.system.distribution.adapters.capability_manifest import build


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", default=".gen/oc-app-capability-manifest.v2.json")
    args = parser.parse_args()
    output = Path(args.out)
    rendered = json.dumps(build(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.check:
        if not output.is_file() or output.read_text(encoding="utf-8") != rendered:
            print(f"✗ OC App capability manifest is stale: {output}")
            return 1
        print(f"✓ OC App capability manifest is up to date: {output}")
        return 0
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")
    print(f"✓ wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
