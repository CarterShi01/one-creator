"""Contract checks for Project's closed components declaration."""

from __future__ import annotations

from pydantic import ValidationError

from oc_app.modules.project.domain import ComponentsConfig, default_components


def main() -> int:
    default = default_components()
    assert default.version == 2 and all(default.has(name) for name in ("workitem", "intent"))
    # Persisted v1 rows are narrowed at the model boundary; genres and memory
    # now belong to ProjectContext rather than Project components.
    narrowed = ComponentsConfig.model_validate({
        "version": 1, "workitem": {"enabled": True}, "intent": {"enabled": False},
        "memory": {"enabled": True}, "document": {"enabled": False},
    })
    assert narrowed.version == 2 and narrowed.has("workitem") and not narrowed.has("intent")
    try:
        ComponentsConfig.model_validate({"version": 2, "workitem": {"enabled": True}})
    except ValidationError:
        pass
    else:
        raise AssertionError("partial components declaration was accepted")
    try:
        ComponentsConfig.model_validate({})
    except ValidationError:
        pass
    else:
        raise AssertionError("an explicit empty components declaration was accepted")
    try:
        default.has("typo")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown component was silently treated as disabled")
    print("oc_app Project components: closed shape and defaults pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
