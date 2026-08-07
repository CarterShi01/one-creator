"""Use case: accept a completed WorkItem."""

import copy

from workitem_errors import WorkItemConflict, WorkItemValidationError


def run(service, workitem_ref, artifact_index_ref, expected_revision,
        actor="workitem-runtime"):
    manifest = service.store.get(workitem_ref)
    if manifest["revision"] != expected_revision:
        raise WorkItemConflict("WorkItem revision changed")
    if manifest["status"] != "active":
        raise WorkItemConflict("terminal WorkItem is immutable")
    board, card_id = service._card_parts(manifest)
    observation = service.kanban().card_observation(card_id, board=board)
    if observation.get("error") or (observation.get("card") or {}).get("status") != "done":
        raise WorkItemConflict("root Card must be done before WorkItem acceptance")
    project_slug = manifest["project_ref"][len("project://"):]
    if not artifact_index_ref.startswith(("work://%s/" % project_slug,
                                          "repo://%s/" % project_slug)):
        raise WorkItemValidationError("Artifact Index must belong to the WorkItem Project")
    index = service.artifact_loader(artifact_index_ref)
    errors = service.contract.artifact_index_errors(index)
    if errors:
        raise WorkItemValidationError("; ".join(errors))
    if index.get("workitem_ref") != workitem_ref:
        raise WorkItemValidationError("Artifact Index belongs to another WorkItem")
    candidate = copy.deepcopy(manifest)
    candidate["artifact_index_ref"] = artifact_index_ref
    candidate["status"] = "accepted"
    candidate["revision"] += 1
    candidate["updated_at"] = service.clock()
    service._validate(candidate)
    saved = service.store.replace(workitem_ref, candidate, expected_revision)
    receipt = service._write_receipt(
        saved, "accepted", actor,
        [saved["runtime"]["root_card_ref"], artifact_index_ref])
    try:
        harvest = service.harvest_summary(saved)
    except Exception as error:  # noqa: BLE001
        harvest = {"error": "%s: %s" % (type(error).__name__, error)}
    return {"workitem": saved, "receipt": receipt, "harvest": harvest}
