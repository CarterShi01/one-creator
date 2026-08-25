"""CLI host for querying and recording Team usage."""

from oc_app.bootstrap.jobs import team_usage_main as main


if __name__ == "__main__":
    raise SystemExit(main())
