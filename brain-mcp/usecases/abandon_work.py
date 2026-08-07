"""Use cases for abandoning or canceling WorkItems."""

import workitem_operations as OPS


def run_abandon_plan(service, workitem_ref, reason, actor="workitem-runtime"):
    return OPS.abandon_plan(service, workitem_ref, reason, actor)


def run_cancel(service, workitem_ref, expected_revision, actor="workitem-runtime"):
    return OPS.cancel(service, workitem_ref, expected_revision, actor)
