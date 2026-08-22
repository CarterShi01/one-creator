from typing import Any

from ..models import NotebookRepository


def capture(repository: NotebookRepository, **request: Any) -> dict: return repository.capture(**request)
