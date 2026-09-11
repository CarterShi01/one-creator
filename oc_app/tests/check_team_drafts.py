"""Team declaration proposals: pending review, founder gate, and what approval means."""
import os
import tempfile
from types import SimpleNamespace

from oc_app.modules.team.adapters import JsonDraftRepository
from oc_app.modules.team.application import TeamActor, TeamApplication
from oc_app.tests.team_sql_fixture import initialize
from pathlib import Path


def main() -> int:
    previous = os.environ.get("OC_STORAGE_ROOT")
    with tempfile.TemporaryDirectory() as temp:
        os.environ["OC_STORAGE_ROOT"] = temp
        identity = {"founder": False, "principal": "partner",
                    "permissions": {"team.govern"}}
        application = TeamApplication(
            SimpleNamespace(), JsonDraftRepository(factory=initialize(Path(temp) / 'team.db').relational),
            actor=lambda: TeamActor(
                identity["principal"], founder=identity["founder"],
                permissions=frozenset(identity["permissions"]),
            ),
            clock=lambda: "2026-08-25T00:00:00Z", draft_id=lambda: "trd_test",
        )
        created = application.create_draft(
            kind="scope_change", title="Reviewer", reason="test",
            name="reviewer-test", target_scope="role",
            body="labels:\n  hand: cc\n  project: '*'\ndescription: test reviewer",
        )
        draft_id = created["draft"]["draft_id"]

        listed = application.list_drafts()
        assert listed["count"] == 1, listed
        # A listing carries a preview, never the whole body.
        assert "body" not in listed["drafts"][0], listed["drafts"][0]
        assert application.get_draft(draft_id)["draft"]["body"], "detail must carry the body"

        approved = application.decide_draft(draft_id=draft_id, decision="approve")
        # Approval authorises a change; it does not make one. The declaration is
        # code now, so applying it goes through review like any other code.
        assert approved["draft"]["status"] == "approved", approved
        assert approved["result"]["applies_to"].endswith("/profiles/"), approved
        assert "pull request" in approved["result"]["next_step"], approved

        again = application.decide_draft(draft_id=draft_id, decision="dismiss")
        assert again == {"ok": False, "error": "not_pending"}, again
        identity["permissions"].clear()
        try:
            application.list_drafts()
        except PermissionError as error:
            assert "permission_required:team.govern" in str(error)
        else:
            raise AssertionError("revoked caller listed Team governance drafts")

    if previous is None:
        os.environ.pop("OC_STORAGE_ROOT", None)
    else:
        os.environ["OC_STORAGE_ROOT"] = previous
    print("oc_app Team drafts: capability gate and approval-as-authorisation pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
