"""Process host for offline administration of the managed Runtime graph."""

from __future__ import annotations

import argparse
import asyncio
import json

from oc_app.bootstrap.graph_admin import run
from oc_app.bootstrap.graph_managed import ManagedGraphSettings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Managed Runtime graph administration")
    parser.add_argument("command", choices=("seed", "status", "doctor", "export", "promote",
                                             "migration-export", "migrate", "import-expertcompose",
                                             "compatibility", "upgrade-core"))
    parser.add_argument("--bundle", help="promote: bundle file from another instance")
    parser.add_argument("--base", default="1", help="promote: common base revision (default: seed)")
    parser.add_argument("--release-id", help="upgrade-core: bounded product release id")
    args = parser.parse_args(argv)
    settings = ManagedGraphSettings.from_env()
    if settings.mode != "managed":
        print(json.dumps({"ok": False, "error": "configure OC_GRAPH_STORE or the Storage Catalog root"}))
        return 2
    result = asyncio.run(run(args.command, settings, bundle_path=args.bundle, base=args.base,
                             release_id=args.release_id))
    if args.command in {"export", "migration-export"} and result.get("ok"):
        print(json.dumps(result["bundle"], ensure_ascii=False, sort_keys=True))
        return 0
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
