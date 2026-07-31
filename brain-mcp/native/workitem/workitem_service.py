"""WorkItem business service: draft compilation, authority checks, and CAS updates."""

import copy
import datetime
import glob
import os
import re
import uuid

import yaml

import _repo
from workitem_errors import WorkItemConflict, WorkItemError, WorkItemValidationError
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
    def __init__(self, store=None, authority_provider=None, clock=None, kanban=None,
                 artifact_loader=None, receipt_writer=None):
        self.store = store or WorkItemStore()
        self.contract = self.store.contract
        self.authority_provider = authority_provider or live_authorities
        self.clock = clock or utc_now
        self._kanban = kanban
        self.artifact_loader = artifact_loader or self._load_artifact_index
        self.receipt_writer = receipt_writer

    def kanban(self):
        if self._kanban is None:
            import kanban_tools
            self._kanban = kanban_tools
        return self._kanban

    def _write_receipt(self, manifest, outcome, actor, evidence_refs):
        try:
            writer = self.receipt_writer
            if writer is None:
                import records_tools
                writer = records_tools.append
            return writer(
                "workitem:%s:%s" % (manifest["id"], outcome),
                "workitem",
                manifest["updated_at"],
                actor,
                [self.contract.workitem_ref(manifest["project_ref"], manifest["id"]),
                 manifest["project_ref"]],
                outcome,
                evidence_refs,
            )
        except Exception as error:  # noqa: BLE001 -- receipt outage must not roll back business truth
            return {"ok": False, "error": "%s: %s" % (type(error).__name__, str(error)[:180])}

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

    @staticmethod
    def _card_parts(manifest):
        runtime = manifest.get("runtime") or {}
        root_ref = runtime.get("root_card_ref")
        if not root_ref or not root_ref.startswith(runtime.get("board_ref", "") + "/"):
            raise WorkItemValidationError("WorkItem has no valid root Card binding")
        return runtime["board_ref"][len("kanban://"):], root_ref.rsplit("/", 1)[1]

    def _root_body(self, manifest):
        policy = manifest.get("execution_policy") or {}
        lines = [
            "WorkItem: %s" % self.contract.workitem_ref(manifest["project_ref"], manifest["id"]),
            "Objective: %s" % manifest["objective"],
            "Context: %s" % manifest["context"]["root_ref"],
        ]
        criteria = manifest.get("success_criteria") or []
        constraints = manifest.get("constraints") or []
        if criteria:
            lines.append("\nSuccess criteria:\n" + "\n".join("- " + value for value in criteria))
        if constraints:
            lines.append("\nConstraints:\n" + "\n".join("- " + value for value in constraints))
        if policy.get("required_role_refs"):
            lines.append("\nRequired roles: " + ", ".join(policy["required_role_refs"]))
        if policy.get("allowed_role_refs"):
            lines.append("Allowed roles: " + ", ".join(policy["allowed_role_refs"]))
        if policy.get("allowed_hand_refs"):
            lines.append("Allowed hands: " + ", ".join(policy["allowed_hand_refs"]))
        return "\n".join(lines)

    def _replace_runtime(self, manifest, *, binding_state, root_card_ref=None, last_error=None):
        candidate = copy.deepcopy(manifest)
        candidate["runtime"] = dict(candidate["runtime"])
        candidate["runtime"].update({
            "root_card_ref": root_card_ref,
            "binding_state": binding_state,
            "last_error": last_error,
        })
        candidate["revision"] = manifest["revision"] + 1
        candidate["updated_at"] = self.clock()
        self._validate(candidate)
        ref = self.contract.workitem_ref(candidate["project_ref"], candidate["id"])
        try:
            return self.store.replace(ref, candidate, manifest["revision"])
        except WorkItemConflict:
            latest = self.store.get(ref)
            expected = latest.get("runtime") or {}
            if (expected.get("binding_state") == binding_state
                    and expected.get("root_card_ref") == root_card_ref
                    and expected.get("last_error") == last_error):
                return latest
            raise

    def bind_root(self, workitem_ref):
        manifest = self.store.get(workitem_ref)
        runtime = manifest["runtime"]
        if runtime["binding_state"] == "bound" and runtime.get("root_card_ref"):
            return manifest
        board = runtime["board_ref"][len("kanban://"):]
        marker = "oc-workitem:%s" % manifest["id"]
        try:
            found = self.kanban().find_by_created_by(marker, board=board, include_archived=True)
            cards = list(found.get("cards") or [])
            if len(cards) > 1:
                raise WorkItemError("multiple Hermes Cards share WorkItem marker")
            card = cards[0] if cards else None
            if card and card.get("status") == "archived":
                raise WorkItemError("existing WorkItem root Card is archived")
            if card is None:
                coordinator = (manifest.get("execution_policy") or {}).get("coordinator_role_ref")
                assignee = coordinator[len("agent://"):] if coordinator else None
                created = self.kanban().create(
                    manifest["title"], assignee=assignee, body=self._root_body(manifest),
                    board=board, created_by=marker, idempotency_key=marker, triage=True)
                if created.get("error") or created.get("id") is None:
                    raise WorkItemError(created.get("error") or "Hermes create returned no Card id")
                card = {"id": created["id"], "status": "triage"}
            root_ref = "kanban://%s/%s" % (board, card["id"])
            return self._replace_runtime(
                manifest, binding_state="bound", root_card_ref=root_ref, last_error=None)
        except Exception as error:  # noqa: BLE001 -- durable failed state is the saga recovery point
            detail = "%s: %s" % (type(error).__name__, str(error)[:440])
            try:
                self._replace_runtime(
                    manifest, binding_state="failed", root_card_ref=None, last_error=detail)
            except WorkItemConflict:
                pass
            raise

    def create_with_root(self, draft, created_by_ref="principal://founder", request_id=None):
        created = self.create(draft, created_by_ref, request_id)
        manifest = created["workitem"]
        ref = self.contract.workitem_ref(manifest["project_ref"], manifest["id"])
        return {"workitem": self.bind_root(ref), "deduped": created["deduped"]}

    def execution(self, workitem_ref):
        manifest = self.store.get(workitem_ref)
        if manifest["runtime"]["binding_state"] != "bound":
            return {"known": False, "reason": manifest["runtime"]["binding_state"]}
        board, card_id = self._card_parts(manifest)
        graph = self.kanban().subgraph(card_id, board=board)
        if graph.get("error"):
            return {"known": False, "reason": graph["error"]}
        counts = {}
        roles = set()
        for card in graph.get("cards") or []:
            counts[card["status"]] = counts.get(card["status"], 0) + 1
            if card.get("assignee"):
                roles.add("agent://%s" % card["assignee"])
        return {
            "known": True,
            "total": len(graph.get("cards") or []),
            "counts": counts,
            "role_refs": sorted(roles),
            "truncated": bool(graph.get("truncated")),
        }

    def view(self, workitem_ref):
        return {"workitem": self.store.get(workitem_ref),
                "execution": self.execution(workitem_ref)}

    def cancel(self, workitem_ref, expected_revision, actor="workitem-runtime"):
        manifest = self.store.get(workitem_ref)
        if manifest["revision"] != expected_revision:
            raise WorkItemConflict("WorkItem revision changed")
        if manifest["status"] != "active":
            raise WorkItemConflict("terminal WorkItem is immutable")
        board, card_id = self._card_parts(manifest)
        result = self.kanban().cancel_subgraph(card_id, board=board)
        if result.get("error") or result.get("failed"):
            raise WorkItemError(result.get("error") or "failed to archive Cards: %s" % result["failed"])
        candidate = copy.deepcopy(manifest)
        candidate["status"] = "canceled"
        candidate["revision"] += 1
        candidate["updated_at"] = self.clock()
        self._validate(candidate)
        saved = self.store.replace(workitem_ref, candidate, expected_revision)
        receipt = self._write_receipt(
            saved, "canceled", actor, [saved["runtime"]["root_card_ref"]])
        return {"workitem": saved, "execution": result, "receipt": receipt}

    def _load_artifact_index(self, artifact_index_ref):
        if not isinstance(artifact_index_ref, str) or not artifact_index_ref.startswith("repo://"):
            raise WorkItemValidationError("artifact_index_ref must be repo://")
        parsed = artifact_index_ref[len("repo://"):].split("/", 1)
        if len(parsed) != 2 or ".." in parsed[1].split("/"):
            raise WorkItemValidationError("invalid artifact_index_ref")
        import projects_registry
        project = projects_registry.read(parsed[0]) or {}
        root = project.get("local_workdir")
        if not root:
            raise WorkItemValidationError("Project workspace is unavailable")
        path = os.path.abspath(os.path.join(root, parsed[1]))
        base = os.path.abspath(root)
        if os.path.commonpath([base, path]) != base:
            raise WorkItemValidationError("artifact_index_ref escapes Project workspace")
        try:
            with open(path, encoding="utf-8") as stream:
                return yaml.safe_load(stream) or {}
        except (OSError, yaml.YAMLError) as error:
            raise WorkItemValidationError("Artifact Index unreadable: %s" % error) from error

    def accept(self, workitem_ref, artifact_index_ref, expected_revision,
               actor="workitem-runtime"):
        manifest = self.store.get(workitem_ref)
        if manifest["revision"] != expected_revision:
            raise WorkItemConflict("WorkItem revision changed")
        if manifest["status"] != "active":
            raise WorkItemConflict("terminal WorkItem is immutable")
        board, card_id = self._card_parts(manifest)
        observation = self.kanban().card_observation(card_id, board=board)
        if observation.get("error") or (observation.get("card") or {}).get("status") != "done":
            raise WorkItemConflict("root Card must be done before WorkItem acceptance")
        project_slug = manifest["project_ref"][len("project://"):]
        if not artifact_index_ref.startswith("repo://%s/" % project_slug):
            raise WorkItemValidationError("Artifact Index must belong to the WorkItem Project")
        index = self.artifact_loader(artifact_index_ref)
        errors = self.contract.artifact_index_errors(index)
        if errors:
            raise WorkItemValidationError("; ".join(errors))
        if index.get("workitem_ref") != workitem_ref:
            raise WorkItemValidationError("Artifact Index belongs to another WorkItem")
        candidate = copy.deepcopy(manifest)
        candidate["artifact_index_ref"] = artifact_index_ref
        candidate["status"] = "accepted"
        candidate["revision"] += 1
        candidate["updated_at"] = self.clock()
        self._validate(candidate)
        saved = self.store.replace(workitem_ref, candidate, expected_revision)
        receipt = self._write_receipt(
            saved, "accepted", actor,
            [saved["runtime"]["root_card_ref"], artifact_index_ref])
        return {"workitem": saved, "receipt": receipt}
