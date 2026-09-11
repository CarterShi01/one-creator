#!/usr/bin/env python3
"""Read-only forensic plan. Output includes private paths/hashes: protect it.

No cleanup option: deletion/restore needs a separate approved owner operation.
Safe on frozen read-only mounts; does not create FileStore locks.
"""
import argparse
import json
from pathlib import Path
from storage.file_recovery import plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(plan(args.root), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()