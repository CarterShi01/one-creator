"""Product boundary gate: source selection and the staged product of a runtime bundle.

No application imports, credentials, builds or network access.  ``--directory``
inspects the ``product/`` directory of a built bundle (or any staged payload).
A bundle product must be protected (``deployment/native/protect.py``): no
Python source, one native library that matches its receipt, and bytecode only
for the modules the receipt declares interpreted.  ``--allow-source`` accepts
a development payload that still carries its sources.
"""
from __future__ import annotations

import argparse
from email.parser import BytesParser
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from deployment.product_sources import (  # noqa: E402
    MANIFEST, ProductBoundaryError, digest, forbidden_path, matches, policy, regular, select, violations,
)

NATIVE = (".so", ".pyd", ".dll", ".pyc", ".pyo", ".a", ".o", ".whl", ".zip")
PROTECTION_RECEIPT = "product-protection.json"
PROTECTION_SCHEMA = "contextoctopus.product-protection/1"
LIBRARY_NAMES = ("_oc_native.so", "_oc_native.pyd")
#: The host-control facade ships beside the product and is protected with it.
FACADE_SOURCES = ("facade/desktop/__init__.py", "facade/desktop/runtime.py")


def protected_artifacts(files: dict[str, bytes], inventory: dict[str, str]) -> tuple[set[str], list[str]]:
    """What a protected product may contain in place of its reviewed sources."""
    errors: list[str] = []
    try:
        receipt = json.loads(files[PROTECTION_RECEIPT])
        library = receipt["library"]
        modules = receipt["modules"]
        assert receipt["schema"] == PROTECTION_SCHEMA and isinstance(modules, dict)
        assert library["file"] in LIBRARY_NAMES
    except (KeyError, TypeError, ValueError, AssertionError):
        return set(), ["protection receipt is invalid"]
    allowed = {PROTECTION_RECEIPT, library["file"]}
    if library["file"] not in files or digest(files[library["file"]]) != library.get("sha256"):
        errors.append("native library does not match the protection receipt")
    sources = {name: expected for name, expected in inventory.items() if name.endswith(".py")}
    compiled = {name: entry for name, entry in modules.items() if not name.startswith("facade/")}
    if set(modules) - set(compiled) - set(FACADE_SOURCES):
        errors.append("protection receipt lists an unknown facade module")
    for name in sorted(set(sources) ^ set(compiled)):
        errors.append(f"reviewed source and protected module sets differ: {name}")
    for name, entry in compiled.items():
        if not isinstance(entry, dict) or entry.get("tier") not in {"native", "interpreted"}:
            errors.append(f"protection receipt entry is invalid: {name}")
            continue
        if name in sources and entry.get("sha256") != sources[name]:
            errors.append(f"protected module was not built from the reviewed source: {name}")
        bytecode = name[:-3] + ".pyc"
        if entry["tier"] == "interpreted" or name.count("/") == 1 and name.endswith("/__init__.py"):
            # Interpreted modules, and the placeholder that loads the library
            # when a top-level package is imported first.
            allowed.add(bytecode)
            if bytecode not in files:
                errors.append(f"protected module has no bytecode: {name}")
    return allowed, errors


SOURCE_MAP_DIRECTIVE = re.compile(rb"sourceMappingURL\s*=\s*data:", re.I)


