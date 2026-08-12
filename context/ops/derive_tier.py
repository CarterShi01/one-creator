#!/usr/bin/env python3
"""`tier = f(subject, medium)` — the only implementation. See context-layers.md.

`tier` is derived, never declared. It survives because assertions like
`api.doc_ids(tier=…)` are referenced from append-only prose that cannot be
changed. Treat a tier you read as a historical number, not something to reason
from.

No second copy of this mapping anywhere: one mapping in two places is two things
that drift.

An off-table combination raises rather than falling back. A silent default is a
shape this repo has been burned by repeatedly. A `(subject, medium)` outside
`TIER` means some kind of context is not in the model — a design problem to fix in
`context-layers.md`, not a `.get(key, 3)` here.
"""

# ── Derivation table, copied verbatim from context-layers.md ────────────────
#
# There are two criteria; do not add a third:
#     subject = who defines this context's lifetime
#     medium  = which of the six media its truth lives in (storage-plane.md §3)
#
# This also resolves the old tier-3 ambiguity, where project-long memory and
# cross-project global memory shared one number: under (subject, medium) they
# separate cleanly while the tier numbers stay the same.
TIER = {
    ("hand-session", "federated"):     0,
    ("workitem",     "memory-center"): 1,
    ("project",      "git-repo"):      2,
    ("project",      "memory-center"): 3,
    ("principal",    "memory-center"): 3,
    ("principal",    "federated"):     3,   # USER.md — a red line; OC does not own it
    ("principal",    "filesystem"):    3,   # Central Desk — the principal's long-term file space
}


class UnmappedCarrierError(KeyError):
    """`(subject, medium)` is not in `TIER`.

    Subclassing `KeyError` is deliberate, and the remedy is in the exception
    message rather than in a document the reader has to find.
    """


def derive_tier(subject, medium):
    """`(subject, medium) → tier`. An off-table combination raises
    `UnmappedCarrierError`; there is never a fallback."""
    key = (subject, medium)
    if key not in TIER:
        raise UnmappedCarrierError(
            "(subject=%r, medium=%r) 不在 TIER 表里 —— 停下来报告,不要在这里补默认值。"
            "这说明有一类上下文不在模型里,是设计问题不是实现问题:"
            "回 docs/design/context-layers.md 改映射表。已知组合:%s"
            % (subject, medium, sorted(TIER)))
    return TIER[key]


def tier_of(carrier):
    """One `carriers[]` entry → tier. A missing `subject`/`medium` also raises: absent
    is not a default tier."""
    return derive_tier(carrier.get("subject"), carrier.get("medium"))
