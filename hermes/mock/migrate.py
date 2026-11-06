"""Owner-only copy migration. Dry-run default; no delete, move, overwrite or SQL."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat

ROLES = ("conversation", "cron", "information", "notebook", "team")
DIRECT_COMPONENTS = ("langbot", "rsshub-poller")


def layout(path, role, source_type):
    path = checked(path)
    if role not in ROLES or source_type not in {"home", "state"}:
        raise ValueError("explicit role and source type required")
    if role == "conversation" and source_type != "home":
        raise ValueError("conversation requires a Home root, not resource state")
    home = path if source_type == "home" else path / "home"
    checked(home)
    if not home.is_dir() or not (home / "config.yaml").is_file() or (home / "config.yaml").is_symlink():
        raise ValueError("existing native Home config required; refusing fresh Home")
    if source_type == "home" and (path / "home" / "config.yaml").exists():
        raise ValueError("state root supplied as Home")
    if source_type == "state":
        if (path / "config.yaml").exists():
            raise ValueError("Home supplied as state root")
        for name in ("receipts", "workspaces"):
            if not (path / name).is_dir() or (path / name).is_symlink():
                raise ValueError("resource state requires receipts and workspaces")
    return home


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def checked(path):
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("absolute normalized path required")
    for item in (path, *path.parents):
        if item.is_symlink():
            raise ValueError("symlink path prohibited")
    return path


def inventory(source):
    source = checked(source)
    if not source.is_dir():
        raise ValueError("source directory required")
    rows = []
    hardlinks = {}
    for path in sorted(source.rglob("*")):
        info = path.lstat()
        row = {"path": path.relative_to(source).as_posix(), "mode": stat.S_IMODE(info.st_mode)}
        if stat.S_ISDIR(info.st_mode):
            row["type"] = "directory"
        elif stat.S_ISREG(info.st_mode):
            identity = (info.st_dev, info.st_ino)
            first = hardlinks.get(identity)
            if first is not None:
                row.update(type="hardlink", target=first)
            else:
                hardlinks[identity] = row["path"]
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
                with os.fdopen(fd, "rb") as stream:
                    before = os.fstat(stream.fileno())
                    sha = hashlib.file_digest(stream, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else file_hash(stream)
                    after = os.fstat(stream.fileno())
                    if (before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns):
                        raise ValueError("source changed during read")
                row.update(type="file", size=info.st_size, sha256=sha)
        elif stat.S_ISLNK(info.st_mode):
            target = os.readlink(path)
            if not _safe_link(source, path, target):
                raise ValueError("symlink escapes the native Home")
            row.update(type="symlink", target=target)
        elif stat.S_ISSOCK(info.st_mode):
            # A stopped gateway can leave a Unix socket inode behind. It is
            # transport, not durable state, so record it without recreating it.
            row["type"] = "transient-socket"
        else:
            raise ValueError("unsupported special file requires owner review")
        rows.append(row)
    return rows


def _safe_link(source, path, target):
    target_path = Path(target)
    if target_path.is_absolute():
        return (target in {"/usr/bin/python", "/usr/bin/python3"}
                or target.startswith("/home/hermes/.hermes/"))
    try:
        # Check the link's own target lexically.  resolve() follows a second
        # in-tree link as well, so a normal virtualenv chain such as
        # ``python3 -> python -> /usr/bin/python3`` was incorrectly rejected
        # even though the final absolute target is explicitly allowed above
        # and is independently inventoried.  Every link in the chain is
        # validated as its own manifest entry; lexical normalization still
        # rejects a direct ``../`` escape without dereferencing that chain.
        candidate = Path(os.path.normpath(str(path.parent / target_path)))
        return candidate.is_relative_to(source)
    except (OSError, RuntimeError, ValueError):
        return False


def _entry(root, relative):
    value = Path(str(relative))
    if value.is_absolute() or ".." in value.parts or str(value) in {"", "."}:
        raise ValueError("invalid manifest entry path")
    return root / value


def file_hash(stream):
    value = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1048576), b""):
        value.update(chunk)
    return value.hexdigest()


def plan(source, destination, *, role=None, source_type=None, direct_component=None):
    source, destination = checked(source), checked(destination)
    if destination.exists() or destination.is_relative_to(source) or source.is_relative_to(destination):
        raise ValueError("destination must be absent and independent")
    if not destination.parent.is_dir():
        raise ValueError("destination parent must already exist")
    if role and direct_component:
        raise ValueError("role and direct component are mutually exclusive")
    if role is not None:
        layout(source, role, source_type)
        if destination.name != role:
            raise ValueError("destination must be the explicit role state root")
    if direct_component is not None:
        if direct_component not in DIRECT_COMPONENTS or destination.name != direct_component:
            raise ValueError("destination must identify the explicit direct component")
    return {"schema": "hermes.copy-manifest/1", "source": str(source),
            "destination": str(destination), "delete_source": False,
            **({"role": role, "source_type": source_type} if role is not None else {}),
            **({"direct_component": direct_component} if direct_component is not None else {}),
            "source_mode": stat.S_IMODE(source.stat().st_mode), "entries": inventory(source)}


def copy(manifest, expected_digest, *, writers_stopped=False):
    if not writers_stopped or hashlib.sha256(canonical(manifest)).hexdigest() != expected_digest:
        raise ValueError("explicit stopped-writers assertion and reviewed manifest digest required")
    current = plan(manifest["source"], manifest["destination"],
                   role=manifest.get("role"), source_type=manifest.get("source_type"),
                   direct_component=manifest.get("direct_component"))
    if current != manifest:
        raise ValueError("manifest stale; no copy performed")
    source, destination = checked(manifest["source"]), checked(manifest["destination"])
    # Exclusive mkdir wins races. Failure leaves an incomplete destination for
    # owner inspection; it is never deleted or reused by this command.
    destination.mkdir(mode=0o700)
    role, source_type = manifest.get("role"), manifest.get("source_type")
    payload = destination
    if role and role != "conversation" and source_type == "home":
        payload = destination / "home"
        payload.mkdir(mode=0o700)
        for name in ("receipts", "workspaces"):
            (destination / name).mkdir(mode=0o700)
    for row in manifest["entries"]:
        src, dst = _entry(source, row["path"]), _entry(payload, row["path"])
        if row["type"] == "directory":
            dst.mkdir(mode=0o700)
            continue
        if row["type"] == "transient-socket":
            continue
        if row["type"] == "symlink":
            os.symlink(row["target"], dst)
            continue
        if row["type"] == "hardlink":
            os.link(_entry(payload, row["target"]), dst, follow_symlinks=False)
            continue
        fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW)
        out = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "rb") as reader, os.fdopen(out, "wb") as writer:
            for chunk in iter(lambda: reader.read(1048576), b""):
                writer.write(chunk)
            writer.flush()
            os.fsync(writer.fileno())
        dst.chmod(row["mode"])
    for row in reversed(manifest["entries"]):
        if row["type"] == "directory":
            (payload / row["path"]).chmod(row["mode"])
    payload.chmod(manifest["source_mode"])
    copied_entries = [row for row in manifest["entries"] if row["type"] != "transient-socket"]
    if inventory(source) != manifest["entries"] or inventory(payload) != copied_entries:
        raise ValueError("verification failed; originals preserved, inspect destination")
    if role:
        layout(destination, role, "home" if role == "conversation" else "state")
    return {"ok": True, "source_preserved": True, "destination_verified": True,
            "entries": len(manifest["entries"]),
            "transient_sockets_omitted": sum(
                row["type"] == "transient-socket" for row in manifest["entries"]
            )}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("preflight", "copy"))
    parser.add_argument("--source", type=Path)
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--confirm-manifest-sha256")
    parser.add_argument("--writers-stopped", action="store_true")
    parser.add_argument("--role", choices=ROLES)
    parser.add_argument("--source-type", choices=("home", "state"))
    parser.add_argument("--direct-component", choices=DIRECT_COMPONENTS)
    args = parser.parse_args()
    if args.action == "preflight":
        if bool(args.direct_component) == bool(args.role):
            parser.error("select either --direct-component or --role with --source-type")
        if args.role and not args.source_type:
            parser.error("--source-type is required with --role")
        if args.direct_component and args.source_type:
            parser.error("--source-type is only valid with --role")
        value = plan(args.source, args.destination, role=args.role,
                     source_type=args.source_type, direct_component=args.direct_component)
        fd = os.open(args.manifest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(value, indent=2) + "\n")
        print(json.dumps({"copy_performed": False, "manifest_sha256": hashlib.sha256(canonical(value)).hexdigest(),
                          "entries": len(value["entries"])}))
    else:
        value = json.loads(args.manifest.read_text())
        print(json.dumps(copy(value, args.confirm_manifest_sha256, writers_stopped=args.writers_stopped)))


if __name__ == "__main__":
    main()
