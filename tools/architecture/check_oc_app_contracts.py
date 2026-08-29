#!/usr/bin/env python3
"""Compare architecture contracts with the live compiled OC App surface."""

from __future__ import annotations

import json
import hashlib
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import yaml


REPO = Path(__file__).resolve().parents[2]
CONTRACTS = REPO / "tools/architecture/contracts/oc_app"
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


def _load(name: str) -> dict:
    path = CONTRACTS / name
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.relative_to(REPO)} must contain a mapping")
    return value


def _compiled_tools() -> dict[str, bool]:
    executable = Path(sys.executable).with_name("contexture")
    command = [
        str(executable) if executable.is_file() else "contexture",
        "inspect", "--all", "--json",
    ]
    result = subprocess.run(
        command,
        cwd=REPO,
        text=True,
        capture_output=True,
    )
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(
            "contexture inspect did not return JSON "
            f"(exit={result.returncode}, stderr={result.stderr.strip()!r})"
        ) from error
    tools: dict[str, bool] = {}
    for step in report.get("steps", ()):
        for tool in (step.get("payload") or {}).get("tools", ()):
            ref = str(tool["ref"])
            read_only = bool(tool["read_only"])
            previous = tools.setdefault(ref, read_only)
            if previous != read_only:
                raise ValueError(f"compiled Tool {ref} has conflicting read_only values")
    return tools


def _cycle(edges: list[tuple[str, str]]) -> list[str] | None:
    graph: dict[str, set[str]] = defaultdict(set)
    for source, target in edges:
        graph[source].add(target)
        graph.setdefault(target, set())
    active: list[str] = []
    done: set[str] = set()

    def visit(node: str) -> list[str] | None:
        if node in active:
            return active[active.index(node):] + [node]
        if node in done:
            return None
        active.append(node)
        for target in sorted(graph[node]):
            found = visit(target)
            if found:
                return found
        active.pop()
        done.add(node)
        return None

    for node in sorted(graph):
        found = visit(node)
        if found:
            return found
    return None


def _check_semantic_sources(errors: list[str]) -> None:
    """Keep the Cockpit semantic transport copy tied to current product sources."""
    semantic_root = REPO / "cockpit/panel/resources/semantic"
    tracked = set(
        subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=REPO, check=True,
            stdout=subprocess.PIPE,
        ).stdout.decode("utf-8").split("\0")
    )
    for filename in ("core.v1.json", "surfaces.json"):
        package = json.loads((semantic_root / filename).read_text(encoding="utf-8"))
        if filename == "core.v1.json":
            payload = json.dumps(
                package.get("cards", ()), ensure_ascii=False,
                separators=(",", ":"), sort_keys=True,
            ).encode("utf-8")
            digest = hashlib.sha256(payload).hexdigest()
            if package.get("content_sha256") != digest:
                errors.append(
                    "semantic core content_sha256 drift: "
                    f"declared={package.get('content_sha256')}, actual={digest}"
                )
        for card in package.get("cards", ()):
            for field in ("source_refs", "deployment_evidence"):
                for declared in card.get(field, ()):
                    ref = str(declared).split("#", 1)[0]
                    if ref.rpartition(":")[2].isdigit():
                        ref = ref.rpartition(":")[0]
                    if ref.startswith("one-creator/"):
                        ref = ref.removeprefix("one-creator/")
                    elif filename == "surfaces.json" and not ref.startswith("cockpit/"):
                        ref = f"cockpit/{ref}"
                    path = REPO / ref
                    if not path.is_file():
                        errors.append(
                            f"semantic card {card.get('id')} has missing {field} path: {declared}"
                        )
                    elif ref not in tracked:
                        errors.append(
                            f"semantic card {card.get('id')} has untracked {field} path: {declared}"
                        )


