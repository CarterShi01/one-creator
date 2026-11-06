"""Small repo-less CLI over the same validated execution adapter catalog."""
import argparse
import json

from hands.adapters import adapter, adapters, public_catalog

# This product distributes these execution adapters. Other native engines may
# still exist in historical metadata without becoming product install targets.
PRODUCT_ADAPTER_IDS = frozenset({"pi", "codex", "claude-code", "copilot"})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("list", "resolve", "binaries"))
    parser.add_argument("name", nargs="?")
    args = parser.parse_args()
    try:
        if args.command == "resolve":
            selected = adapter(args.name or "")
            if selected.id not in PRODUCT_ADAPTER_IDS:
                raise ValueError("external adapter is not distributed by this product")
            print(selected.name)
        elif args.command == "binaries":
            print("\n".join(dict.fromkeys(row.binary for row in adapters()
                if row.binary and row.id in PRODUCT_ADAPTER_IDS)))
        else:
            print(json.dumps({"schema": "oc.agent-adapters/1", "adapters": [row
                for row in public_catalog() if row["hand"] in PRODUCT_ADAPTER_IDS]}))
        return 0
    except ValueError as error:
        parser.exit(64, f"{error}\n")


if __name__ == "__main__":
    raise SystemExit(main())