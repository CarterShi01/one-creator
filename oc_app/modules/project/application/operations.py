"""Application boundary for Project governance and maintenance hosts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class PortfolioReviewPort(Protocol):
    def main(self, argv=None) -> int: ...


@dataclass(frozen=True, slots=True)
class ProjectOperationsApplication:
    portfolio: PortfolioReviewPort

    def review_portfolio(self, argv=None) -> int:
        return self.portfolio.main(argv)


__all__ = ["PortfolioReviewPort", "ProjectOperationsApplication"]
