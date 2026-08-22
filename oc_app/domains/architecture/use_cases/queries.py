"""Architecture application queries."""

from ..models import ArchitectureRepository


def map_architecture(repository: ArchitectureRepository) -> dict:
    return {"axes": repository.map()}


def locate(query: str, repository: ArchitectureRepository) -> dict:
    return repository.locate(query)


def impact(query: str, repository: ArchitectureRepository) -> dict:
    return repository.impact(query)