def main() -> int:
    errors: list[str] = []
    capability = _load("capabilities.yaml")
    facts = _load("facts.yaml")
    dependencies = _load("dependencies.yaml")
    disposition = _load("disposition.yaml")
    _check_semantic_sources(errors)

    rows = capability.get("tools", ())
    ledger_tools = {str(row.get("ref")): bool(row.get("read_only")) for row in rows}
    if len(ledger_tools) != len(rows):
        errors.append("capability ledger contains duplicate Tool refs")
    expected = capability.get("compiled_baseline", {}).get("expected_tool_count")
    if expected != len(ledger_tools):
        errors.append(f"capability expected_tool_count={expected}, ledger has {len(ledger_tools)}")

    compiled_tools = _compiled_tools()
    missing = sorted(compiled_tools.keys() - ledger_tools.keys())
    stale = sorted(ledger_tools.keys() - compiled_tools.keys())
    changed = sorted(
        ref for ref in compiled_tools.keys() & ledger_tools.keys()
        if compiled_tools[ref] != ledger_tools[ref]
    )
    if missing:
        errors.append(f"compiled Tools missing from capability ledger: {missing}")
    if stale:
        errors.append(f"capability ledger contains uncompiled Tools: {stale}")
    if changed:
        errors.append(f"Tool read_only drift: {changed}")

    # HTTP and Runner are peer inbound adapters to Capability. Their closed
    # contracts must resolve on the composed Module APIs, never through Tools.
    from oc_app.machine_api.runner import ROUTES as RUNNER_ROUTES
    from oc_app.http_api.routes import HUMAN_ROUTES
    from oc_app.bootstrap.services import ApplicationServices

    channels = ApplicationServices()

    route_keys: set[tuple[str, str]] = set()
    for route in HUMAN_ROUTES:
        key = (route.method, route.path)
        if key in route_keys:
            errors.append(f"duplicate human REST route: {key}")
        route_keys.add(key)
        api = getattr(channels, route.channel, None)
        if api is None or not callable(getattr(api, route.operation, None)):
            errors.append(
                f"human REST route {key} names unknown Module API operation "
                f"{route.channel}.{route.operation}"
            )
    runner_keys: set[tuple[str, str]] = set()
    for key, (channel, operation, _idempotent) in RUNNER_ROUTES.items():
        if key in runner_keys:
            errors.append(f"duplicate runner route: {key}")
        runner_keys.add(key)
        api = getattr(channels, channel, None)
        if api is None or not callable(getattr(api, operation, None)):
            errors.append(
                f"runner route {key} names unknown Module API operation "
                f"{channel}.{operation}"
            )

    fact_names = [str(row.get("fact")) for row in facts.get("facts", ())]
    if len(fact_names) != len(set(fact_names)):
        errors.append("fact ledger contains duplicate fact names")
    for row in facts.get("facts", ()):
        for key in (
            "fact", "owner_module", "authority_kind", "authority_location", "writer",
            "readers", "transaction", "cas/idempotency", "projection", "recovery",
        ):
            if row.get(key) in (None, "", []):
                errors.append(f"fact {row.get('fact')!r} is missing {key}")

    edges: list[tuple[str, str]] = []
    seen_dependencies: set[tuple[str, str, str, str]] = set()
    for row in dependencies.get("dependencies", ()):
        identity = (
            str(row.get("source_module")), str(row.get("target_module")),
            str(row.get("contract")), str(row.get("interaction")),
        )
        if identity in seen_dependencies:
            errors.append(f"duplicate module dependency: {identity}")
        seen_dependencies.add(identity)
        if identity[0] == identity[1]:
            errors.append(f"self module dependency: {identity}")
        if identity[3] not in {"query", "command", "event"}:
            errors.append(f"invalid interaction in dependency: {identity}")
        if not row.get("required_consistency"):
            errors.append(f"dependency missing required_consistency: {identity}")
        edges.append((identity[0], identity[1]))
    cycle = _cycle(edges)
    if cycle:
        errors.append("dependency ledger cycle: " + " -> ".join(cycle))

    paths = [str(row.get("path")) for row in disposition.get("items", ())]
    if len(paths) != len(set(paths)):
        errors.append("disposition ledger contains duplicate paths")

    if errors:
        print("OC App contract ledgers: FAILED")
        print("\n".join(f"- {error}" for error in errors))
        return 1
    print(
        "OC App contract ledgers: PASS "
        f"({len(compiled_tools)} Tools, {len(HUMAN_ROUTES)} human REST routes, "
        f"{len(RUNNER_ROUTES)} runner routes, {len(fact_names)} facts, {len(edges)} module edges)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
