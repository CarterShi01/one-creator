"""Team declaration proposals: pending review, founder gate, and what approval means."""
import os
import tempfile
from pathlib import Path

from oc_app.domains.team import drafts


def main() -> int:
    previous = os.environ.get("OC_STORAGE_ROOT")
    with tempfile.TemporaryDirectory() as temp:
        os.environ["OC_STORAGE_ROOT"] = temp
        created = drafts.create(
            kind="scope_change", title="Reviewer", reason="test",
            name="reviewer-test", target_scope="role",
            body="labels:\n  hand: cc\n  project: '*'\ndescription: test reviewer",
            source="test", created_by="founder")
        draft_id = created["draft"]["draft_id"]

        listed = drafts.list_()
        assert listed["count"] == 1, listed
        # A listing carries a preview, never the whole body.
        assert "body" not in listed["drafts"][0], listed["drafts"][0]
        assert drafts.get(draft_id)["draft"]["body"], "detail must carry the body"

        try:
            drafts.decide(draft_id=draft_id, decision="approve",
                          decided_by="member", founder=False)
        except PermissionError:
            pass
        else:
            raise AssertionError("non-founder approved a Team draft")

        approved = drafts.decide(draft_id=draft_id, decision="approve",
                                 decided_by="founder", founder=True)
        # Approval authorises a change; it does not make one. The declaration is
        # code now, so applying it goes through review like any other code.
        assert approved["draft"]["status"] == "approved", approved
        assert approved["result"]["applies_to"].endswith("/profiles/"), approved
        assert "pull request" in approved["result"]["next_step"], approved

        again = drafts.decide(draft_id=draft_id, decision="dismiss",
                              decided_by="founder", founder=True)
        assert again == {"ok": False, "error": "not_pending"}, again

    if previous is None:
        os.environ.pop("OC_STORAGE_ROOT", None)
    else:
        os.environ["OC_STORAGE_ROOT"] = previous
    print("oc_app Team drafts: pending review, founder gate, and approval-as-authorisation pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
