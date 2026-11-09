"""``python -m deployment.native`` — operate this computer's native OC.

Every command prints one JSON document.  ``run`` is the long-running
supervisor (normally launched by ``start`` or the desktop application).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from deployment.native import control
from deployment.native.bundle import BundleError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m deployment.native", description=__doc__)
    parser.add_argument("command", choices=(
        "create", "run", "start", "stop", "status", "doctor", "owner-continue", "set-address",
        "backup", "restore", "uninstall"))
    parser.add_argument("--public-host",
                        help="create/set-address: the server's public IP or a domain (private cloud)")
    parser.add_argument("--public-workbench-host",
                        help="create: optional distinct Workbench domain when port 8443 is occupied")
    parser.add_argument("--edge-bind-address",
                        help="create/set-address: concrete server IPv4 interface for HTTPS")
    parser.add_argument("--local", action="store_true",
                        help="set-address: reachable from this computer only")
    parser.add_argument("--root", type=Path, help="Instance directory (default: per-user)")
    parser.add_argument("--official-home", help="override the official Home origin")
    parser.add_argument("--handoff-public-key-file", type=Path,
                        help="PEM public key of the official Home handoff (offline setup)")
    parser.add_argument("--no-wait", action="store_true", help="start: do not wait for ready")
    parser.add_argument("--archive", type=Path, help="backup/restore archive path")
    parser.add_argument("--delete-data", action="store_true",
                        help="uninstall: also delete private business data")
    parser.add_argument("--confirm", action="store_true", help="confirm a destructive action")
    args = parser.parse_args(argv)
    root = args.root.resolve() if args.root else None
    try:
        if args.command == "run":
            return control.run(root)
        if args.command == "create":
            key = None
            if args.handoff_public_key_file:
                import base64
                key = base64.b64encode(args.handoff_public_key_file.read_bytes()).decode("ascii")
            result = control.create(root, official_home=args.official_home,
                                    handoff_public_key_b64=key, public_host=args.public_host,
                                    public_workbench_host=args.public_workbench_host,
                                    edge_bind_address=args.edge_bind_address)
        elif args.command == "set-address":
            if bool(args.public_host) == bool(args.local):
                raise control.NativeError("invalid_request",
                                          "set-address needs exactly one of --public-host or --local")
            result = control.set_address(
                root, None if args.local else args.public_host,
                edge_bind_address=args.edge_bind_address)
        elif args.command == "start":
            result = control.start(root, wait=not args.no_wait)
        elif args.command == "stop":
            result = control.stop(root)
        elif args.command == "status":
            result = control.status(root)
        elif args.command == "doctor":
            result = control.doctor(root)
        elif args.command == "owner-continue":
            result = control.owner_continue(root)
        else:
            from deployment.native import lifecycle
            if args.command == "backup":
                result = lifecycle.backup(root, archive=args.archive)
            elif args.command == "restore":
                if args.archive is None or not args.confirm:
                    raise control.NativeError("invalid_request",
                                              "restore requires --archive and --confirm")
                result = lifecycle.restore(root, archive=args.archive)
            else:
                if not args.confirm:
                    raise control.NativeError("invalid_request", "uninstall requires --confirm")
                result = lifecycle.uninstall(root, delete_data=args.delete_data)
    except control.NativeError as error:
        print(json.dumps({"ok": False, "code": error.code, "message": error.message},
                         ensure_ascii=False))
        return 2
    except BundleError as error:
        print(json.dumps({"ok": False, "code": "runtime_bundle_invalid", "message": str(error)},
                         ensure_ascii=False))
        return 2
    print(json.dumps({"ok": True, **result}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
