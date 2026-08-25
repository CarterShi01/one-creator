"""WorkItem ContextPack contract over the typed aggregate."""

from oc_app.modules.workitem.domain import WorkItem
from oc_app.modules.workitem.application import compile_workitem_context
from oc_app.tests.check_workitem_model import payload


def main() -> int:
    item = WorkItem.model_validate(payload())
    pack = compile_workitem_context(item, budget=2)
    assert pack["subject_ref"] == item.ref and pack["truncated"]
    assert [row["id"] for row in pack["inventory"]["sources"]] == ["workitem", "work-unit"]
    assert pack["inventory"]["channels"][0]["read_via"] == "board://{project}/mine"
    print("oc_app WorkItem ContextPack: required sources, bounded omissions, and execution channel pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
