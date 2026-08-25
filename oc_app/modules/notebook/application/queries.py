from .ports import NotebookRepository
from ..domain import parse_notebook_ref


def list_metadata(repository: NotebookRepository, limit: int = 300) -> dict: return repository.list_metadata(limit=limit)
def search(repository: NotebookRepository, query: str, limit: int = 40) -> dict: return {"hits": repository.search(query, limit=limit)}
def read(repository: NotebookRepository, ref: str, byte_budget: int = 20_000) -> dict:
    return repository.read(parse_notebook_ref(ref) if ref.startswith("notebook://") else ref, byte_budget=byte_budget)
