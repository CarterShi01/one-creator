"""Fail-closed product source selection. No imports of selected application code.

CLI: --root REPO --payload oc-app|native [--destination ABSENT_DIRECTORY].
Selection validates mixed modules before copying; failure never produces payload.
The JSON receipt records exact paths and hashes, not private file contents.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
import time

MANIFEST = Path(__file__).with_name("product-source-manifest.json")
_WINDOWS = os.name == "nt"
_WINDOWS_TRANSIENT_RENAME_ERRORS = {5, 32}


class ProductBoundaryError(ValueError):
    pass


def _publish_directory(scratch: Path, destination: Path) -> None:
    """Publish a complete payload despite brief Windows scanner locks.

    Defender and other endpoint scanners can open a freshly written file in a
    directory between the final write and MoveFileEx.  Windows reports that
    sharing race as access denied (5) or sharing violation (32).  Retry only
    those transient errors, only while the destination remains absent, and
    retain the same fail-closed directory boundary for every other failure.
    """
    for attempt in range(12):
        try:
            os.rename(scratch, destination)
            return
        except PermissionError as error:
            retryable = (_WINDOWS
                         and getattr(error, "winerror", None) in _WINDOWS_TRANSIENT_RENAME_ERRORS
                         and not destination.exists()
                         and attempt < 11)
            if not retryable:
                raise
            time.sleep(min(0.05 * (2 ** attempt), 1.0))


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def policy() -> dict:
    value = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if value["schema"] != "contextoctopus.product-source/1":
        raise ProductBoundaryError("unsupported source manifest")
    return value


def regular(root: Path, name: str) -> Path:
    """Reject links at EVERY component, including root and destination parents."""
    rel = PurePosixPath(name)
    if rel.is_absolute() or ".." in rel.parts or "\\" in name:
        raise ProductBoundaryError("unsafe relative path")
    path = root / name
    for component in [path, *path.parents]:
        if component.is_symlink():
            raise ProductBoundaryError(f"symlink boundary: {name}")
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ProductBoundaryError(f"non-regular source: {name}")
    return path


def module_name(name: str) -> str:
    return name.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


def matches(name: str, pattern: str) -> bool:
    # pathlib glob **/ also matches zero directories; fnmatch alone does not.
    if fnmatch.fnmatchcase(name, pattern):
        return True
    if "**/" in pattern:
        offset = pattern.index("**/")
        return matches(name, pattern[:offset] + pattern[offset + 3:])
    return False


def forbidden_path(name: str, rules: dict) -> bool:
    parts = PurePosixPath(name.lower()).parts
    return (any(part in rules["no_mock_roots"] for part in parts)
            or any(matches(name, p) for p in rules["legacy_dedicated_names"]))


def forbidden_import(edge: str, rules: dict) -> bool:
    roots = rules["no_mock_roots"]
    legacy = [module_name(p[:-3] if p.endswith("/**") else p)
              for p in rules["legacy_dedicated_names"]
              if "*" not in p or p.endswith("/**")]
    return (edge.split(".")[0] in roots
            or any(edge == old or edge.startswith(old + ".") for old in legacy))


def violations(name: str, data: bytes, rules: dict) -> list[str]:
    """History/docstrings and generic optional ports are NOT blanket-banned."""
    errors = []
    dedicated = set(rules["dedicated_identifiers"])
    if forbidden_path(name, rules):
        errors.append("dedicated implementation outside product boundary")
    if name.endswith(".py"):
        try:
            tree = ast.parse(data, filename=name)
        except (SyntaxError, UnicodeError):
            return ["invalid Python source"]
        package = module_name(name).split(".")
        if not name.endswith("/__init__.py"):
            package = package[:-1]
        for node in ast.walk(tree):
            imports = []
            if isinstance(node, ast.Import):
                imports = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    base = ".".join(package[:len(package) - node.level + 1] + ([base] if base else []))
                imports = [base, *[base + "." + a.name for a in node.names]]
            for edge in imports:
                if forbidden_import(edge, rules) or edge.split(".")[0] in rules.get("payload_forbidden_import_roots", ()):
                    errors.append(f"L{node.lineno}: forbidden import {edge}")
            if isinstance(node, ast.Call):
                function = node.func
                if isinstance(function, ast.Name) and function.id.startswith("Hermes"):
                    errors.append(f"L{node.lineno}: dedicated provider construction")
                if isinstance(function, (ast.Name, ast.Attribute)):
                    called = function.id if isinstance(function, ast.Name) else function.attr
                    if called in {"__import__", "import_module"} and node.args:
                        arg = node.args[0]
                        if not isinstance(arg, ast.Constant) or not isinstance(arg.value, str):
                            reviewed = rules.get("reviewed_dynamic_imports", {}).get(name, [])
                            if not isinstance(arg, ast.Name) or arg.id not in reviewed:
                                errors.append(f"L{node.lineno}: unreviewed dynamic import")
                        elif (forbidden_import(arg.value, rules)
                              or arg.value.split(".")[0] in rules.get("payload_forbidden_import_roots", ())):
                            errors.append(f"L{node.lineno}: forbidden dynamic import")
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value in dedicated:
                    errors.append(f"L{node.lineno}: dedicated runtime declaration")
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
                if any(isinstance(t, ast.Name) and t.id in {"TARGETS", "DEFAULT_PROVIDERS"} for t in node.targets):
                    if any(isinstance(k, ast.Constant) and k.value in {"hermes", "hermes-architecture"} for k in node.value.keys):
                        errors.append(f"L{node.lineno}: dedicated default target registry")
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if node.target.id == "TARGETS" and isinstance(node.value, ast.Dict):
                    if any(isinstance(k, ast.Constant) and k.value in {"hermes", "hermes-architecture"} for k in node.value.keys):
                        errors.append(f"L{node.lineno}: dedicated default target registry")
    elif name.endswith((".json", ".yaml", ".yml")):
        # Registry/data values, not historical prose, are executable payload inputs.
        text = data.decode("utf-8")
        for identifier in dedicated:
            if re.search(r'(?<![\w-])' + re.escape(identifier) + r'(?![\w-])', text):
                errors.append("dedicated data declaration")
    elif name.endswith(("/oc", ".sh", ".ps1")):
        text = data.decode("utf-8")
        if re.search(r'(?im)^\s*(?:[A-Z_]*DEFAULT[A-Z_]*|\$[\w]*Agent)\s*=\s*[\"\']?hermes', text):
            errors.append("dedicated launcher default")
    return sorted(set(errors))


def select(root: Path, payload: str) -> tuple[dict, dict[str, bytes]]:
    rules = policy()
    patterns = rules["payloads"][payload]["include"]
    names = set()
    for part in [root, *root.parents]:
        if part.is_symlink():
            raise ProductBoundaryError("source root symlink boundary")
    for name in rules["required_roots"][payload]:
        directory = root / name
        if not directory.is_dir() or directory.is_symlink():
            raise ProductBoundaryError(f"missing required product root: {name}")
    for name in rules["required_files"][payload]:
        regular(root, name)
    scan_roots = set()
    for pattern in patterns:
        prefix = pattern.split("*", 1)[0]
        scan_roots.add(prefix.rstrip("/") if prefix.endswith("/") else str(PurePosixPath(prefix).parent))
    for scan_root in sorted(scan_roots):
        for current, directories, files in os.walk(root / scan_root, followlinks=False):
            for child in [*directories, *files]:
                candidate = Path(current) / child
                name = candidate.relative_to(root).as_posix()
                if candidate.is_symlink():
                    raise ProductBoundaryError(f"source symlink boundary: {name}")
                if candidate.is_file() and (candidate.suffix in {".so", ".pyd", ".pyc", ".pyo"} or ".so." in candidate.name):
                    if "__pycache__" not in candidate.parts and "tests" not in candidate.parts:
                        raise ProductBoundaryError(f"unreviewed compiled source artifact: {name}")
            directories[:] = [d for d in directories if d not in {"tests", "__pycache__", ".git", ".gen"}]
    for pattern in patterns:
        names.update(p.relative_to(root).as_posix() for p in root.glob(pattern))
    inherited = rules["payloads"][payload].get("inherits")
    if inherited:
        if inherited == payload or inherited not in rules["payloads"]:
            raise ProductBoundaryError("invalid inherited product payload")
        names.difference_update(select(root, inherited)[1])
    selected = {}
    errors = []
    for name in sorted(names):
        if any(matches(name, pattern) for pattern in rules["exclude"]):
            continue
        if forbidden_path(name, rules):
            errors.append(f"dedicated source path must be moved: {name}")
            continue
        path = regular(root, name)
        data = path.read_bytes()
        lowered_name = name.casefold()
        lowered_data = data.lower()
        configured_terms = rules.get("payload_forbidden_terms", ())
        terms = configured_terms.get(payload, ()) if isinstance(configured_terms, dict) else configured_terms
        for term in terms:
            encoded = str(term).casefold().encode()
            if str(term).casefold() in lowered_name or encoded in lowered_data:
                errors.append(f"retired or optional feature leaked into product payload: {name}")
        errors.extend(f"{name}: {issue}" for issue in violations(name, data, rules))
        selected[name] = data
    if not selected:
        errors.append("empty product selection")
    if errors:
        raise ProductBoundaryError("\n".join(errors))
    receipt = {"schema": rules["schema"], "payload": payload,
               "manifest_sha256": digest(MANIFEST.read_bytes()),
               "files": {n: digest(d) for n, d in selected.items()}}
    return receipt, selected


def stage(root: Path, payload: str, destination: Path, contexture_source: Path | None = None) -> dict:
    if not destination.is_absolute() or destination.exists():
        raise ProductBoundaryError("destination must be absolute and absent")
    for part in [destination, *destination.parents]:
        if part.is_symlink():
            raise ProductBoundaryError("destination symlink boundary")
    receipt, files = select(root, payload)
    if contexture_source is not None:
        if payload != "oc-app":
            raise ProductBoundaryError("Contexture belongs only to oc-app")
        regular(contexture_source, "__init__.py")
        for source in contexture_source.rglob("*"):
            if any(part in {"__pycache__", ".git", "tests"} for part in source.relative_to(contexture_source).parts):
                continue
            if source.is_symlink():
                raise ProductBoundaryError("Contexture symlink boundary")
            if not source.is_file():
                continue
            relative = source.relative_to(contexture_source).as_posix()
            # Type-checker declarations are source-form development inputs,
            # not runtime product bytes.  Exclude them before the trusted
            # inventory is generated so the receipt and protected payload
            # remain exactly equivalent.
            if source.name == "py.typed" or source.suffix.lower() == ".pyi":
                continue
            if source.name != ".gitignore" and source.suffix not in {".py", ".tmpl", ".json", ".yaml", ".yml", ".md"}:
                raise ProductBoundaryError(f"unreviewed Contexture artifact: {relative}")
            data = regular(contexture_source, relative).read_bytes()
            issues = violations("contexture/" + relative, data, policy())
            if issues:
                raise ProductBoundaryError(f"Contexture source boundary: {relative}: {issues}")
            files["contexture/" + relative] = data
        if not any(n.startswith("contexture/") for n in files):
            raise ProductBoundaryError("Contexture source is empty")
        receipt["files"] = {n: digest(d) for n, d in files.items()}
    destination.parent.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix=".product-", dir=destination.parent))
    try:
        for name, data in files.items():
            target = scratch / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        (scratch / f"product-files-{payload}.json").write_text(json.dumps(receipt, sort_keys=True) + "\n")
        _publish_directory(scratch, destination)
    finally:
        if scratch.exists():
            shutil.rmtree(scratch)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--payload", choices=["oc-app", "native"], required=True)
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--contexture-source", type=Path)
    args = parser.parse_args()
    try:
        receipt = (stage(args.root, args.payload, args.destination, args.contexture_source) if args.destination
                   else select(args.root, args.payload)[0])
        print(json.dumps(receipt, sort_keys=True))
        return 0
    except (ProductBoundaryError, OSError) as error:
        print(str(error))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
