"""Team declaration application services; approval remains a host concern."""


def upsert_role(repository, name: str, **changes) -> dict:
    return repository.upsert_role(name, **changes)


def upsert_resource(repository, name: str, **changes) -> dict:
    return repository.upsert_resource(name, **changes)
