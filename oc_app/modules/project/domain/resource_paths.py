"""Project's public resource namespace, independent of physical routing."""

from storage import UnsafePath, normalize_relative_path


LEGACY_GENRES = frozenset({"product", "design", "adr", "research", "runbook", "reference"})
CONTROL_NAMES = frozenset({"project.md", "project.json", "project-resources.json"})


def resource_path(path: str, *, allow_root: bool = False) -> str:
    value = normalize_relative_path(path, allow_root=allow_root)
    parts = value.split("/") if value else []
    if any(part.startswith(".") for part in parts):
        raise UnsafePath("hidden Project Resource paths are forbidden")
    if parts and (parts[0].casefold() in CONTROL_NAMES or parts[0].casefold() == "documents"
                  or any(part.casefold() == "project-resources.json" for part in parts)):
        raise UnsafePath("reserved Project control or legacy physical path")
    return value


__all__ = ["CONTROL_NAMES", "LEGACY_GENRES", "resource_path"]
