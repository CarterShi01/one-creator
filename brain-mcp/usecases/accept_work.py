"""Use case: accept a completed WorkItem."""

import workitem_operations as OPS


def run(service, workitem_ref, artifact_index_ref, expected_revision,
        actor="workitem-runtime"):
    return OPS.accept(service, workitem_ref, artifact_index_ref, expected_revision, actor)
