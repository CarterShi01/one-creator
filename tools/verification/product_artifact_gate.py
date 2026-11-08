"""Product boundary gate: source, staged payload or exported image tar.

No application imports, credentials, Docker builds or registry writes. Image mode
inspects a local/pulled image via docker create/export (never runs its entrypoint).
"""
from __future__ import annotations

import argparse
from email.parser import BytesParser
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from deployment.product_sources import (  # noqa: E402
    MANIFEST, ProductBoundaryError, digest, forbidden_path, matches, policy, regular, select, violations,
)

NATIVE = (".so", ".pyd", ".dll", ".pyc", ".pyo", ".a", ".o", ".whl", ".zip")


def inspect_files(files: dict[str, bytes], *, payload: bool = True,
                  expected_receipts: dict[str, dict] | None = None) -> dict:
    rules = policy()
    errors = []
    listed = {}
    receipts = [n for n in files if re.fullmatch(r"product-files-(oc-app|installer)\.json", n)]
    if payload and not receipts:
        errors.append("missing product file inventory")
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
            if path not in files or digest(files[path]) != expected:
                errors.append(f"inventory content mismatch: {path}")
    if expected_receipts is not None and set(receipts) != set(expected_receipts):
        errors.append("trusted inventory set mismatch")
    dependencies = set()
    for name, data in files.items():
        lower = name.lower()
        if forbidden_path(name, rules) or "hermes-home" in lower.split("/"):
            errors.append(f"dedicated payload path: {name}")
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
    import yaml
    rules = policy()
    compose = yaml.safe_load((root / "deployment/personal/compose.yaml").read_text())
    if set(compose["services"]) != set(rules["services"]):
        raise ProductBoundaryError("product service set differs from the reviewed Personal profile")
    for payload in ["oc-app", "installer"]:
        source = (root / f"deployment/personal/{payload}.Dockerfile").read_text()
        if f"--payload {payload} --destination /product" not in source:
            raise ProductBoundaryError("Dockerfile bypasses source selection")
        runtime = source.rsplit(" AS runtime", 1)[-1]
        for line in runtime.splitlines():
            if line.startswith("COPY ") and not line.startswith("COPY --from="):
                raise ProductBoundaryError("unselected runtime COPY")
    ignore = (root / ".dockerignore").read_text().splitlines()
    if "hermes" not in ignore:
        raise ProductBoundaryError("root context exposes Hermes engine")
    for kind in ("oc-app", "installer", "panel", "edge"):
        dockerfile = (root / f"deployment/personal/{kind}.Dockerfile").read_text()
        for line in dockerfile.splitlines():
            if not re.match(r"\s*(COPY|ADD)\s", line, re.I):
                continue
            tokens = shlex.split(line, comments=True)
            if not tokens or tokens[0].upper() not in {"COPY", "ADD"}:
                continue
            if any(t.startswith("--from=") for t in tokens):
                continue
            if tokens[0].upper() == "ADD" or any(
                    resource not in rules["build_resources"][kind] for resource in tokens[1:-1]):
                raise ProductBoundaryError("unreviewed or broad build resource COPY")
    return {"services": rules["services"]}


def exported_image(archive: Path, kind: str, expected_receipts: dict[str, dict] | None = None) -> dict:
    owned = {}
    external = {}
    with tarfile.open(archive) as stream:
        for item in stream:
            name = item.name.removeprefix("./")
            if ".." in Path(name).parts or name.startswith("/"):
                raise ProductBoundaryError("unsafe image member")
            own = name.startswith("opt/contextoctopus/")
            if any(part.lower() in {"hermes", "hermes-home", "founder-ambient"} for part in name.split("/")):
                raise ProductBoundaryError(f"dedicated image path: {name}")
            relevant = (own or name.startswith(("app/", "usr/share/nginx/html/", "opt/python/"))
                        or name.lower().endswith((".dist-info/metadata", "/package.json", "/package-lock.json")))
            if not relevant or item.isdir():
                continue
            if not item.isfile():
                raise ProductBoundaryError(f"image payload link/special file: {name}")
            if item.size > 64 * 1024 * 1024:
                raise ProductBoundaryError("oversized product member")
            data = stream.extractfile(item).read()
            target = name.removeprefix("opt/contextoctopus/") if own else name
            table = owned if own else external
            if target in table:
                raise ProductBoundaryError("duplicate artifact member")
            table[target] = data
    if kind in {"oc-app", "installer"} and not owned:
        raise ProductBoundaryError("image has no product payload")
    if kind == "installer" and "product-files-installer.json" not in owned:
        raise ProductBoundaryError("installer inventory missing")
    if kind in {"oc-app", "installer"} and expected_receipts is None:
        raise ProductBoundaryError("image verification requires trusted source receipts")
    result = inspect_files(owned, expected_receipts=expected_receipts) if owned else {}
    result["external"] = inspect_files(external, payload=False)
    if not owned and not external:
        raise ProductBoundaryError("empty exported artifact")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--source", action="store_true")
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--image")
    parser.add_argument("--kind", choices=["oc-app", "installer", "panel", "edge"], default="oc-app")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--platform", choices=["linux/amd64", "linux/arm64"])
    parser.add_argument("--expected-receipts", type=Path,
                        help="CI-owned receipts generated before building; never from the image")
    args = parser.parse_args()
    try:
        result = {}
        if args.source:
            from product_source_boundary import check as check_source_boundary
            result["source_boundary"] = check_source_boundary(args.root)
            result["contract"] = check_contract(args.root)
            for kind in ["oc-app", "installer"]:
                result[kind] = select(args.root, kind)[0]
        elif args.directory:
            files = {p.relative_to(args.directory).as_posix(): regular(
                args.directory, p.relative_to(args.directory).as_posix()).read_bytes()
                for p in args.directory.rglob("*") if not p.is_dir()}
            result = inspect_files(files)
        elif args.image:
            expected = (json.loads(args.expected_receipts.read_text())
                        if args.expected_receipts else None)
            if args.kind in {"oc-app", "installer"} and expected is None:
                raise ProductBoundaryError("--expected-receipts required for Python images")
            platform = ["--platform", args.platform] if args.platform else []
            container = subprocess.check_output(["docker", "create", *platform, args.image], text=True).strip()
            try:
                with tempfile.TemporaryDirectory() as temp:
                    archive = Path(temp) / "image.tar"
                    subprocess.run(["docker", "export", "--output", str(archive), container], check=True)
                    result = exported_image(archive, args.kind, expected)
            finally:
                subprocess.run(["docker", "rm", container], check=True, stdout=subprocess.DEVNULL)
        else:
            parser.error("choose --source, --directory or --image")
        if args.report:
            args.report.write_text(json.dumps(result, sort_keys=True) + "\n")
        print(json.dumps({"ok": True, "checks": list(result)}, sort_keys=True))
        return 0
    except (ProductBoundaryError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(str(error))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
