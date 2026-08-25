"""CLI host for the Project portfolio review."""

from oc_app.bootstrap.jobs import project_portfolio_main as main


if __name__ == "__main__":
    raise SystemExit(main())
