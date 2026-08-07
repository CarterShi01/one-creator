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
    print("PASS team draft approval context reaches team_upsert writer")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
