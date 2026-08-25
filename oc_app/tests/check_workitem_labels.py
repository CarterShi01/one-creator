"""WorkItem label closed-set validation."""

from __future__ import annotations

from pydantic import ValidationError

from oc_app.modules.workitem.domain import Labels


def main() -> int:
    labels = Labels.model_validate({"kind": "feature", "intent": "build", "source": "founder", "impact": "medium",
        "urgency": "normal", "risk": "low", "horizon": "this-week", "tags": ["migration", "contexture"]})
    assert labels.kind == "feature"
    try:
        Labels.model_validate(labels.model_dump() | {"tags": ["duplicate", "duplicate"]})
    except ValidationError:
        pass
    else:
        raise AssertionError("duplicate WorkItem tags were accepted")
    print("oc_app WorkItem labels: closed dimensions and tag invariant pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
