"""Operations keeps deployment facts owner-scoped without adding node kinds."""

from oc_app.modules.operations.domain import normalize_owner_ref, owned_by
from oc_app.modules.operations.application import OperationsApplication


class _Declarations:
    def runtime_descriptors(self):
        return [
            {"id": "resident-hermes", "owner": "hermes/runtime", "consumers": []},
            {"id": "agentgateway", "owner": "substrate/tool-access/gateway",
             "consumers": ["resident-hermes"]},
            {"id": "other", "owner": "other", "consumers": ["interactive-hands"]},
        ]

    def raw(self):
        return {"deployed_units": []}

    def validation_errors(self):
        return []

    def unregistered_findings(self):
        return [], []


class _Projection:
    def catalog(self, declarations):
        return {
            "available": True,
            "health_available": False,
            "observed_at": None,
            "buckets": {"unknown": [
                {"name": "unreconciled-health-only", "state": "unknown"},
                {"name": "hermes-agent", "owner_ref": "hermes/resident-runtime", "state": "unknown"},
                {"name": "agentgateway", "owner_ref": "substrate/tool-access/gateway", "state": "green"},
            ]},
        }


def main() -> int:
    assert normalize_owner_ref("/hermes/scheduling/") == "hermes/scheduling"
    assert owned_by("hermes/scheduling", "hermes")
    assert owned_by("hermes/scheduling", "hermes/scheduling")
    assert not owned_by("hermes-extra/scheduling", "hermes")
    try:
        normalize_owner_ref("")
    except ValueError:
        pass
    else:
        raise AssertionError("empty owner_ref must fail")
    view = OperationsApplication(_Declarations(), _Projection()).resident_status(
        "resident-hermes"
    )
    assert [row["name"] for row in view["owned"]] == ["hermes-agent"]
    assert [row["id"] for row in view["dependencies"]] == ["agentgateway"]
    assert view["dependencies"][0]["health_state"] == "green"
    print("Operations: hierarchical Role ownership is segment-safe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
