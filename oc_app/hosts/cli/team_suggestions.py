"""CLI host for publishing Team governance suggestions."""

from oc_app.bootstrap.operations import build_team_operations


def main(argv=None) -> int:
    return build_team_operations().publish_suggestions(argv)


if __name__ == "__main__":
    raise SystemExit(main())
