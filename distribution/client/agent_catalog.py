"""Small repo-less CLI over the same validated execution adapter catalog."""
import argparse
import json

from hands.adapters import adapter, adapters, public_catalog


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("list", "resolve", "binaries"))
    parser.add_argument("name", nargs="?")
    args = parser.parse_args()
    try:
        if args.command == "resolve":
            print(adapter(args.name or "").name)
        elif args.command == "binaries":
            print("\n".join(dict.fromkeys(row.binary for row in adapters() if row.binary)))
        else:
            print(json.dumps({"schema": "oc.agent-adapters/1", "adapters": public_catalog()}))
        return 0
    except ValueError as error:
        parser.exit(64, f"{error}\n")


if __name__ == "__main__":
    raise SystemExit(main())