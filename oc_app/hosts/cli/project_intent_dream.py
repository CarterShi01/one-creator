"""CLI host for Project Intent Dream packet generation and validation."""

from oc_app.bootstrap.jobs import project_intent_dream_main as main


if __name__ == "__main__":
    raise SystemExit(main())
