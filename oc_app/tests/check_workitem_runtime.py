"""WorkItem execution binding contract."""

from __future__ import annotations

from pydantic import ValidationError

from oc_app.modules.workitem.domain import RuntimeBinding


def main() -> int:
    pending = RuntimeBinding(board_ref="kanban://one-creator/wi_ship-release", binding_state="pending", last_error=None)
    assert pending.binding_state == "pending"
    try:
        RuntimeBinding(board_ref=pending.board_ref, binding_state="bound", last_error=None)
    except ValidationError:
        pass
    else:
        raise AssertionError("bound WorkItem without root card was accepted")
    print("oc_app WorkItem runtime: binding contract passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
