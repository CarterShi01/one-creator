#!/usr/bin/env python3
"""Fail closed when the Omnigent implementation/live-gate ledger drifts."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MATRIX = ROOT / "docs/evidence/omnigent-runtime-plane-gates.json"


def check() -> None:
    value = json.loads(MATRIX.read_text(encoding="utf-8"))
    assert value.get("schema") == "oc.omnigent-runtime-plane-gates/1"
    remaining_work = value.get("remaining_work_document")
    assert remaining_work == "docs/briefs/omnigent-runtime-plane-remaining-work.md"
    assert (ROOT / remaining_work).is_file()
    assert value.get("cutover_authorized") is False
    assert "implementation only" in str(value.get("evidence_policy"))
    assert value.get("defaults") == {
        "OC_HANDS_MANAGED_CREATE": "disabled",
        "hands.orchestration.enabled": False,
        "legacy_runner_lane_retained": True,
    }
    gates = value.get("gates")
    live = value.get("live_requirements")
    assert isinstance(gates, list) and isinstance(live, list)
    assert [row.get("id") for row in gates] == [f"M{index}" for index in range(11)]
    live_by_id = {row.get("id"): row for row in live}
    assert len(live_by_id) == len(live) == 10
    assert set(live_by_id) == {f"LIVE-{index:02d}" for index in range(1, 11)}
    assert all(row.get("status") in {"pending", "blocked"} for row in live)
    for gate in gates:
        assert gate.get("release_status") in {
            "pending-external-live", "blocked-upstream-seam-optional",
        }
        evidence = gate.get("evidence")
        requirements = gate.get("live_requirements")
        assert isinstance(evidence, list) and evidence
        assert isinstance(requirements, list) and requirements
        for relative in evidence:
            assert isinstance(relative, str) and (ROOT / relative).is_file(), relative
        assert all(identity in live_by_id for identity in requirements)
    m10 = gates[-1]
    m9 = gates[-2]
    assert "hands/providers/omnigent/tests/selftest_omnigent_host_server.py" in gates[0]["evidence"]
    assert "hands/providers/omnigent/tests/selftest_omnigent_host_server.py" in gates[2]["evidence"]
    assert "hands/providers/omnigent/tests/selftest_omnigent_orchestration_server.py" in m9["evidence"]
    assert m10.get("implementation") == "audit-only"
    assert m10.get("release_status") == "blocked-upstream-seam-optional"
    assert live_by_id["LIVE-10"].get("status") == "blocked"


if __name__ == "__main__":
    check()
    print("Omnigent completion matrix: 11 implementation gates tracked; cutover remains fail-closed")
