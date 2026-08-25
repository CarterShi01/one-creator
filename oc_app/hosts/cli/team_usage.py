"""CLI host for querying and recording Team usage."""

from oc_app.bootstrap.operations import build_team_operations


def main(argv=None) -> int:
    return build_team_operations().run_usage(argv)


if __name__ == "__main__":
    raise SystemExit(main())
