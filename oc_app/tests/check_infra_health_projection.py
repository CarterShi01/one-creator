"""Operations catalog keeps deployed inventory visible without inventing health."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

from oc_app.modules.operations.adapters.health_projection import PersistedOperationsProjection


class Declarations:
    def resources(self):
        return [{
            "name": "gateway", "ref": "deployed-unit://core/gateway", "category": "mechanism",
            "critical": True, "presence": "active", "recovery": {"how": "restart"},
        }, {
            "name": "core", "ref": "machine://core", "category": "machine",
            "critical": True, "presence": "active", "recovery": {"how": "rebuild"},
        }, {
            "name": "codex-core", "ref": "hand://codex-core", "category": "hand",
            "machine_ref": "machine://core", "engine": "codex", "critical": False,
            "presence": "active", "recovery": {"how": "login"},
        }]

    def expectations(self):
        return [{"name": "gateway-check", "asserts": "deployed-unit://core/gateway", "severity": "critical", "source": "derived"}]

    def edges(self):
        return [{"src": "capability://chat", "rel": "backed_by", "dst": "deployed-unit://core/gateway"}]

    def findings(self):
        return []


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="infra-projection-") as directory:
        receipt = Path(directory) / "health.json"
        projection = PersistedOperationsProjection(receipt)
        missing = projection.catalog(Declarations())
        atom = missing["buckets"]["mechanism"][0]
        assert not missing["health_available"] and atom["health"] == "unknown"
        assert atom["expectations"][0]["state"] == "unknown"
        assert atom["impacted_capabilities"] == ["chat"]

        receipt.write_text(json.dumps({"at": 1, "results": {"gateway": {
            "state": "red", "detail": "down", "expectations": [{
                "name": "gateway-check", "state": "red", "detail": "port closed",
            }],
        }}}), encoding="utf-8")
        landed = projection.catalog(Declarations())
        atom = landed["buckets"]["mechanism"][0]
        assert landed["health_available"] and atom["health"] == "red"
        assert atom["expectations"][0]["detail"] == "port closed"

        node = SimpleNamespace(
            node_id="omnigent:core:codex", machine_ref="machine://core",
            executor="codex", health="ok", active=1,
        )
        snapshot = SimpleNamespace(
            availability="available", observed_at="2026-08-29T14:00:00Z",
            linked_machine_refs=("machine://core",), nodes=(node,),
            node_sources={node.node_id: {
                "source": "omnigent", "capacity_basis": "conservative-single-seat",
            }},
        )
        runtime = PersistedOperationsProjection(
            receipt, runtime_snapshot=lambda: snapshot, runtime_source=lambda: "omnigent",
        ).catalog(Declarations())
        machine = runtime["buckets"]["machine"][0]
        hand = runtime["buckets"]["hand"][0]
        assert machine["agent_runtime"]["source"] == "omnigent"
        assert machine["agent_runtime"]["active_sessions"] == 1
        assert hand["runtime_truth"]["configured"] is True
        assert hand["health"] == "ok" and hand["presence"] is True
    print("Operations health projection: static inventory, unknown and landed red semantics pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
