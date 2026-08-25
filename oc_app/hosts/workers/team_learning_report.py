"""Scheduled Team learning report worker."""

from oc_app.bootstrap.operations import build_team_operations


def main(argv=None) -> int:
    return build_team_operations().run_learning_report(argv)


if __name__ == "__main__":
    raise SystemExit(main())
