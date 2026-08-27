"""Append-only WorkItem concern ledger and anchoring rules."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, model_validator


_REF = re.compile(r"^(new|(?:success|constraint|premise|not_this):[0-9]{1,3})$")


class LedgerEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str
    verdict: str
    one_line: str = Field(min_length=1, max_length=600)
    evidence_ref: str | None = Field(default=None, min_length=1, max_length=400)
    card_ref: str | None = None
    acked: bool | None = None
    at: str = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def consistent_identity(self) -> "LedgerEntry":
        if not _REF.fullmatch(self.ref):
            raise ValueError("invalid ledger ref")
        if (self.ref == "new") != (self.verdict == "new"):
            raise ValueError("ledger ref 'new' requires verdict 'new' and vice versa")
        if self.verdict not in {"met", "shifted", "broken", "new"}:
            raise ValueError("invalid ledger verdict")
        if self.acked and self.verdict not in {"broken", "new"}:
            raise ValueError("only unresolved ledger entries may be acknowledged")
        return self


def validate_anchors(entries: list[LedgerEntry], *, success_criteria: list[str], constraints: list[str],
                     premises: list[str] | None = None, not_this: list[str] | None = None) -> None:
    sources = {"success": success_criteria, "constraint": constraints, "premise": premises or [], "not_this": not_this or []}
    for entry in entries:
        if entry.ref == "new":
            continue
        prefix, index = entry.ref.split(":", 1)
        if int(index) >= len(sources[prefix]):
            raise ValueError(f"ledger ref is not anchored to a declared concern: {entry.ref}")


__all__ = ["LedgerEntry", "validate_anchors"]