def inspect_distributable(root: Path) -> dict:
    """Reject source disclosure and bytes unreadable by the service account."""
    if not root.is_dir():
        raise ProductBoundaryError(f"distributable directory does not exist: {root}")
    maps = []
    inline_maps = []
    unreadable = []
    file_count = 0
    for path in (root, *root.rglob("*")):
        if path.is_symlink():
            continue
        mode = path.stat().st_mode & 0o777
        relative = "." if path == root else path.relative_to(root).as_posix()
        if path.is_dir() and mode & 0o005 != 0o005:
            unreadable.append(relative)
        if not path.is_file():
            continue
        file_count += 1
        if mode & 0o004 != 0o004:
            unreadable.append(relative)
        if path.suffix.lower() == ".map":
            maps.append(relative)
        elif path.suffix.lower() in {".js", ".mjs", ".cjs", ".css", ".html"}:
            if SOURCE_MAP_DIRECTIVE.search(path.read_bytes()):
                inline_maps.append(relative)
    errors = [*(f"distributable source map: {name}" for name in maps),
              *(f"inline distributable source map: {name}" for name in inline_maps),
              *(f"runtime path is unreadable by the service account: {name}"
                for name in unreadable)]
    if errors:
        raise ProductBoundaryError("\n".join(sorted(errors)))
    return {"file_count": file_count, "source_maps": 0}


def inspect_files(files: dict[str, bytes], *, payload: bool = True,
                  expected_receipts: dict[str, dict] | None = None) -> dict:
    rules = policy()
    errors = []
    listed = {}
    receipts = [n for n in files if re.fullmatch(r"product-files-(oc-app|native)\.json", n)]
    if payload and not receipts:
        errors.append("missing product file inventory")
    protected = payload and PROTECTION_RECEIPT in files
    artifacts: set[str] = set()
    for name in receipts:
        receipt = json.loads(files[name])
        if expected_receipts is not None and receipt != expected_receipts.get(name):
            errors.append(f"inventory differs from trusted source receipt: {name}")
        validate_inventory_selection(receipt)
        if receipt.get("manifest_sha256") != digest(MANIFEST.read_bytes()):
            errors.append("inventory manifest does not match release policy")
        if receipt.get("schema") != rules["schema"]:
            errors.append("inventory schema mismatch")
        for path, expected in receipt.get("files", {}).items():
            if path in listed:
                errors.append(f"duplicate inventory path: {path}")
            listed[path] = expected
            if protected and path.endswith(".py"):
                if path in files:
                    errors.append(f"Python source in a protected product: {path}")
            elif path not in files or digest(files[path]) != expected:
                errors.append(f"inventory content mismatch: {path}")
    if protected:
        artifacts, problems = protected_artifacts(files, listed)
        errors.extend(problems)
    if expected_receipts is not None and set(receipts) != set(expected_receipts):
        errors.append("trusted inventory set mismatch")
    dependencies = set()
    for name, data in files.items():
        lower = name.lower()
        if forbidden_path(name, rules) or "hermes-home" in lower.split("/"):
            errors.append(f"dedicated payload path: {name}")
        if name in artifacts:
            continue
        if payload and name not in receipts and name not in listed:
            errors.append(f"unlisted product file: {name}")
        if lower.endswith(NATIVE) or re.search(r"\.so(?:\.|$)", lower):
            if payload:
                errors.append(f"unreviewed compiled/archive product artifact: {name}")
        if lower.endswith((".py", ".json", ".yaml", ".yml", ".sh", ".ps1", "/oc")):
            errors.extend(f"{name}: {e}" for e in violations(name, data, rules)
                          if payload or "unreviewed dynamic import" not in e)
        if lower.endswith((".js", ".mjs", ".html")):
            if any(marker.encode() in data for marker in rules["bundle_signatures"]):
                errors.append(f"dedicated cockpit bundle: {name}")
        if lower.endswith(".dist-info/metadata"):
            metadata = BytesParser().parsebytes(data)
            package = metadata.get("Name", "")
            dependencies.add(re.sub(r"[-_.]+", "-", package).lower())
            dependencies.update(re.sub(r"[-_.]+", "-", re.split(r"[\s\[(<>=!;]", requirement)[0]).lower()
                                for requirement in metadata.get_all("Requires-Dist", []))
        if not payload and (lower.endswith(NATIVE) or re.search(r"\.so(?:\.|$)", lower)):
            if any(marker in data.lower() for marker in (b"hermes.instances", b"hermes.api", b"hermesresident", b"hermesschedule")):
                errors.append(f"dedicated compiled dependency: {name}")
        if lower.endswith(("package.json", "package-lock.json")):
            package = json.loads(data)
            dependencies.update(package.get("dependencies", {}))
            dependencies.update(package.get("optionalDependencies", {}))
            dependencies.update(p.removeprefix("node_modules/") for p in package.get("packages", {}) if p)
    for package in dependencies:
        if package in rules["forbidden_dependencies"] or package.startswith("@hermes/"):
            errors.append(f"dedicated registry dependency: {package}")
    if errors:
        raise ProductBoundaryError("\n".join(sorted(set(errors))))
    return {"file_count": len(files), "dependencies": sorted(dependencies),
            "inventory": {n: digest(d) for n, d in sorted(files.items())}}


