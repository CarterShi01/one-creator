"""Scheduled Team usage collection worker."""

from oc_app.bootstrap.jobs import team_usage_sweep_main as main


if __name__ == "__main__":
    raise SystemExit(main())
