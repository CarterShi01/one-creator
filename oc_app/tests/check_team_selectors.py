"""Characterization tests for Team's selector language."""

from oc_app.domains.team.selectors import matches, parse_selector, specificity


def main() -> int:
    context = {"name": "dev", "division": "engineering/backend", "hand": "codex", "project": "*"}
    assert matches(parse_selector("division ~ engineering"), context)
    assert matches(parse_selector("hand == codex and project in [*,one-creator]"), context)
    assert not matches(parse_selector("not hand == codex"), context)
    assert specificity(parse_selector("name == dev")) > specificity(parse_selector("division ~ engineering"))
    print("oc_app Team: selector grammar, subtree matching, and specificity pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