def validate_inventory_selection(receipt: dict) -> None:
    """A hash inventory is not authority to add an excluded adapter."""
    rules = policy()
    kind = receipt.get("payload")
    if kind not in rules["payloads"]:
        raise ProductBoundaryError("unknown inventory payload")
    for name in receipt.get("files", {}):
        if forbidden_path(name, rules):
            raise ProductBoundaryError(f"inventory dedicated path: {name}")
        if kind == "oc-app" and name.startswith("contexture/"):
            continue
        if (not any(matches(name, p) for p in rules["payloads"][kind]["include"])
            or any(matches(name, p) for p in rules["exclude"])):
            raise ProductBoundaryError(f"inventory path outside product selection: {name}")


def check_contract(root: Path) -> dict:
    """The runtime bundle is assembled only from reviewed, selected sources."""
    rules = policy()
    services = (root / "deployment/native/services.py").read_text(encoding="utf-8")
    declared = set(re.findall(r'^\s+name="([a-z-]+)",$', services, re.M))
    if declared != set(rules["services"]):
        raise ProductBoundaryError("product service set differs from the reviewed runtime")
    builder = (root / "deployment/native/build_bundle.py").read_text(encoding="utf-8")
    for payload in rules["payloads"]:
        if f'stage(REPO, "{payload}"' not in builder:
            raise ProductBoundaryError("the bundle builder bypasses source selection")
    if "shutil.copytree(REPO" in builder or "copytree(REPO" in builder:
        raise ProductBoundaryError("the bundle builder copies unselected sources")
    for lock in ("core.lock", "omnigent.lock", "python.json", "edge.json"):
        if not (root / "deployment/native/locks" / lock).is_file():
            raise ProductBoundaryError(f"missing dependency pin: {lock}")
    if "--require-hashes" not in builder:
        raise ProductBoundaryError("dependency environments must be hash-locked")
    return {"services": rules["services"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--source", action="store_true")
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--allow-source", action="store_true",
                        help="accept a development payload that carries Python sources")
    parser.add_argument("--bundle-directory", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        result = {}
        if args.source:
            from product_source_boundary import check as check_source_boundary
            result["source_boundary"] = check_source_boundary(args.root)
            result["contract"] = check_contract(args.root)
            for kind in policy()["payloads"]:
                result[kind] = select(args.root, kind)[0]
        elif args.directory:
            files = {p.relative_to(args.directory).as_posix(): regular(
                args.directory, p.relative_to(args.directory).as_posix()).read_bytes()
                for p in args.directory.rglob("*")
                # Bytecode is produced by the bundle builder from these sources.
                if not p.is_dir() and "__pycache__" not in p.parts}
            if PROTECTION_RECEIPT not in files and not args.allow_source:
                raise ProductBoundaryError(
                    "the product is not protected: it ships Python sources (see --allow-source)")
            result = inspect_files(files)
        elif args.bundle_directory:
            result = inspect_distributable(args.bundle_directory)
        else:
            raise ProductBoundaryError("choose --source, --directory or --bundle-directory")
    except (ProductBoundaryError, OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    if args.report:
        args.report.write_text(json.dumps(result, sort_keys=True) + "\n")
    print(json.dumps({key: (value if not isinstance(value, dict) or len(value) < 8 else "ok")
                      for key, value in result.items()}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
