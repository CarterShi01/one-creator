"""Mutating Desk application services.

The caller receives a repository already bound to an authenticated principal;
these services deliberately never accept a principal supplied by a tool caller.
"""

from ..models import DeskRepository


def write(repository: DeskRepository, path: str, data: bytes, expected_etag: str | None = None) -> dict:
    return repository.write(path, data, expected_etag=expected_etag)


def mkdir(repository: DeskRepository, path: str) -> dict:
    return repository.mkdir(path)


def move(repository: DeskRepository, source: str, target: str, expected_etag: str) -> dict:
    return repository.move(source, target, expected_etag=expected_etag)


def trash(repository: DeskRepository, path: str, expected_etag: str) -> dict:
    return repository.trash(path, expected_etag=expected_etag)


def restore(repository: DeskRepository, trash_id: str) -> dict:
    return repository.restore(trash_id)
