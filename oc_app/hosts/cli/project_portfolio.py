"""CLI host for the Project portfolio review."""

from oc_app.bootstrap.operations import build_project_portfolio


def main(argv=None) -> int:
    return build_project_portfolio().review_portfolio(argv)


if __name__ == "__main__":
    raise SystemExit(main())
