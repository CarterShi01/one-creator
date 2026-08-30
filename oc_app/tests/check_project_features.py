"""Contract checks for Project's closed feature declaration."""

from __future__ import annotations

from pydantic import ValidationError

from oc_app.modules.project.domain import ProjectFeatures, default_project_features


def main() -> int:
    default = default_project_features()
    assert default.version == 2 and all(default.has(name) for name in ("tasks", "intent"))
    # Test data is intentionally disposable: old v1 declarations are rejected
    # instead of keeping a permanent compatibility vocabulary in production.
    try:
        ProjectFeatures.model_validate({
            "version": 1, "workitem": {"enabled": True}, "intent": {"enabled": False},
        })
    except ValidationError:
        pass
    else:
        raise AssertionError("retired Project feature vocabulary was accepted")
    try:
        ProjectFeatures.model_validate({"version": 2, "tasks": {"enabled": True}})
    except ValidationError:
        pass
    else:
        raise AssertionError("partial components declaration was accepted")
    try:
        ProjectFeatures.model_validate({})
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
    print("oc_app Project features: closed shape and defaults pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
