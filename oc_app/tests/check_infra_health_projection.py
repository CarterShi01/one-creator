"""Operations catalog keeps deployed inventory visible without inventing health."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from oc_app.modules.operations.adapters.health_projection import PersistedOperationsProjection


class Declarations:
    def resources(self):
        return [{
            "name": "gateway", "ref": "deployed-unit://core/gateway", "category": "mechanism",
            "critical": True, "presence": "active", "recovery": {"how": "restart"},
        }, {
            "name": "core", "ref": "machine://core", "category": "machine",
            "critical": True, "presence": "active", "recovery": {"how": "rebuild"},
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

    print("Operations health projection: static inventory, unknown and landed red semantics pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
