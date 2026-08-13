"""Production WorkItem store backed by the central Object DB."""

import sqlite3

from domain import ConflictError
from object_repository import ObjectRows
import _repo
from workitem_errors import (
    WorkItemConflict,
    WorkItemCorrupt,
    WorkItemNotFound,
    WorkItemValidationError,
)


IDENTITY_FIELDS = frozenset(("schema_version", "id", "project_ref", "created_by_ref", "created_at"))


class WorkItemObjectStore:
    """Preserve the WorkItem service contract over the central typed table."""

    def __init__(self, path=None, contract=None):
        self.contract = contract or _repo.workitem_api()
        self.rows = ObjectRows("workitem", path=path)

    def _ref(self, document):
        try:
            return self.contract.workitem_ref(document["project_ref"], document["id"])
        except (KeyError, ValueError) as error:
            raise WorkItemValidationError(str(error)) from error

    def _validate(self, document):
        errors = self.contract.validation_errors(document)
        if errors:
            raise WorkItemValidationError("; ".join(errors))

    @staticmethod
    def _without_ref(row):
        document = dict(row)
        document.pop("ref", None)
        return document

    def create(self, document):
        self._validate(document)
        ref = self._ref(document)
        try:
            created = self.rows.put_row(ref, document)
        except (ConflictError, sqlite3.IntegrityError) as error:
            raise WorkItemConflict("WorkItem already exists") from error
        except ValueError as error:
            raise WorkItemValidationError(str(error)) from error
        if not created:
            raise WorkItemConflict("WorkItem already exists")
        return dict(document)

    def get(self, workitem_ref):
        try:
            self.contract.parse_workitem_ref(workitem_ref)
        except ValueError as error:
            raise WorkItemValidationError(str(error)) from error
        row = self.rows.get_row(workitem_ref)
        if row is None:
            raise WorkItemNotFound(workitem_ref)
        document = self._without_ref(row)
        if self._ref(document) != workitem_ref:
            raise WorkItemCorrupt("manifest identity does not match its key")
        return document

    def get_by_id(self, workitem_id):
        try:
            self.contract.parse_workitem_ref("workitem://lookup/%s" % workitem_id)
        except ValueError as error:
            raise WorkItemValidationError("invalid WorkItem id") from error
        matches = [self._without_ref(row) for row in self.rows.rows()
                   if row.get("id") == workitem_id]
        if not matches:
            raise WorkItemNotFound(workitem_id)
        if len(matches) != 1:
            raise WorkItemCorrupt("WorkItem id is not globally unique")
        return matches[0]

    def replace(self, workitem_ref, document, expected_revision):
        current = self.get(workitem_ref)
        if current.get("revision") != expected_revision:
            raise WorkItemConflict("WorkItem revision changed")
        for field in IDENTITY_FIELDS:
            if document.get(field) != current.get(field):
                raise WorkItemConflict("immutable WorkItem field changed: %s" % field)
        if document.get("revision") != expected_revision + 1:
            raise WorkItemConflict("replacement revision must increment by one")
        self._validate(document)
        if self._ref(document) != workitem_ref:
            raise WorkItemConflict("replacement identity does not match WorkItem ref")
        try:
            self.rows.put_row(workitem_ref, document, expected=expected_revision)
        except ConflictError as error:
            raise WorkItemConflict("WorkItem revision changed") from error
        except ValueError as error:
            raise WorkItemValidationError(str(error)) from error
        return dict(document)

    def list(self, project_ref=None, status=None, owner=None, limit=None):
        if project_ref is not None:
            try:
                self.contract.workitem_ref(project_ref, "wi_placeholder")
            except ValueError as error:
                raise WorkItemValidationError("invalid project_ref") from error
        items = []
        for row in self.rows.rows():
            document = self._without_ref(row)
            if project_ref is not None and document.get("project_ref") != project_ref:
                continue
            if status is not None and document.get("status") != str(status):
                continue
            owner_ref = str(document.get("created_by_ref") or "")
            if owner is not None and owner_ref.removeprefix("principal://") != str(owner).removeprefix("principal://"):
                continue
            items.append(document)
        items.sort(key=lambda item: (str(item.get("updated_at") or ""),
                                     str(item.get("id") or "")), reverse=True)
        if limit is not None:
            items = items[:max(1, int(limit))]
        return {"items": items, "errors": []}
