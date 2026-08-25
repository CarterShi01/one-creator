"""CLI host for publishing Team governance suggestions."""

from oc_app.bootstrap.jobs import team_suggestions_main as main


if __name__ == "__main__":
    raise SystemExit(main())
