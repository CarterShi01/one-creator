#!/usr/bin/env python3
"""Team draft approval must pass concrete approval refs to the final writer."""

import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402
import team_drafts as DRAFTS  # noqa: E402


def main():
    seen = []

    def fake_team_upsert(scope, name, body, **kwargs):
        seen.append({"scope": scope, "name": name, "body": body, **kwargs})
        return {"ok": True}

    DRAFTS.register_team_upsert(fake_team_upsert)
    out = DRAFTS._apply_team_entry(
        {"target_scope": "role", "name": "reviewer", "body": "description: Review\n",
         "draft_id": "td_1"},
        approval_ref="records://approval:cockpit:team-draft:td_1",
        approval_choice="once",
        approval_source="cockpit:team-draft",
    )
    assert out == {"ok": True}, out
    assert seen == [{
        "scope": "role",
        "name": "reviewer",
        "body": "description: Review\n",
        "intent_id": "team-draft:td_1",
        "approval_ref": "records://approval:cockpit:team-draft:td_1",
        "approval_choice": "once",
        "approval_source": "cockpit:team-draft",
    }], seen

    # `/next` 先 list 收件、聚焦后才 get。list 不得把所有候选正文灌进 prompt，
    # get/apply 则必须保留完整正文。
    stored = [{
        "draft_id": "trd_pending_1",
        "kind": "skill_candidate",
        "status": "pending",
        "title": "A skill",
        "reason": "because",
        "effect": "team behavior changes",
        "skill_content": "---\nname: a-skill\n---\n" + "x" * 2000,
        "body": "description: " + "y" * 2000,
        "targets": [{"object_ref": "resource://skill/a-skill"}],
    }]
    originals = (DRAFTS._stored_items, DRAFTS._legacy_candidates,
                 DRAFTS._legacy_suggestions, DRAFTS._ledger_path)
    DRAFTS._stored_items = lambda: stored
    DRAFTS._legacy_candidates = lambda: []
    DRAFTS._legacy_suggestions = lambda: []
    DRAFTS._ledger_path = lambda ensure_dir=False: "/test/team-drafts.json"
    try:
        listed = DRAFTS.list_drafts(status="pending", include_legacy=True)
        summary = listed["drafts"][0]
        assert listed["count"] == 1, listed
        assert "skill_content" not in summary and "body" not in summary, summary
        assert len(summary["skill_content_preview"]) == 1200, summary
        assert len(summary["body_preview"]) == 1200, summary
        detail = DRAFTS.get_draft("trd_pending_1")["draft"]
        assert len(detail["skill_content"]) > 1200 and len(detail["body"]) > 1200, detail
    finally:
        (DRAFTS._stored_items, DRAFTS._legacy_candidates,
         DRAFTS._legacy_suggestions, DRAFTS._ledger_path) = originals

    print("PASS team draft approval context + bounded list/full get contract")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
