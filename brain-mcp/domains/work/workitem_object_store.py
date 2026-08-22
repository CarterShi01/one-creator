"""Production WorkItem store backed by the central Object DB."""

from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository
from oc_app.domains.workitem.models import WorkItem, make_workitem_ref, parse_workitem_ref
from workitem_errors import (
    WorkItemConflict,
    WorkItemCorrupt,
    WorkItemNotFound,
    WorkItemValidationError,
)


IDENTITY_FIELDS = frozenset(("schema_version", "id", "project_ref", "created_by_ref", "created_at"))


class _OcAppContract:
    """Small legacy-store protocol backed by the oc_app aggregate model."""
    @staticmethod
    def workitem_ref(project_ref, identifier):
        return make_workitem_ref(project_ref, identifier)

    @staticmethod
    def parse_workitem_ref(ref):
        project, identifier = parse_workitem_ref(ref)
        return "project://%s" % project, identifier

    @staticmethod
    def validation_errors(document, **authorities):
        try:
            WorkItem.model_validate({"ref": make_workitem_ref(document["project_ref"], document["id"]), **document})
        except (KeyError, TypeError, ValueError) as error:
            return [str(error)]
        errors = []
        project_refs = authorities.get("project_refs")
        if project_refs is not None and document.get("project_ref") not in set(project_refs):
            errors.append("unknown project_ref: %s" % document.get("project_ref"))
        goal_refs = authorities.get("goal_refs")
        if goal_refs is not None:
            errors.extend("unknown goal_ref: %s" % ref for ref in document.get("goal_refs") or []
                          if ref not in set(goal_refs))
        return errors


class WorkItemObjectStore:
    """Preserve the WorkItem service contract over the central typed table."""

    def __init__(self, path=None, contract=None):
        # ``contract`` remains accepted for an old test constructor but is no
        # longer used: the typed oc_app aggregate is the production contract.
        del contract
        self.contract = _OcAppContract()
        self.repository = ObjectDbWorkItemRepository(path)

    def _ref(self, document):
        try:
            return make_workitem_ref(document["project_ref"], document["id"])
        except (KeyError, ValueError) as error:
            raise WorkItemValidationError(str(error)) from error

    def _validate(self, document):
        try:
            WorkItem.model_validate({"ref": self._ref(document), **document})
        except (TypeError, ValueError) as error:
            raise WorkItemValidationError(str(error)) from error

    def _item(self, document):
        self._validate(document)
        return WorkItem.model_validate({"ref": self._ref(document), **document})

    def create(self, document):
        try:
            created = self.repository.put(self._item(document), expected_revision=None)
        except Exception as error:
            if type(error).__name__ == "WorkItemConflictError":
                raise WorkItemConflict("WorkItem already exists") from error
            if isinstance(error, WorkItemValidationError):
                raise
            raise WorkItemValidationError(str(error)) from error
        if not created:
            raise WorkItemConflict("WorkItem already exists")
        return dict(document)

    def get(self, workitem_ref):
        try:
            parse_workitem_ref(workitem_ref)
        except ValueError as error:
            raise WorkItemValidationError(str(error)) from error
        try:
            item = self.repository.item(workitem_ref)
        except KeyError:
            raise WorkItemNotFound(workitem_ref)
        document = item.model_dump(mode="json", exclude_none=False)
        document.pop("ref", None)
        if self._ref(document) != workitem_ref:
            raise WorkItemCorrupt("manifest identity does not match its key")
        return document

    def get_by_id(self, workitem_id):
        try:
            parse_workitem_ref("workitem://lookup/%s" % workitem_id)
        except ValueError as error:
            raise WorkItemValidationError("invalid WorkItem id") from error
        matches = [item.model_dump(mode="json", exclude_none=False) for item in self.repository.items()
                   if item.id == workitem_id]
        for item in matches:
            item.pop("ref", None)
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
        if self._ref(document) != workitem_ref:
            raise WorkItemConflict("replacement identity does not match WorkItem ref")
        try:
            self.repository.put(self._item(document), expected_revision=expected_revision)
        except Exception as error:
            if type(error).__name__ == "WorkItemConflictError":
                raise WorkItemConflict("WorkItem revision changed") from error
            if isinstance(error, WorkItemValidationError):
                raise
            raise WorkItemValidationError(str(error)) from error
        return dict(document)

    def list(self, project_ref=None, status=None, owner=None, limit=None):
        if project_ref is not None and not str(project_ref).startswith("project://"):
            raise WorkItemValidationError("invalid project_ref")
        items = []
        for item in self.repository.items(project_ref):
            document = item.model_dump(mode="json", exclude_none=False)
            document.pop("ref", None)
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
