"""Read-only Desk application services."""

from ..models import DeskRepository


def list_metadata(repository: DeskRepository, path: str = "", limit: int = 200) -> dict:
    return repository.list_metadata(path, limit=limit)


def stat(repository: DeskRepository, path: str = "") -> dict:
    return repository.stat(path)


def read(repository: DeskRepository, path: str, byte_budget: int = 262_144) -> dict:
    return repository.read(path, byte_budget=byte_budget)
