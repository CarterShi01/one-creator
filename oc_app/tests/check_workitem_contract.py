"""Direct receipt for the OC App WorkItem document/Artifact contract."""
from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from oc_app.modules.workitem.domain import (artifact_index_errors, harvest_destinations,
                                             long_term_destinations, required_document_paths)


def main() -> int:
    checks = []
    def check(name, condition):
        print(("PASS " if condition else "FAIL ") + name)
        checks.append(bool(condition))

    check("required document paths are explicit and complete",
          required_document_paths() == ("context/spec.md", "context/plan.md", "context/acceptance.md"))
    check("harvest vocabulary is a closed six-token set",
          harvest_destinations() == ("adr", "design", "learn", "none", "research", "todo"))
    check("long-term harvest is the explicit durable subset",
          long_term_destinations() == ("adr", "design", "learn", "research"))
    valid = {"schema_version": 1, "workitem_ref": "workitem://demo/wi_contract-test",
             "artifacts": [{"artifact_id": "release", "title": "Release",
                            "producer_card_ref": "kanban://demo/wi_contract-test-closeout/CARD-1",
                            "producer_role_ref": "agent://architect",
                            "refs": ["repo://demo/README.md"], "summary": "Accepted",
                            "verified_by_refs": ["work://demo/wi_contract-test-closeout/context/acceptance.md"]}]}
    check("valid Artifact Index is accepted", not artifact_index_errors(valid))
    invalid = {**valid, "artifacts": [*valid["artifacts"], dict(valid["artifacts"][0])]} 
    check("duplicate artifact ID is rejected", bool(artifact_index_errors(invalid)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
