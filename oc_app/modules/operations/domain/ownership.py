"""Contexture Role ownership is hierarchical and segment-safe."""


def normalize_owner_ref(value: str) -> str:
    ref = str(value or "").strip().strip("/")
    if not ref:
        raise ValueError("owner_ref is required")
    if any(not segment for segment in ref.split("/")):
        raise ValueError("owner_ref contains an empty segment")
    return ref


def owned_by(candidate: str, owner_ref: str) -> bool:
    """An owner sees its exact unit plus units delegated to child Roles."""

    candidate = normalize_owner_ref(candidate)
    owner_ref = normalize_owner_ref(owner_ref)
    return candidate == owner_ref or candidate.startswith(owner_ref + "/")


__all__ = ["normalize_owner_ref", "owned_by"]
