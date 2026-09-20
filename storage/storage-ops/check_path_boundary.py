#!/usr/bin/env python3
"""Fail closed when OC production code invents a storage address.

Storage Catalog is the only authority for OC-owned paths. Provider-native code and
explicit migration tools may still need ``HERMES_HOME``; OC business code may not.
Isolated-test/admin pins must be line-specific allowlist entries. Moving or changing
an exception makes it red again and forces a fresh review.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
DEFAULT_ALLOWLIST = REPO / "storage" / "core" / "path-boundary-allowlist.json"
SCAN_ENTRIES = ("external", "oc_app", "ops", "tools", "storage", "docker-compose.yml")
TEXT_SUFFIXES = {".sh", ".yaml", ".yml"}
LEGACY_CHILD_VARS = {
    "OC_CURATED_MEMORY_ROOT",
    "OC_DB_HOME",
    "OC_DB_PATH",
    "OC_HERMES_HOME",
    "OC_MEMORY_ROOT",
    "OC_PLATFORM_ROOT",
    "OC_PROJECTS_ROOT",
    "OC_RECORDS_DB",
    "OC_REFLUX_DIR",
    "OC_RESOURCE_ROOT",
    "OC_RUNLOG_ROOT",
}
ALL_ADDRESS_VARS = {"HERMES_HOME", "OC_STORAGE_ROOT", *LEGACY_CHILD_VARS}
TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(
    sorted(map(re.escape, ALL_ADDRESS_VARS), key=len, reverse=True)) + r")(?![A-Za-z0-9_])")
PROVIDER_PATHS = {
    "oc_app/modules/notebook/operations/notion-import.py",
    "oc_app/modules/team/adapters/suggestion_projection.py",
}
STORAGE_INTEGRATION_PATHS = {
    "ops/observe/doctor.py",
}
DEPLOYMENT_WIRING_PREFIXES = {
    ("ops", "deploy"),
    ("ops", "environments"),
}


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    rule: str
    owner: str
    excerpt: str
    fingerprint: str
    automatic: bool = False

    @property
    def key(self) -> tuple[str, int, str, str]:
        return self.path, self.line, self.rule, self.fingerprint

    def as_dict(self) -> dict:
        return {
            "path": self.path,
            "line": self.line,
            "rule": self.rule,
            "owner": self.owner,
            "excerpt": self.excerpt,
            "fingerprint": self.fingerprint,
            "automatic": self.automatic,
        }


def _fingerprint(value: str) -> str:
    return "sha256:" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _owner(path: str) -> tuple[str, bool]:
    parts = Path(path).parts
    name = Path(path).name.lower()
    lowered = path.lower()
    if parts and parts[0] == "storage":
        return "storage", True
    if path in STORAGE_INTEGRATION_PATHS:
        return "storage-integration", True
    if tuple(parts[:2]) in DEPLOYMENT_WIRING_PREFIXES:
        return "deployment-wiring", True
    if name in {"compose.yaml", "docker-compose.yml"}:
        return "compose-wiring", True
    if ("tests" in parts or "fixtures" in parts or name.startswith("selftest_")
            or name.endswith("_test.py")):
        return "test-fixture", True
    if tuple(parts[:2]) == ("tools", "verification"):
        return "test-fixture", True
    if parts and parts[0] == "tools" and name.startswith("check_"):
        return "test-fixture", True
    if (parts and parts[0] == "tools" and any(
            token in name for token in ("migrate", "backfill", "import", "export"))):
        return "migration", True
    if "offline/migrate" in lowered or "offline/backfill" in lowered:
        return "migration", True
    if name == "provider_home.py" or "providers" in parts or path in PROVIDER_PATHS:
        return "provider-adapter", True
    if path in {"docker-compose.yml", "ops/compose/stack.yml"}:
        return "compose-wiring", True
    return "oc-core", False


def _automatic(owner: str, structurally_allowed: bool, rule: str) -> bool:
    if not structurally_allowed:
        return False
    if owner == "provider-adapter":
        return rule in {"direct-hermes-home", "literal-hermes-home",
                        "absolute-hermes-fallback"}
    if owner == "storage-integration":
        return rule in {"direct-storage-root", "literal-storage-root"}
    return True


def _env_access(node: ast.AST) -> str | None:
    # os.environ.get("NAME")
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get" and isinstance(node.func.value, ast.Attribute)
            and isinstance(node.func.value.value, ast.Name)
            and node.func.value.value.id == "os" and node.func.value.attr == "environ"
            and node.args and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)):
        return node.args[0].value
    # os.getenv("NAME")
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "os"
            and node.func.attr == "getenv" and node.args
            and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
        return node.args[0].value
    # os.environ["NAME"]
    if (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute)
            and isinstance(node.value.value, ast.Name) and node.value.value.id == "os"
            and node.value.attr == "environ"):
        key = node.slice
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            return key.value
    return None


def _rule_for_var(name: str, *, literal: bool = False) -> str:
    prefix = "literal-" if literal else "direct-"
    if name == "OC_STORAGE_ROOT":
        return prefix + "storage-root"
    if name == "HERMES_HOME":
        return prefix + "hermes-home"
    return prefix + "legacy-child-override"


def _is_docstring(node: ast.Constant, parents: dict[ast.AST, ast.AST]) -> bool:
    parent = parents.get(node)
    if not isinstance(parent, ast.Expr):
        return False
    grandparent = parents.get(parent)
    if not isinstance(grandparent, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return False
    return bool(grandparent.body and grandparent.body[0] is parent)


def _inside_env_access(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    """Do not report the variable-name literal a second time inside an env read."""
    current = parents.get(node)
    for _ in range(3):
        if current is None:
            return False
        if _env_access(current) in ALL_ADDRESS_VARS:
            return True
        current = parents.get(current)
    return False


def _inside_raised_exception(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    """异常文案提到变量名不是在发明地址。

    ``raise RuntimeError("OC_STORAGE_ROOT is required")`` 只是在告诉操作者缺了
    哪项配置；真正承重的路径访问仍由 ``_env_access`` 单独抓。把诊断文案当地址会
    逼每条 fail-loud 提示进逐行 allowlist，代码挪一行就制造假红。
    """
    current = parents.get(node)
    while current is not None:
        if isinstance(current, ast.Raise):
            return True
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)):
            return False
        current = parents.get(current)
    return False


def _inside_argparse_help(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    """A CLI help string names configuration; it does not select an address."""
    current = parents.get(node)
    if not isinstance(current, ast.keyword) or current.arg != "help":
        return False
    call = parents.get(current)
    return (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
            and call.func.attr == "add_argument")


def _node_owner(node: ast.AST, parents: dict[ast.AST, ast.AST],
                owner: str, structurally_allowed: bool) -> tuple[str, bool]:
    current = node
    while current in parents:
        current = parents[current]
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
            normalized = current.name.lower().strip("_")
            if normalized.startswith("selftest") or normalized.endswith("selftest"):
                return "test-fixture", True
    return owner, structurally_allowed


def _python_findings(root: Path, path: Path) -> list[Finding]:
    relative = path.relative_to(root).as_posix()
    owner, automatic = _owner(relative)
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    try:
        tree = ast.parse(source, filename=relative)
    except SyntaxError as exc:
        excerpt = (lines[exc.lineno - 1] if exc.lineno and exc.lineno <= len(lines) else "")
        return [Finding(relative, exc.lineno or 1, "python-syntax", "repository", excerpt,
                        _fingerprint(str(exc)), False)]
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    findings: list[Finding] = []
    seen: set[tuple[int, str, str]] = set()
    for node in ast.walk(tree):
        var = _env_access(node)
        if var in ALL_ADDRESS_VARS:
            node_owner, node_automatic = _node_owner(
                node, parents, owner, automatic)
            line = getattr(node, "lineno", 1)
            rule = _rule_for_var(var)
            normalized = ast.dump(node, annotate_fields=True, include_attributes=False)
            marker = (line, rule, normalized)
            if marker not in seen:
                findings.append(Finding(
                    relative, line, rule, node_owner,
                    lines[line - 1].strip() if line <= len(lines) else "",
                    _fingerprint(normalized),
                    _automatic(node_owner, node_automatic, rule)))
                seen.add(marker)
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        if (_is_docstring(node, parents) or _inside_env_access(node, parents)
                or _inside_raised_exception(node, parents)
                or _inside_argparse_help(node, parents)):
            continue
        value = node.value
        node_owner, node_automatic = _node_owner(node, parents, owner, automatic)
        line = getattr(node, "lineno", 1)
        literal_vars = sorted(set(TOKEN_RE.findall(value)))
        for literal_var in literal_vars:
            rule = _rule_for_var(literal_var, literal=True)
            normalized = f"{literal_var}\0{value}"
            marker = (line, rule, normalized)
            if marker not in seen:
                findings.append(Finding(
                    relative, line, rule, node_owner,
                    lines[line - 1].strip() if line <= len(lines) else "",
                    _fingerprint(normalized),
                    _automatic(node_owner, node_automatic, rule)))
                seen.add(marker)
        special_rules = []
        if "durable/git/exports" in value:
            special_rules.append("direct-recovery-path")
        if (value.startswith("~/workspace/one-creator/hermes-home")
                or (value.startswith("/") and re.search(
                    r"/(?:[^/]+/)*hermes-home(?:/|$)", value))):
            special_rules.append("absolute-hermes-fallback")
        for rule in special_rules:
            normalized = f"{rule}\0{value}"
            marker = (line, rule, normalized)
            if marker not in seen:
                findings.append(Finding(
                    relative, line, rule, node_owner,
                    lines[line - 1].strip() if line <= len(lines) else "",
                    _fingerprint(normalized),
                    _automatic(node_owner, node_automatic, rule)))
                seen.add(marker)
    return findings


def _text_findings(root: Path, path: Path) -> list[Finding]:
    relative = path.relative_to(root).as_posix()
    owner, automatic = _owner(relative)
    findings: list[Finding] = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        for var in sorted(set(TOKEN_RE.findall(raw))):
            rule = _rule_for_var(var, literal=True)
            findings.append(Finding(relative, line_number, rule, owner, stripped,
                                    _fingerprint(f"{rule}\0{stripped}"),
                                    _automatic(owner, automatic, rule)))
        if "durable/git/exports" in raw:
            rule = "direct-recovery-path"
            findings.append(Finding(relative, line_number, rule, owner, stripped,
                                    _fingerprint(f"{rule}\0{stripped}"),
                                    _automatic(owner, automatic, rule)))
        if ("~/workspace/one-creator/hermes-home" in raw
                or re.search(r"/(?:[^/]+/)*hermes-home(?:/|$)", raw)):
            rule = "absolute-hermes-fallback"
            findings.append(Finding(relative, line_number, rule, owner, stripped,
                                    _fingerprint(f"{rule}\0{stripped}"),
                                    _automatic(owner, automatic, rule)))
    return findings


def scan(root: Path) -> list[Finding]:
    paths: list[Path] = []
    entries = SCAN_ENTRIES if root == REPO else tuple(p.name for p in root.iterdir())
    for entry in entries:
        candidate = root / entry
        if candidate.is_file():
            paths.append(candidate)
        elif candidate.is_dir():
            paths.extend(p for p in candidate.rglob("*") if p.is_file())
    findings = []
    for path in sorted(set(paths)):
        relative_parts = path.relative_to(root).parts
        if any(part in {".git", "__pycache__", "node_modules", "vendor"} for part in relative_parts):
            continue
        if path.suffix == ".py":
            findings.extend(_python_findings(root, path))
        elif path.suffix in TEXT_SUFFIXES:
            findings.extend(_text_findings(root, path))
    return sorted(findings, key=lambda item: (item.path, item.line, item.rule, item.fingerprint))


def _load_allowlist(path: Path) -> tuple[set[tuple[str, int, str, str]], list[str]]:
    if not path.is_file():
        return set(), [f"allowlist missing: {path}"]
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return set(), [f"allowlist unreadable: {exc}"]
    errors = []
    if payload.get("version") != 1 or not isinstance(payload.get("entries"), list):
        errors.append("allowlist requires version=1 and entries=[]")
        return set(), errors
    keys = set()
    for index, entry in enumerate(payload["entries"]):
        required = {"path", "line", "rule", "fingerprint", "owner", "reason"}
        if not isinstance(entry, dict) or not required.issubset(entry):
            errors.append(f"allowlist entry {index} lacks {sorted(required)}")
            continue
        if not str(entry["reason"]).strip() or not str(entry["owner"]).strip():
            errors.append(f"allowlist entry {index} needs non-empty owner/reason")
            continue
        key = (str(entry["path"]), int(entry["line"]), str(entry["rule"]),
               str(entry["fingerprint"]))
        if key in keys:
            errors.append(f"duplicate allowlist entry {index}: {key}")
        keys.add(key)
    return keys, errors


def evaluate(root: Path, allowlist: Path) -> tuple[list[Finding], list[Finding], list[str]]:
    findings = scan(root)
    allowed_keys, errors = _load_allowlist(allowlist)
    observed_keys = {finding.key for finding in findings if not finding.automatic}
    stale = allowed_keys - observed_keys
    errors.extend("stale allowlist entry: %s:%s %s %s" % key for key in sorted(stale))
    denied = [finding for finding in findings
              if not finding.automatic and finding.key not in allowed_keys]
    allowed = [finding for finding in findings if finding not in denied]
    return denied, allowed, errors


def _selftest() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-path-boundary-") as tmp:
        root = Path(tmp)
        bad = root / "oc_app" / "domains" / "bad.py"
        good = root / "external" / "adapters" / "provider_home.py"
        integration = root / "ops" / "observe" / "doctor.py"
        deploy = root / "ops" / "deploy" / "provision.py"
        compose = root / "oc_app" / "runtime" / "compose.yaml"
        cli = root / "oc_app" / "hosts" / "cli" / "probe.py"
        verification = root / "tools" / "verification" / "journey.py"
        bad.parent.mkdir(parents=True)
        good.parent.mkdir(parents=True)
        integration.parent.mkdir(parents=True)
        deploy.parent.mkdir(parents=True)
        compose.parent.mkdir(parents=True)
        cli.parent.mkdir(parents=True)
        verification.parent.mkdir(parents=True)
        bad.write_text(
            "import os\nPATH = os.path.join(os.environ['HERMES_HOME'], 'memory')\n"
            "raise RuntimeError('OC_STORAGE_ROOT is required')\n",
            encoding="utf-8")
        good.write_text(
            "import os\nPATH = os.path.join(os.environ['HERMES_HOME'], 'cron')\n",
            encoding="utf-8")
        integration.write_text(
            "import os\nROOT = os.environ.get('OC_STORAGE_ROOT')\n",
            encoding="utf-8")
        deploy.write_text(
            "import os\nROOT = os.environ.get('OC_STORAGE_ROOT')\n",
            encoding="utf-8")
        compose.write_text(
            "services:\n  app:\n    environment: [OC_STORAGE_ROOT=/srv/storage]\n",
            encoding="utf-8")
        cli.write_text(
            "import argparse\np = argparse.ArgumentParser()\n"
            "p.add_argument('--root', help='otherwise require OC_STORAGE_ROOT')\n",
            encoding="utf-8")
        verification.write_text(
            "import os\nROOT = os.environ.get('OC_STORAGE_ROOT')\n",
            encoding="utf-8")
        allowlist = root / "allowlist.json"
        allowlist.write_text('{"version": 1, "entries": []}\n', encoding="utf-8")
        denied, allowed, errors = evaluate(root, allowlist)
        checks = [
            (not errors, "empty allowlist is valid"),
            (any(f.path.endswith("bad.py") and f.rule == "direct-hermes-home"
                 for f in denied), "OC-owned HERMES_HOME join turns the gate red"),
            (not any(f.path.endswith("bad.py") and f.rule == "literal-storage-root"
                     for f in denied), "exception diagnostics are not storage addresses"),
            (not any(f.path.endswith("provider_home.py") for f in denied),
             "provider adapter remains legal"),
            (any(f.path.endswith("provider_home.py") and f.automatic for f in allowed),
             "provider adapter receives an explicit structural owner"),
            (any(f.path.endswith("doctor.py") and f.automatic for f in allowed),
             "Infra doctor may select the root but still cannot invent a child path"),
            (any(f.path.endswith("provision.py") and f.automatic for f in allowed),
             "deployment wiring may pass the configured root"),
            (any(f.path.endswith("compose.yaml") and f.automatic for f in allowed),
             "nested compose wiring may mount the configured root"),
            (not any(f.path.endswith("probe.py") for f in denied + allowed),
             "argparse help text is not mistaken for an address"),
            (any(f.path.endswith("journey.py") and f.automatic for f in allowed),
             "verification fixtures may isolate the configured root"),
        ]
        for ok, detail in checks:
            print(("PASS " if ok else "FAIL ") + detail)
        return 0 if all(ok for ok, _ in checks) else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allowlist", type=Path, default=DEFAULT_ALLOWLIST)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        return _selftest()
    denied, allowed, errors = evaluate(REPO, args.allowlist)
    if args.json:
        print(json.dumps({
            "denied": [finding.as_dict() for finding in denied],
            "allowed": [finding.as_dict() for finding in allowed],
            "errors": errors,
        }, ensure_ascii=False, indent=2))
    else:
        for finding in denied:
            print(f"{finding.path}:{finding.line}: {finding.rule} owner={finding.owner}: "
                  f"{finding.excerpt}")
        for error in errors:
            print(f"allowlist: {error}")
        automatic = sum(1 for finding in allowed if finding.automatic)
        explicit = len(allowed) - automatic
        print(f"Storage path boundary: {len(denied)} denied · {explicit} explicit exceptions · "
              f"{automatic} structural allowances")
    return 1 if denied or errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
