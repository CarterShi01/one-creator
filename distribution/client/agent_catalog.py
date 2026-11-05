"""Small repo-less CLI over the same validated execution adapter catalog."""
import argparse
import json

from hands.adapters import adapter, adapters, public_catalog


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("list", "resolve", "binaries"))
    parser.add_argument("name", nargs="?")
    parser.add_argument("--include-mock", action="store_true",
                        help="explicitly include legacy Hermes mock adapters")
    args = parser.parse_args()
    try:
        if args.command == "resolve":
            selected = adapter(args.name or "")
            if selected.name == "hermes" and not args.include_mock:
                raise ValueError("Hermes is an independent mock; use explicit --include-mock")
            print(selected.name)
        elif args.command == "binaries":
            print("\n".join(dict.fromkeys(row.binary for row in adapters()
                if row.binary and (args.include_mock or row.name != "hermes"))))
        else:
            print(json.dumps({"schema": "oc.agent-adapters/1", "adapters": [row
                for row in public_catalog() if args.include_mock or row["agent"] != "hermes"]}))
        return 0
    except ValueError as error:
        parser.exit(64, f"{error}\n")


if __name__ == "__main__":
    raise SystemExit(main())