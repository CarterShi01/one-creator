"""WorkItem stable ref contract check."""

from __future__ import annotations

from oc_app.modules.workitem.domain import make_workitem_ref, parse_workitem_ref


def main() -> int:
    ref = make_workitem_ref("one-creator", "wi_ship-release")
    assert parse_workitem_ref(ref) == ("one-creator", "wi_ship-release")
    for invalid in ("workitem://one-creator/no-prefix", "workitem://bad-/wi_ok", "workitem://one-creator/wi_bad-"):
        try:
            parse_workitem_ref(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted invalid WorkItem ref: {invalid}")
    print("oc_app WorkItem refs: stable address contract passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
