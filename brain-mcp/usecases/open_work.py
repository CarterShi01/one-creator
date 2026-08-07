"""Use case: create a WorkItem and bind its root card."""

import workitem_operations as OPS


def run(service, draft, created_by_ref="principal://founder", request_id=None):
    return OPS.open_with_root(service, draft, created_by_ref, request_id)
