"""Small infrastructure health boundary, independent of any content concept."""

from storage.health import read_receipt


class StorageHealthApplication:
    def __init__(self, catalog) -> None:
        self.catalog = catalog

    def storage_health(self) -> dict:
        return read_receipt(catalog=self.catalog)


__all__ = ["StorageHealthApplication"]
