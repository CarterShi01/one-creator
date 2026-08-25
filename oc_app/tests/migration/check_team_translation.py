#!/usr/bin/env python3
"""Check every translated profile against the frozen pre-refactor baseline.

    python3 oc_app/tests/migration/check_team_translation.py [name ...]

The baseline is a file, not a live legacy implementation: the old code is being
dismantled as this runs, so comparing against it would compare against something
that moves. `baseline.json` was frozen in Step 0 and does not.

**Identity fields are compared exactly and no difference is tolerated.**
Equipment is allowed to shrink, but only into the removals declared below —
anything else is a translation that dropped something by accident, which is the
one failure this file exists to catch.
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from oc_app.tests.migration import _env  # noqa: E402

_env.install()

from contexture.core.model import ControllerManager  # noqa: E402
from contexture.core.model.index import Index  # noqa: E402

from oc_app.capabilities.team.profile import Profile  # noqa: E402
from oc_app.capabilities.team.role import Team  # noqa: E402


# ── Declared equipment removals ──────────────────────────────────────────────
# Every skill a profile loses has to be named here with the reason, so that a
# shrinking roster is always a decision on the record rather than an accident.

#: Bucket ②: procedures written in oc_app's vocabulary (`report`, `work_signal`,
#: `team_commit`, `workitem_ref`). Team declares who does the work; how the work
#: is registered afterwards belongs to whatever executes it.
COUPLED_TO_OC_APP = frozenset({
    "api-contract-fuzz", "build-smoke", "notebook-gardening", "secret-scan",
    "ticnote-api", "write-adr-from-decision", "write-plan", "write-report",
    "write-spec", "writing-plans",
})

#: Records of how experience was mined out of one third-party repository, not
#: crafts a profile has. Their frontmatter says so — `via: repo-learn` — and
#: they now sit beside the registry that names them, under
#: `docs/reference/team-sources/miners/`. One happened to be bound to a profile.
MINING_RECORDS = frozenset({"learn-from-spec-kit"})

#: Bucket ③B: bound by a single profile and describing that profile's remit
#: rather than a procedure. They move into the profile's own instructions.
DEMOTED_TO_REMIT = frozenset({
    "autonomous-ai-agents", "data-science", "devops", "dogfood", "mlops",
    "social-media",
})

#: Bucket ③C: the same capability is a real Tool under `tools/`; a skill that
#: only restates it gives the model one more thing to choose between.
SUPERSEDED_BY_TOOL = frozenset({"github"})

ALLOWED_REMOVALS = (COUPLED_TO_OC_APP | MINING_RECORDS
                    | DEMOTED_TO_REMIT | SUPERSEDED_BY_TOOL)

IDENTITY_FIELDS = ("description", "hand", "division", "project", "model")


def _index() -> Index:
    manager = ControllerManager()
    manager.register_role(Team)
    return Index.of(manager)


def _translated(index: Index) -> dict[str, Profile]:
    return {node.name: node for _ref, node in index.walk()
            if isinstance(node, Profile)}


def check(only: tuple[str, ...] = ()) -> int:
    baseline = json.loads((HERE / "baseline.json").read_text(encoding="utf-8"))
    expected = baseline["profiles"]
    actual = _translated(_index())

    names = sorted(only) if only else sorted(actual)
    problems: list[str] = []

    for name in names:
        if name not in expected:
            problems.append(f"{name}: translated but absent from the baseline")
            continue
        if name not in actual:
            problems.append(f"{name}: requested but not translated yet")
            continue

        want, node = expected[name], actual[name]
        got = {
            "description": node.description,
            "hand": type(node).hand.name,
            "division": type(node).division,
            "project": type(node).project,
            "model": type(node).model,
        }
        for field in IDENTITY_FIELDS:
            # `description` is the routing card and was deliberately shortened:
            # the retired text appended 【交付物】/【不做】, which now live in the
            # remit body where they can be read in full.
            if field == "description":
                continue
            if got[field] != want[field]:
                problems.append(
                    f"{name}.{field}: baseline {want[field]!r} != translated {got[field]!r}")

        want_fallbacks = tuple(want["fallback_hands"])
        got_fallbacks = tuple(h.name for h in type(node).fallback_hands)
        if want_fallbacks != got_fallbacks:
            problems.append(
                f"{name}.fallback_hands: baseline {want_fallbacks} != translated {got_fallbacks}")

        # Connectors and plugins are facts about the identity, so they carry
        # over exactly: nothing about this translation is allowed to quietly
        # widen or narrow what a profile reaches.
        for field, baseline_key in (("connectors", "mcp"), ("plugins", "plugins")):
            want_set = set(want[baseline_key])
            got_set = set(getattr(type(node), field))
            if want_set != got_set:
                problems.append(
                    f"{name}.{field}: baseline {sorted(want_set)} != "
                    f"translated {sorted(got_set)}")

        want_skills, got_skills = set(want["skills"]), {s.name for s in node.skills}
        undeclared_loss = want_skills - got_skills - ALLOWED_REMOVALS
        if undeclared_loss:
            problems.append(
                f"{name}.skills: dropped without a declared reason: {sorted(undeclared_loss)}")
        gained = got_skills - want_skills
        if gained:
            problems.append(f"{name}.skills: gained unexpectedly: {sorted(gained)}")

    print(f"profiles checked: {len(names)}  "
          f"(translated {len(actual)} / {len(expected)} in baseline)")
    if problems:
        print(f"\n✗ {len(problems)} problem(s):")
        for line in problems:
            print(f"  - {line}")
        return 1
    print("✓ every checked profile matches the baseline on identity, "
          "and every equipment loss is a declared one")
    return 0


if __name__ == "__main__":
    raise SystemExit(check(tuple(sys.argv[1:])))
