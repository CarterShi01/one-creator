import os
import tempfile
from pathlib import Path

from oc_app.domains.team import drafts
from oc_app.domains.team.infrastructure.declaration_writer import TeamDeclarationWriter


def main() -> int:
    previous = os.environ.get("OC_STORAGE_ROOT")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp); os.environ["OC_STORAGE_ROOT"] = temp
        data = Path("oc_app/domains/team/infrastructure/declaration_data/core")
        roster, catalog = root / "roster.yaml", root / "catalog.yaml"
        roster.write_text((data / "roster.yaml").read_text()); catalog.write_text((data / "catalog.yaml").read_text())
        writer = TeamDeclarationWriter(roster, catalog)
        created = drafts.create(kind="scope_change", title="Reviewer", reason="test", name="reviewer-test", target_scope="role",
                                body="labels:\n  hand: cc\n  project: '*'\ndescription: test reviewer", source="test", created_by="founder")
        draft_id = created["draft"]["draft_id"]
        assert drafts.list_()["count"] == 1 and "body" not in drafts.list_()["drafts"][0]
        try: drafts.decide(writer, draft_id=draft_id, decision="approve", decided_by="member", founder=False)
        except PermissionError: pass
        else: raise AssertionError("non-founder approved Team draft")
        applied = drafts.decide(writer, draft_id=draft_id, decision="approve", decided_by="founder", founder=True)
        assert applied["draft"]["status"] == "applied" and "reviewer-test" in roster.read_text()
    if previous is None: os.environ.pop("OC_STORAGE_ROOT", None)
    else: os.environ["OC_STORAGE_ROOT"] = previous
    print("oc_app Team drafts: pending review and founder-gated apply pass")
    return 0

if __name__ == "__main__": raise SystemExit(main())
