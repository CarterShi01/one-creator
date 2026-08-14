"""Desk Authority operation façade."""

from __future__ import annotations


class DeskManager:
    def __init__(self, file_space):
        self.file_space = file_space

    def list_metadata(self, path="", *, limit=200):
        return self.file_space.list_metadata(path, limit=limit)

    def stat(self, path=""):
        return self.file_space.stat(path)

    def read(self, path, *, byte_budget=256 * 1024):
        return self.file_space.read(path, byte_budget=byte_budget)

    def write(self, path, data, *, expected_etag=None):
        return self.file_space.write(path, data, expected_etag=expected_etag)

    def mkdir(self, path):
        return self.file_space.mkdir(path)

    def move(self, source, target, *, expected_etag):
        return self.file_space.move(source, target, expected_etag=expected_etag)

    def trash(self, path, *, expected_etag):
        return self.file_space.trash(path, expected_etag=expected_etag)

    def restore(self, trash_id):
        return self.file_space.restore(trash_id)
