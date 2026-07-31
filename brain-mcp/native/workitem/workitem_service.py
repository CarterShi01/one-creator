"""WorkItem business service: draft compilation, authority checks, and CAS updates."""

import copy
import datetime
import glob
import os
import re
import uuid

import yaml

import _repo
from workitem_errors import WorkItemConflict, WorkItemValidationError
from workitem_store import WorkItemStore


CREATE_FIELDS = frozenset((
    "title", "objective", "project_ref", "goal_refs", "success_criteria",
    "constraints", "labels", "execution_policy",
))
UPDATE_FIELDS = frozenset((
    "title", "objective", "goal_refs", "success_criteria", "constraints",
    "labels", "execution_policy",
))
_SLUG_PART = re.compile(r"[^a-z0-9]+")


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def title_slug(value):
    slug = _SLUG_PART.sub("-", str(value or "").lower()).strip("-")
    return (slug[:48].strip("-") or "workitem")


def live_authorities():
    project_api = _repo.project_api()
    goal_api = _repo.goal_api()
    team_api = _repo.team_api()
    infra_api = _repo.infra_api()
    projects = project_api.projects()
    roster = team_api.roster()
    workflow_refs = set()
    for path in glob.glob(os.path.join(_repo.REPO, "workflows", "*.yaml")):
        document = yaml.safe_load(open(path, encoding="utf-8")) or {}
        name = document.get("name") or (document.get("meta") or {}).get("name") \
            or os.path.splitext(os.path.basename(path))[0]
        workflow_refs.add("workflow://%s" % name)
    return {
        "project_refs": project_api.project_refs(),
        "goal_refs": goal_api.goal_refs(),
        "role_refs": {"agent://%s" % role["name"] for role in roster.get("roles", [])
                      if role.get("name")},
        "hand_refs": infra_api.hand_refs(),
        "workflow_refs": workflow_refs,
        "board_refs_by_project": {
            "project://%s" % item["slug"]: "kanban://%s" % (item.get("board") or item["slug"])
            for item in projects
        },
    }


class WorkItemService:
    def __init__(self, store=None, authority_provider=None, clock=None):
        self.store = store or WorkItemStore()
        self.contract = self.store.contract
        self.authority_provider = authority_provider or live_authorities
        self.clock = clock or utc_now

    @staticmethod
    def _id(created_by_ref, request_id=None):
        if request_id is None:
            return "wi_%s" % uuid.uuid4().hex
        try:
            request = uuid.UUID(str(request_id))
        except (ValueError, TypeError, AttributeError) as error:
            raise WorkItemValidationError("request_id must be a UUID") from error
        derived = uuid.uuid5(uuid.NAMESPACE_URL, "%s\0%s" % (created_by_ref, request))
        return "wi_%s" % derived.hex

    def _validate(self, manifest):
        errors = self.contract.validation_errors(manifest, **self.authority_provider())
        if errors:
            raise WorkItemValidationError("; ".join(errors))

    @staticmethod
    def _same_request(existing, candidate):
        fields = (
            "project_ref", "title", "objective", "goal_refs", "success_criteria",
            "constraints", "labels", "context", "execution_policy", "created_by_ref",
        )
        return all(existing.get(field) == candidate.get(field) for field in fields)

    def compile(self, draft, created_by_ref, request_id=None):
        draft = copy.deepcopy(draft or {})
        unknown = sorted(set(draft) - CREATE_FIELDS)
        if unknown:
            raise WorkItemValidationError("unknown WorkItem fields: %s" % unknown)
        required = CREATE_FIELDS - {"goal_refs", "constraints", "execution_policy"}
        missing = sorted(field for field in required if field not in draft)
        if missing:
            raise WorkItemValidationError("missing WorkItem fields: %s" % missing)
        workitem_id = self._id(created_by_ref, request_id)
        project_ref = draft.get("project_ref")
        project_slug = str(project_ref or "").replace("project://", "", 1)
        policy = copy.deepcopy(draft.get("execution_policy") or {})
        policy.setdefault("coordinator_role_ref", None)
        policy.setdefault("required_role_refs", [])
        policy.setdefault("allowed_role_refs", [])
        policy.setdefault("preferred_hand_refs", [])
        policy.setdefault("allowed_hand_refs", [])
        policy.setdefault("workflow_ref", None)
        authorities = self.authority_provider()
        board_ref = authorities.get("board_refs_by_project", {}).get(
            project_ref, "kanban://%s" % project_slug)
        now = self.clock()
        manifest = {
            "schema_version": 1,
            "id": workitem_id,
            "project_ref": project_ref,
            "title": draft.get("title"),
            "objective": draft.get("objective"),
            "goal_refs": list(draft.get("goal_refs") or []),
            "success_criteria": list(draft.get("success_criteria") or []),
            "constraints": list(draft.get("constraints") or []),
            "labels": copy.deepcopy(draft.get("labels")),
            "context": {
                "root_ref": "repo://%s/docs/work/%s-%s" % (
                    project_slug, workitem_id, title_slug(draft.get("title"))),
                "revision": None,
            },
            "execution_policy": policy,
            "runtime": {
                "board_ref": board_ref,
                "root_card_ref": None,
                "binding_state": "pending",
                "last_error": None,
            },
            "artifact_index_ref": None,
            "status": "active",
            "created_by_ref": created_by_ref,
            "created_at": now,
            "updated_at": now,
            "revision": 1,
        }
        self._validate(manifest)
        return manifest

    def create(self, draft, created_by_ref="principal://founder", request_id=None):
        manifest = self.compile(draft, created_by_ref, request_id)
        ref = self.contract.workitem_ref(manifest["project_ref"], manifest["id"])
        try:
            return {"workitem": self.store.create(manifest), "deduped": False}
        except WorkItemConflict:
            existing = self.store.get(ref)
            if request_id is not None and self._same_request(existing, manifest):
                return {"workitem": existing, "deduped": True}
            raise

    def get(self, workitem_ref):
        return self.store.get(workitem_ref)

    def list(self, project_ref=None):
        if project_ref is not None and project_ref not in self.authority_provider()["project_refs"]:
            raise WorkItemValidationError("unknown project_ref")
        return self.store.list(project_ref)

    def update(self, workitem_ref, patch, expected_revision):
        patch = copy.deepcopy(patch or {})
        unknown = sorted(set(patch) - UPDATE_FIELDS)
        if unknown:
            raise WorkItemValidationError("fields are not business-editable: %s" % unknown)
        current = self.store.get(workitem_ref)
        if current.get("status") != "active":
            raise WorkItemConflict("terminal WorkItem is immutable")
        candidate = copy.deepcopy(current)
        candidate.update(patch)
        candidate["revision"] = expected_revision + 1
        candidate["updated_at"] = self.clock()
        self._validate(candidate)
        return self.store.replace(workitem_ref, candidate, expected_revision)
