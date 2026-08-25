"""CLI host for publishing Project governance suggestions."""

from oc_app.bootstrap.jobs import project_suggestions_main as main


if __name__ == "__main__":
    raise SystemExit(main())
