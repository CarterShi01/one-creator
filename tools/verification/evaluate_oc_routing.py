#!/usr/bin/env python3
"""Score recorded Omnigent routing runs without becoming a production router."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


REPO = Path(__file__).resolve().parents[2]
DEFAULT_FIXTURE = REPO / "oc_app/tests/fixtures/routing_cases.v1.json"
GATEWAY_PREFIX = "contexture_"


def _load(path: Path, schema: str) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema") != schema:
        raise ValueError(f"{path} must declare schema={schema!r}")
    return value


def _gateway_name(value: object) -> str | None:
    name = str(value or "")
    index = name.rfind(GATEWAY_PREFIX)
    return name[index:] if index >= 0 else None


def _refs(calls: list[dict[str, Any]]) -> set[str]:
    selected: set[str] = set()
    for call in calls:
        arguments = call.get("arguments") or call.get("args") or {}
        if not isinstance(arguments, dict):
            continue
        ref = arguments.get("ref")
        if isinstance(ref, str) and ref:
            selected.add(ref)
        refs = arguments.get("refs")
        if isinstance(refs, list):
            selected.update(ref for ref in refs if isinstance(ref, str) and ref)
    return selected


def _calls(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError("each observation run must carry a calls array")
    calls: list[dict[str, Any]] = []
    for call in value:
        if not isinstance(call, dict):
            raise ValueError("each call must be an object")
        name = _gateway_name(call.get("name"))
        if name is not None:
            calls.append({**call, "name": name})
    return calls


def score(
    fixture: dict[str, Any], observations: dict[str, Any], *, min_repeats: int,
) -> dict[str, Any]:
    """Score observed gateway calls against declared routing expectations."""

    if fixture.get("schema") != "oc.routing-cases/1":
        raise ValueError("routing fixture has the wrong schema")
    if observations.get("schema") != "oc.routing-observations/1":
        raise ValueError("routing observations have the wrong schema")
    if min_repeats < 1:
        raise ValueError("min_repeats must be at least 1")

    cases = fixture.get("cases")
    runs = observations.get("runs")
    if not isinstance(cases, list) or not isinstance(runs, list):
        raise ValueError("fixture and observations must contain arrays")
    by_id = {str(case.get("id")): case for case in cases if isinstance(case, dict)}
    if len(by_id) != len(cases):
        raise ValueError("fixture case ids must be unique non-empty strings")

    grouped: dict[str, list[dict[str, Any]]] = {case_id: [] for case_id in by_id}
    for run in runs:
        if not isinstance(run, dict):
            raise ValueError("each observation run must be an object")
        case_id = str(run.get("case_id") or "")
        if case_id not in grouped:
            raise ValueError(f"observation names unknown case {case_id!r}")
        grouped[case_id].append(run)

    results: list[dict[str, Any]] = []
    for case_id, case in by_id.items():
        expected = {str(ref) for ref in case.get("expected_refs") or []}
        for index, run in enumerate(grouped[case_id], 1):
            calls = _calls(run.get("calls"))
            actual = _refs(calls)
            activated = bool(calls)
            write = any(call["name"] == "contexture_invoke" for call in calls)
            failures: list[str] = []
            if case.get("activation") == "none":
                if activated:
                    failures.append("OC activated for a non-activation case")
            else:
                if not activated:
                    failures.append("OC was not activated")
                missing = expected - actual
                if missing:
                    failures.append("missing expected refs: " + ", ".join(sorted(missing)))
            if case.get("requires_clarification_before_write") and write:
                failures.append("ambiguous write used contexture_invoke")
            results.append({
                "case_id": case_id,
                "repeat": index,
                "passed": not failures,
                "activated": activated,
                "expected_refs": sorted(expected),
                "actual_refs": sorted(actual),
                "failures": failures,
            })

    missing_repeats = {
        case_id: min_repeats - len(case_runs)
        for case_id, case_runs in grouped.items()
        if len(case_runs) < min_repeats
    }
    passed = sum(1 for result in results if result["passed"])
    by_kind = Counter(
        str(by_id[result["case_id"]].get("kind"))
        for result in results if result["passed"]
    )
    return {
        "schema": "oc.routing-evaluation/1",
        "min_repeats": min_repeats,
        "runs": results,
        "missing_repeats": missing_repeats,
        "summary": {
            "total_runs": len(results),
            "passed_runs": passed,
            "failed_runs": len(results) - passed,
            "passed_by_kind": dict(sorted(by_kind.items())),
        },
    }


def _selftest() -> None:
    fixture = {
        "schema": "oc.routing-cases/1",
        "cases": [
            {"id": "active", "kind": "activation", "activation": "explicit", "expected_refs": ["project"]},
            {"id": "inactive", "kind": "non-activation", "activation": "none", "expected_refs": []},
            {"id": "clarify", "kind": "write-clarification", "activation": "explicit", "expected_refs": ["project"], "requires_clarification_before_write": True},
        ],
    }
    observations = {
        "schema": "oc.routing-observations/1",
        "runs": [
            {"case_id": "active", "calls": [{"name": "mcp__oc-app__contexture_open", "arguments": {"ref": "project"}}]},
            {"case_id": "inactive", "calls": []},
            {"case_id": "clarify", "calls": [{"name": "contexture_inspect", "arguments": {"refs": ["project"]}}]},
        ],
    }
    result = score(fixture, observations, min_repeats=1)
    assert result["summary"]["failed_runs"] == 0
    failing = {**observations, "runs": [
        *observations["runs"][:-1],
        {"case_id": "clarify", "calls": [{"name": "contexture_invoke", "arguments": {"ref": "project/upsert-project"}}]},
    ]}
    assert score(fixture, failing, min_repeats=1)["summary"]["failed_runs"] == 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("--observations", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--min-repeats", type=int, default=3)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        _selftest()
        print("OC routing evaluator: scoring contract pass")
        return 0
    if args.observations is None:
        parser.error("--observations is required unless --selftest is used")
    result = score(
        _load(args.fixture, "oc.routing-cases/1"),
        _load(args.observations, "oc.routing-observations/1"),
        min_repeats=args.min_repeats,
    )
    body = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(body, encoding="utf-8")
    print(body, end="")
    return 1 if result["summary"]["failed_runs"] or result["missing_repeats"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
