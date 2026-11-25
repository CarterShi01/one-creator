"""Stable OC business failures translated only at transport boundaries."""


class CodedBusinessFailure:
    """Marker for a deliberate, redacted business refusal with a stable code."""

    error_code: str


class InvalidInput(ValueError, CodedBusinessFailure):
    """The supplied value is structurally valid JSON but invalid for OC."""

    error_code = "schema_invalid"


class RevisionConflict(RuntimeError, CodedBusinessFailure):
    """A compare-and-swap or revision fence rejected stale caller state."""

    error_code = "revision_conflict"


__all__ = ["CodedBusinessFailure", "InvalidInput", "RevisionConflict"]
