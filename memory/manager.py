"""Memory authority operations over one injected document repository."""

from __future__ import annotations

from .model import parse_memory_ref


class MemoryNotFound(FileNotFoundError):
    pass


class MemoryUnauthorized(PermissionError):
    pass


class MemoryManager:
    def __init__(self, repository):
        self.repository = repository

    @staticmethod
    def _authorize(ref, *, allowed_projects, founder):
        if ref.scope == "global":
            if not founder:
                raise MemoryUnauthorized(ref.uri)
            return
        if ref.name not in set(allowed_projects or ()):
            raise MemoryUnauthorized(ref.uri)

    def list_metadata(self, *, allowed_projects=(), founder=False):
        return self.repository.list_metadata(projects=allowed_projects,
                                             include_global=bool(founder))

    def read(self, uri, *, allowed_projects=(), founder=False, byte_budget=256 * 1024):
        ref = parse_memory_ref(uri)
        self._authorize(ref, allowed_projects=allowed_projects, founder=founder)
        try:
            return self.repository.read(ref, byte_budget=byte_budget)
        except (FileNotFoundError, UnicodeError) as error:
            raise MemoryNotFound(uri) from error

    def append(self, uri, body, *, title=None, allowed_projects=(), founder=False):
        ref = parse_memory_ref(uri)
        self._authorize(ref, allowed_projects=allowed_projects, founder=founder)
        return self.repository.append(ref, body, title=title)
