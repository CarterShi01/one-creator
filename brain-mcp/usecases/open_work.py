"""Use case: create a WorkItem and bind its root card."""


def run(service, draft, created_by_ref="principal://founder", request_id=None):
    created = service.create(draft, created_by_ref, request_id)
    manifest = created["workitem"]
    ref = service.contract.workitem_ref(manifest["project_ref"], manifest["id"])
    if not created["deduped"]:
        service._ensure_context_unit(manifest, created_by_ref)
    return {"workitem": service.bind_root(ref), "deduped": created["deduped"]}
