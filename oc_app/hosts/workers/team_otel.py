"""OTLP/HTTP host for Team resource-usage telemetry."""

from oc_app.bootstrap.operations import build_team_operations


def main(argv=None) -> int:
    return build_team_operations().run_otel_ingest(argv)


if __name__ == "__main__":
    raise SystemExit(main())
