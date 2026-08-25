"""OTLP/HTTP host for Team resource-usage telemetry."""

from oc_app.bootstrap.jobs import team_otel_main as main


if __name__ == "__main__":
    raise SystemExit(main())
