"""Application boundary for Team telemetry and governance hosts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class CommandPort(Protocol):
    def main(self, argv=None) -> int: ...


@dataclass(frozen=True, slots=True)
class TeamOperationsApplication:
    usage: CommandPort
    usage_sweep: CommandPort
    otel_ingest: CommandPort
    learning_report: CommandPort
    suggestions: CommandPort

    def run_usage(self, argv=None) -> int:
        return self.usage.main(argv)

    def run_usage_sweep(self, argv=None) -> int:
        return self.usage_sweep.main(argv)

    def run_otel_ingest(self, argv=None) -> int:
        return self.otel_ingest.main(argv)

    def run_learning_report(self, argv=None) -> int:
        return self.learning_report.main(argv)

    def publish_suggestions(self, argv=None) -> int:
        return self.suggestions.main(argv)


__all__ = ["CommandPort", "TeamOperationsApplication"]
