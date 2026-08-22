"""Contract checks for Project's closed components declaration."""

from __future__ import annotations

from pydantic import ValidationError

from oc_app.domains.project.models import ComponentsConfig, default_components


def main() -> int:
    default = default_components()
    assert all(default.has(name) for name in ("workitem", "intent", "memory", "document"))
    narrowed = ComponentsConfig.model_validate({
        "version": 1, "workitem": {"enabled": True}, "intent": {"enabled": False},
        "memory": {"enabled": True}, "document": {"enabled": False},
    })
    assert narrowed.has("workitem") and not narrowed.has("intent") and not narrowed.has("document")
    try:
        ComponentsConfig.model_validate({"version": 1, "workitem": {"enabled": True}})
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
