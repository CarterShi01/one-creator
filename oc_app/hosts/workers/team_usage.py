"""Scheduled Team usage collection worker."""

from oc_app.bootstrap.operations import build_team_operations


def main(argv=None) -> int:
    return build_team_operations().run_usage_sweep(argv)


if __name__ == "__main__":
    raise SystemExit(main())
