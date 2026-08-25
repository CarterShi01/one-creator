from typing import Any

from .ports import NotebookRepository


def capture(repository: NotebookRepository, **request: Any) -> dict: return repository.capture(**request)
