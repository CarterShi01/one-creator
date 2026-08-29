"""Operations keeps deployment facts owner-scoped without adding node kinds."""

from oc_app.modules.operations.domain import normalize_owner_ref, owned_by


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
    print("Operations: hierarchical Role ownership is segment-safe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
