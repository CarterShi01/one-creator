"""CLI host for Project Intent Dream packet generation and validation."""

from oc_app.bootstrap.operations import build_project_intent_dream_command


def main(argv=None) -> int:
    return build_project_intent_dream_command()(argv)


if __name__ == "__main__":
    raise SystemExit(main())
