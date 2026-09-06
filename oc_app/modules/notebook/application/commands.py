from typing import Any

from .ports import NotebookRepository
from ..domain import parse_notebook_ref


def _path(value: object) -> str:
    text = str(value or "")
    return parse_notebook_ref(text) if text.startswith("notebook://") else text


def capture(repository: NotebookRepository, **request: Any) -> dict: return repository.capture(**request)


def create(repository: NotebookRepository, path: str, body: str) -> dict:
    return repository.create(_path(path), body)


def edit(repository: NotebookRepository, ref: str, old_text: str, new_text: str,
         expected_mtime_ns: int | None = None) -> dict:
    return repository.edit(
        _path(ref), old_text, new_text, expected_mtime_ns=expected_mtime_ns,
    )


def move(repository: NotebookRepository, ref: str, destination: str,
         expected_mtime_ns: int | None = None) -> dict:
    return repository.move(
        _path(ref), _path(destination), expected_mtime_ns=expected_mtime_ns,
    )


def delete(repository: NotebookRepository, ref: str, confirm_ref: str,
           expected_mtime_ns: int | None = None) -> dict:
    source = _path(ref)
    if _path(confirm_ref) != source:
        raise ValueError("confirm_ref must exactly match ref")
    return repository.delete(source, expected_mtime_ns=expected_mtime_ns)
